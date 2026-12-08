#!/usr/bin/env python3
"""Concatenate a persona hub and its detail files into paste-ready bundles.

The builder reads <persona>/bundles.json. Each scope declares one or more
tiers, and each tier lists source paths or globs. The header names the
persona from its directory. An optional <persona>/bundle_options.json adds
a declared scope line and a disclaimer line to every header. It can also
require every scope to declare both tiers. --check renders every bundle in
memory and fails on any byte difference without writing.
"""

import argparse
import json
import pathlib
import re
import sys
import tempfile

MANIFEST_FILENAME = "bundles.json"
OUTPUT_DIRECTORY = "bundles"
TIERS = ("standard", "full")
FULL_SUFFIX = "-full"
SEPARATOR = "\n\n---\n\n"
NUMERIC_PATTERN = re.compile(r"(\d+)")
BUILDER_NAME = "engine/build_bundle.py"
OPTIONS_FILENAME = "bundle_options.json"
FLAG_OPTIONS = ("declare_scope", "require_every_tier")
TEXT_OPTIONS = ("disclaimer",)


class BundleError(Exception):
    """A manifest, a source path, or an output path is unusable."""


def _check_option(name: str, value: object) -> None:
    """Raise unless one option name is known and its value has the right type."""
    if name in FLAG_OPTIONS:
        if not isinstance(value, bool):
            raise BundleError(f"{OPTIONS_FILENAME}: '{name}' must be true or false.")
        return
    if name in TEXT_OPTIONS:
        # A line break inside the value would change the header layout. A
        # value of only whitespace would render as a blank paragraph.
        if not isinstance(value, str) or not value.strip() or "\n" in value:
            raise BundleError(f"{OPTIONS_FILENAME}: '{name}' must be a non-empty string on one line.")
        return
    known = ", ".join(FLAG_OPTIONS + TEXT_OPTIONS)
    raise BundleError(f"{OPTIONS_FILENAME}: unknown option '{name}'. Use one of {known}.")


def load_options(root: pathlib.Path) -> dict:
    """Return the persona header options, or an empty dict when the file is absent."""
    path = root / OPTIONS_FILENAME
    if not path.is_file():
        return {}
    try:
        options = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise BundleError(f"{OPTIONS_FILENAME}: cannot read ({error}). Restore the file or remove it.")
    except json.JSONDecodeError as error:
        raise BundleError(f"{OPTIONS_FILENAME}: invalid JSON at line {error.lineno}. Correct the syntax.")
    check_options(options)
    return options


def check_options(options: object) -> None:
    """Raise unless options is a mapping of known option names to valid values."""
    if not isinstance(options, dict):
        raise BundleError(f"{OPTIONS_FILENAME}: expected an object mapping option names to values.")
    for name, value in options.items():
        _check_option(name, value)


def _check_every_tier(manifest: dict) -> None:
    """Raise when a scope omits a tier that require_every_tier demands."""
    for scope, tiers in manifest.items():
        missing = [tier for tier in TIERS if tier not in tiers]
        if missing:
            raise BundleError(
                f"{MANIFEST_FILENAME}: scope '{scope}' omits the '{missing[0]}' tier. "
                f"{OPTIONS_FILENAME} requires every scope to declare {', '.join(TIERS)}."
            )


def load_manifest(root: pathlib.Path, options: dict | None = None) -> dict:
    """Return the parsed manifest, or raise with a recovery action.

    options defaults to the persona's bundle_options.json. A build passes
    the options it already loaded, so one run parses the file once.
    """
    manifest = _load_manifest_file(root)
    options = load_options(root) if options is None else options
    if options.get("require_every_tier"):
        _check_every_tier(manifest)
    return manifest


def _load_manifest_file(root: pathlib.Path) -> dict:
    """Return the parsed and shape-checked manifest file."""
    path = root / MANIFEST_FILENAME
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as error:
        raise BundleError(f"{MANIFEST_FILENAME}: cannot read ({error}). Create the manifest in the persona directory.")
    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as error:
        raise BundleError(f"{MANIFEST_FILENAME}: invalid JSON at line {error.lineno}. Correct the syntax.")
    if not isinstance(manifest, dict) or not manifest:
        raise BundleError(f"{MANIFEST_FILENAME}: expected a non-empty object mapping scope to tiers.")
    for scope, tiers in manifest.items():
        if not isinstance(tiers, dict) or not tiers:
            raise BundleError(f"{MANIFEST_FILENAME}: scope '{scope}' must map at least one tier to a source list.")
        unknown = [tier for tier in tiers if tier not in TIERS]
        if unknown:
            raise BundleError(
                f"{MANIFEST_FILENAME}: scope '{scope}' declares unknown tier '{unknown[0]}'. "
                f"Use one of {', '.join(TIERS)}."
            )
        for tier, sources in tiers.items():
            _check_sources(scope, tier, sources)
    return manifest


def _check_sources(scope: str, tier: str, sources: object) -> None:
    """Raise unless a tier maps to a non-empty list of non-empty path strings.

    Every later stage iterates the list and reads each entry as a path. A
    null or a scalar would escape as a TypeError, and an empty list would
    write a bundle with a header alone.
    """
    valid = isinstance(sources, list) and bool(sources) and all(isinstance(item, str) and item for item in sources)
    if not valid:
        raise BundleError(
            f"{MANIFEST_FILENAME}: scope '{scope}' tier '{tier}' must list one or more source paths as strings."
        )


def _sort_key(path: pathlib.Path) -> tuple:
    """Return a key that orders numeric filename segments numerically."""
    parts = NUMERIC_PATTERN.split(path.name)
    return tuple(int(part) if part.isdigit() else part for part in parts)


def _pattern_matches(root: pathlib.Path, pattern: str) -> list[pathlib.Path]:
    """Return the files one manifest pattern names."""
    if "*" in pattern or "?" in pattern:
        matches = sorted(root.glob(pattern), key=_sort_key)
        if not matches:
            raise BundleError(
                f"{MANIFEST_FILENAME}: glob '{pattern}' resolves no file. Add the missing files or remove the glob."
            )
        return matches
    candidate = root / pattern
    if not candidate.is_file():
        raise BundleError(f"{MANIFEST_FILENAME}: source '{pattern}' does not exist. Correct the path or add the file.")
    return [candidate]


def resolve_sources(root: pathlib.Path, patterns: list[str]) -> list[pathlib.Path]:
    """Return the source files a pattern list names, in deterministic order."""
    # relative_to compares path text. An unnormalized root would make every
    # source read as one outside the root.
    root = root.resolve()
    resolved: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for pattern in patterns:
        for match in _pattern_matches(root, pattern):
            absolute = match.resolve()
            if not absolute.is_relative_to(root):
                raise BundleError(
                    f"{MANIFEST_FILENAME}: source '{pattern}' resolves outside the persona directory. "
                    "Use a path inside it."
                )
            if absolute not in seen:
                seen.add(absolute)
                resolved.append(absolute)
    return resolved


def output_path(root: pathlib.Path, scope: str, tier: str) -> pathlib.Path:
    """Return the bundle path for one scope and tier, inside bundles/."""
    suffix = FULL_SUFFIX if tier == "full" else ""
    root = root.resolve()
    link = root / OUTPUT_DIRECTORY
    # resolve() follows a symlink. The check reads the unresolved entry first.
    if link.is_symlink():
        raise BundleError(f"{OUTPUT_DIRECTORY}/ is a symlink. Replace it with a directory inside the persona.")
    directory = link.resolve()
    if directory.parent != root:
        raise BundleError(f"{OUTPUT_DIRECTORY}/ resolves outside the persona directory. Use a directory inside it.")
    candidate = (directory / f"{scope}{suffix}.md").resolve()
    if candidate.parent != directory:
        raise BundleError(
            f"scope '{scope}' resolves outside {OUTPUT_DIRECTORY}/. Use a scope name without a path separator."
        )
    return candidate


def _option_lines(scope: str, options: dict) -> str:
    """Return the optional header paragraphs between the title and the builder line."""
    paragraphs = []
    if options.get("declare_scope"):
        paragraphs.append(f"DECLARED_SCOPE: {scope}\n\n")
    if "disclaimer" in options:
        paragraphs.append(f"{options['disclaimer']}\n\n")
    return "".join(paragraphs)


def _header(persona: str, scope: str, tier: str, names: list[str], options: dict | None = None) -> str:
    """Return the bundle header stating persona, scope, tier, and source order."""
    listing = "\n".join(f"- `{name}`" for name in names)
    pointer = (
        "Each `Detail:` pointer resolves to a section further down this file."
        if tier == "full"
        else "Each `Detail:` pointer resolves to a repository path outside this file."
    )
    return (
        f"# {persona.capitalize()} audit bundle: {scope} ({tier} tier)\n\n"
        f"{_option_lines(scope, options or {})}"
        f"Generated by `{BUILDER_NAME}`. Do not edit. Edit the sources\n"
        "and rebuild.\n\n"
        f"{pointer}\n\n"
        "Sources in order:\n\n"
        f"{listing}\n"
    )


def _read_source(root: pathlib.Path, path: pathlib.Path, cache: dict) -> str:
    """Return one source text through the cache."""
    if path not in cache:
        try:
            cache[path] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as error:
            raise BundleError(f"{path.relative_to(root)}: not valid UTF-8 ({error.reason}). Correct the encoding.")
        except OSError as error:
            raise BundleError(f"{path.relative_to(root)}: cannot read ({error}). Restore the file.")
    return cache[path]


def render(
    root: pathlib.Path,
    scope: str,
    tier: str,
    manifest: dict,
    cache: dict | None = None,
    options: dict | None = None,
) -> str:
    """Return the rendered bundle text for one scope and tier.

    options defaults to the persona's bundle_options.json.
    """
    if scope not in manifest:
        raise BundleError(f"scope '{scope}' is absent from {MANIFEST_FILENAME}. Add it or correct the name.")
    if tier not in manifest[scope]:
        raise BundleError(f"scope '{scope}' does not declare the '{tier}' tier. Add it to {MANIFEST_FILENAME}.")
    cache = {} if cache is None else cache
    root = root.resolve()
    if options is None:
        options = load_options(root)
    else:
        # Options from a caller skip load_options. The same checks apply.
        check_options(options)
    # A caller can pass a manifest that skipped load_manifest. The tier
    # rule holds on that path too.
    if options.get("require_every_tier"):
        _check_every_tier(manifest)
    sources = resolve_sources(root, manifest[scope][tier])
    # as_posix keeps the header identical on every platform.
    names = [path.relative_to(root).as_posix() for path in sources]
    parts = [_header(root.name, scope, tier, names, options)]
    parts += [_read_source(root, path, cache).rstrip("\n") for path in sources]
    return SEPARATOR.join(parts) + "\n"


def _write_atomically(destination: pathlib.Path, text: str) -> None:
    """Write through a temporary file in the destination directory."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path: pathlib.Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="\n", dir=destination.parent, delete=False, suffix=".tmp"
        ) as handle:
            temp_path = pathlib.Path(handle.name)
            handle.write(text)
        # NamedTemporaryFile creates mode 600. A committed artifact needs the
        # ordinary file mode.
        temp_path.chmod(0o644)
        temp_path.replace(destination)
    except OSError:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise


def planned_outputs(root: pathlib.Path, manifest: dict) -> list[tuple[str, str, pathlib.Path]]:
    """Return each scope, tier, and destination in build order.

    Scope `tests` with tier `full` and scope `tests-full` with tier
    `standard` share one file name. A shared destination would keep one
    bundle and fail every check, so the plan refuses it before any write.
    """
    planned: list[tuple[str, str, pathlib.Path]] = []
    owners: dict[pathlib.Path, str] = {}
    for scope in sorted(manifest):
        for tier in sorted(manifest[scope]):
            destination = output_path(root, scope, tier)
            label = f"{scope} ({tier})"
            if destination in owners:
                name = destination.relative_to(root.resolve()).as_posix()
                raise BundleError(
                    f"{MANIFEST_FILENAME}: {owners[destination]} and {label} both write {name}. Rename one scope."
                )
            owners[destination] = label
            planned.append((scope, tier, destination))
    return planned


def _process(root: pathlib.Path, check: bool) -> tuple[list[str], int]:
    """Render every bundle. Return the stale bundle names and the write count.

    The options load once. The manifest check and every header then read
    the same validated values.
    """
    cache: dict = {}
    options = load_options(root)
    manifest = load_manifest(root, options)
    stale: list[str] = []
    written = 0
    for scope, tier, destination in planned_outputs(root, manifest):
        text = render(root, scope, tier, manifest, cache, options)
        if not check:
            _write_atomically(destination, text)
            written += 1
            continue
        current = destination.read_text(encoding="utf-8") if destination.is_file() else None
        if current != text:
            stale.append(destination.relative_to(root).as_posix())
    return stale, written


def main(argv: list[str] | None = None) -> int:
    """Build or check every bundle of one persona and return an exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", help="persona directory")
    parser.add_argument("--check", action="store_true", help="compare without writing")
    arguments = parser.parse_args(argv)
    root = pathlib.Path(arguments.root).resolve()
    try:
        stale, written = _process(root, arguments.check)
    except BundleError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if not arguments.check:
        print(f"wrote {written} bundles")
        return 0
    for name in stale:
        print(f"error: {name} does not match its sources. Run {BUILDER_NAME} and commit the result.", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
