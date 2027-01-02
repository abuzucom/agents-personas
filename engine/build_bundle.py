#!/usr/bin/env python3
"""Concatenate a persona hub and its detail files into paste-ready bundles.

The builder reads <persona>/bundles.json. Each scope declares one or more
tiers, and each tier lists source paths or globs. The header names the
persona from its directory. An optional <persona>/bundle_options.json adds
a declared scope line and a disclaimer line to every header. It can also
require every scope to declare both tiers. A scope that omits a tier then
fails the build before any write, with exit code 1. --check renders every
bundle in memory and fails on any byte difference without writing.
"""

import argparse
import dataclasses
import json
import pathlib
import re
import stat
import sys
import tempfile
import types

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
FIRST_PRINTABLE = 0x20
DELETE = 0x7F
BUNDLE_FILE_MODE = 0o644


class BundleError(Exception):
    """A manifest, a source path, or an output path is unusable."""


def _check_option(name: str, value: object) -> None:
    """Raise unless one option name is known and its value has the right type."""
    if name in FLAG_OPTIONS:
        if not isinstance(value, bool):
            raise BundleError(f"{OPTIONS_FILENAME}: '{name}' must be true or false.")
        return
    if name in TEXT_OPTIONS:
        _check_text_option(name, value)
        return
    known = ", ".join(FLAG_OPTIONS + TEXT_OPTIONS)
    raise BundleError(f"{OPTIONS_FILENAME}: unknown option '{name}'. Use one of {known}.")


def _check_text_option(name: str, value: object) -> None:
    """Raise unless a text option holds one clean line for the header."""
    # A line break inside the value would change the header layout. A value
    # of only whitespace would render as a blank paragraph.
    if not isinstance(value, str) or not value.strip() or "\n" in value:
        raise BundleError(f"{OPTIONS_FILENAME}: '{name}' must be a non-empty string on one line.")
    # A carriage return or tab would render differently across viewers and
    # line ending conversions.
    if _has_control_character(value):
        raise BundleError(f"{OPTIONS_FILENAME}: '{name}' must not contain control characters.")
    if value != value.strip():
        raise BundleError(f"{OPTIONS_FILENAME}: '{name}' must not start or end with whitespace.")


def _has_control_character(text: str) -> bool:
    """Return True when text holds an ASCII control character or DEL."""
    return any(ord(character) < FIRST_PRINTABLE or ord(character) == DELETE for character in text)


def load_options(root: pathlib.Path) -> dict:
    """Return the persona header options, or an empty dict when the file is absent."""
    path = root / OPTIONS_FILENAME
    # One read with no prior existence check. Only a missing entry counts
    # as absent. A directory, an unreadable file, or a link to a missing
    # target fails.
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if path.is_symlink():
            raise BundleError(f"{OPTIONS_FILENAME}: is a broken symlink. Restore the target or remove the link.")
        return {}
    except UnicodeDecodeError as error:
        raise BundleError(f"{OPTIONS_FILENAME}: not valid UTF-8 ({error.reason}). Correct the encoding.")
    except OSError as error:
        # Reading a directory raises IsADirectoryError on POSIX and
        # PermissionError on Windows. is_dir() names the cause on both.
        # is_dir() follows a link. is_symlink() runs first so the message
        # names the link the operator must replace.
        if path.is_symlink() and path.is_dir():
            raise BundleError(
                f"{OPTIONS_FILENAME}: is a symlink to a directory. Replace the link with a file or remove it."
            )
        if path.is_dir():
            raise BundleError(f"{OPTIONS_FILENAME}: is a directory. Replace it with a file or remove it.")
        raise BundleError(f"{OPTIONS_FILENAME}: cannot read ({error}). Restore the file or remove it.")
    try:
        options = json.loads(raw)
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


def _check_scope_tiers(scope: str, tiers: dict) -> None:
    """Raise when one scope omits a tier that require_every_tier demands."""
    missing = [tier for tier in TIERS if tier not in tiers]
    if missing:
        named = ", ".join(f"'{tier}'" for tier in missing)
        raise BundleError(
            f"{MANIFEST_FILENAME}: scope '{scope}' omits the {named} tier. "
            f"{OPTIONS_FILENAME} requires every scope to declare {', '.join(TIERS)}."
        )


# Only load_build passes this token. render refuses a Build without it. The
# token stops a caller from building header options by mistake. It is not a
# security boundary. Code in the same process can read the token or patch
# this module.
_LOADER_TOKEN = object()


@dataclasses.dataclass(frozen=True)
class Build:
    """The checked manifest and read-only options of one persona directory."""

    root: pathlib.Path
    manifest: dict
    options: types.MappingProxyType
    _token: object = dataclasses.field(default=None, repr=False, compare=False)


def load_manifest(root: pathlib.Path) -> dict:
    """Return the parsed manifest, or raise with a recovery action."""
    return load_build(root).manifest


def load_build(root: pathlib.Path) -> Build:
    """Return the checked manifest and options of one persona.

    The manifest loads first. A broken manifest then reports before a
    broken options file. Each file is parsed once. The options mapping is
    read-only.
    """
    manifest = _load_manifest_file(root)
    options = load_options(root)
    if options.get("require_every_tier"):
        for scope, tiers in manifest.items():
            _check_scope_tiers(scope, tiers)
    return Build(root.resolve(), manifest, types.MappingProxyType(options), _LOADER_TOKEN)


def _checked_build(root: pathlib.Path, build: Build | None) -> Build:
    """Return the persona Build for render, loading it when absent."""
    if build is None:
        return load_build(root)
    if not isinstance(build, Build) or build._token is not _LOADER_TOKEN:
        raise BundleError("render: build must come from load_build. Pass the result of load_build(root).")
    if build.root != root:
        raise BundleError("render: build belongs to another persona directory. Pass the result of load_build(root).")
    return build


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
    _check_manifest_shape(manifest)
    return manifest


def _check_scope_name(scope: str) -> None:
    """Raise when a scope name holds a control character.

    The scope name lands in the header and the output file name. A control
    character would break the header layout.
    """
    if _has_control_character(scope):
        raise BundleError(
            f"{MANIFEST_FILENAME}: scope {scope!r} contains a control character. Use printable characters only."
        )


def _check_manifest_shape(manifest: object) -> None:
    """Raise unless the manifest maps printable scope names to known tiers and source lists."""
    if not isinstance(manifest, dict) or not manifest:
        raise BundleError(f"{MANIFEST_FILENAME}: expected a non-empty object mapping scope to tiers.")
    for scope, tiers in manifest.items():
        _check_scope_name(scope)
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
    # isdigit() also accepts a superscript digit, and int() refuses one.
    return tuple(int(part) if part.isdecimal() else part for part in parts)


def _pattern_matches(root: pathlib.Path, pattern: str) -> list[pathlib.Path]:
    """Return the files one manifest pattern names."""
    # Path.glob() raises NotImplementedError on a pattern with a root or drive.
    if pathlib.PurePath(pattern).anchor:
        raise BundleError(f"{MANIFEST_FILENAME}: source '{pattern}' must be relative. Use a path inside the persona.")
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


def _option_lines(scope: str, options: types.MappingProxyType) -> str:
    """Return the optional header paragraphs between the title and the builder line."""
    # The manifest checks already refuse such a scope. This check keeps the
    # header safe if a later caller reaches it by another path.
    _check_scope_name(scope)
    paragraphs = []
    if options.get("declare_scope"):
        paragraphs.append(f"DECLARED_SCOPE: {scope}\n\n")
    if "disclaimer" in options:
        paragraphs.append(f"{options['disclaimer']}\n\n")
    return "".join(paragraphs)


def _header(persona: str, scope: str, tier: str, names: list[str], options: types.MappingProxyType) -> str:
    """Return the bundle header stating persona, scope, tier, and source order."""
    listing = "\n".join(f"- `{name}`" for name in names)
    pointer = (
        "Each `Detail:` pointer resolves to a section further down this file."
        if tier == "full"
        else "Each `Detail:` pointer resolves to a repository path outside this file."
    )
    return (
        f"# {persona.capitalize()} audit bundle: {scope} ({tier} tier)\n\n"
        f"{_option_lines(scope, options)}"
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
    *,
    build: Build | None = None,
) -> str:
    """Return the rendered bundle text for one scope and tier.

    build defaults to load_build(root). A call without build therefore
    reads bundles.json and bundle_options.json once per call. The build
    command passes one Build to every call and reads each file once. The
    header reads the Build options. A caller cannot pass options of its
    own. manifest must equal the persona bundles.json, so load_build has
    already applied require_every_tier to every scope.
    """
    # The shape check runs first, so a malformed argument fails with the
    # message load_manifest gives for the same defect.
    _check_manifest_shape(manifest)
    root = root.resolve()
    checked = _checked_build(root, build)
    if manifest != checked.manifest:
        raise BundleError("render: manifest differs from bundles.json. Pass the result of load_manifest(root).")
    if scope not in manifest:
        raise BundleError(f"scope '{scope}' is absent from {MANIFEST_FILENAME}. Add it or correct the name.")
    if tier not in manifest[scope]:
        raise BundleError(f"scope '{scope}' does not declare the '{tier}' tier. Add it to {MANIFEST_FILENAME}.")
    cache = {} if cache is None else cache
    options = checked.options
    sources = resolve_sources(root, manifest[scope][tier])
    # as_posix keeps the header identical on every platform.
    names = [path.relative_to(root).as_posix() for path in sources]
    parts = [_header(root.name, scope, tier, names, options)]
    parts += [_read_source(root, path, cache).rstrip("\n") for path in sources]
    return SEPARATOR.join(parts) + "\n"


def _stage(destination: pathlib.Path, data: bytes, mode: int = BUNDLE_FILE_MODE) -> pathlib.Path:
    """Write data with mode to a temporary file beside destination and return its path."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path: pathlib.Path | None = None
    try:
        with tempfile.NamedTemporaryFile("wb", dir=destination.parent, delete=False, suffix=".tmp") as handle:
            temp_path = pathlib.Path(handle.name)
            handle.write(data)
        # NamedTemporaryFile creates mode 600. A new bundle needs the ordinary
        # file mode. A restored bundle needs the mode it held before.
        temp_path.chmod(mode)
    except OSError:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise
    return temp_path


def _write_atomically(destination: pathlib.Path, data: bytes, mode: int = BUNDLE_FILE_MODE) -> None:
    """Write through a temporary file in the destination directory."""
    temp_path = _stage(destination, data, mode)
    try:
        temp_path.replace(destination)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise


def _write_error(root: pathlib.Path, destination: pathlib.Path, error: OSError) -> BundleError:
    """Return the recovery message for one bundle that could not be written."""
    name = destination.relative_to(root).as_posix()
    reason = error.strerror or str(error)
    return BundleError(f"{name}: cannot write ({reason}). Free the path and rebuild.")


def _discard(staged: list[tuple[pathlib.Path, pathlib.Path]]) -> None:
    """Remove every staged temporary file that has not moved into place."""
    for temp_path, _destination in staged:
        temp_path.unlink(missing_ok=True)


def _snapshot(destination: pathlib.Path) -> tuple[bytes, int] | None:
    """Return the bytes and permission bits of an existing bundle, or None."""
    if not destination.is_file():
        return None
    return destination.read_bytes(), stat.S_IMODE(destination.stat().st_mode)


def _restore(root: pathlib.Path, replaced: list[tuple[pathlib.Path, tuple[bytes, int] | None]]) -> list[str]:
    """Put back each replaced bundle. Return one message per bundle left changed.

    Every bundle gets an attempt. One failed restore does not stop the
    rest.
    """
    failures: list[str] = []
    for destination, previous in reversed(replaced):
        try:
            if previous is None:
                destination.unlink(missing_ok=True)
            else:
                _write_atomically(destination, *previous)
        except OSError as error:
            name = destination.relative_to(root).as_posix()
            reason = error.strerror or str(error)
            failures.append(
                f"{name}: cannot restore the previous bundle ({reason}). Restore it from version control and rebuild."
            )
    return failures


def _stage_all(root: pathlib.Path, rendered: list[tuple[pathlib.Path, str]]) -> list[tuple[pathlib.Path, pathlib.Path]]:
    """Stage every bundle beside its destination, or remove the staged files and raise."""
    staged: list[tuple[pathlib.Path, pathlib.Path]] = []
    for destination, text in rendered:
        try:
            staged.append((_stage(destination, text.encode("utf-8")), destination))
        except OSError as error:
            _discard(staged)
            raise _write_error(root, destination, error) from error
    return staged


def _write_all(root: pathlib.Path, rendered: list[tuple[pathlib.Path, str]]) -> None:
    """Replace every bundle, or restore the bundles already replaced and raise.

    Every bundle stages first. A failed replace then restores the bytes and
    mode of the earlier bundles. os.replace either completes or leaves the
    failed destination as it was. A failed restore names each bundle it
    left changed in the error.
    """
    staged = _stage_all(root, rendered)
    replaced: list[tuple[pathlib.Path, tuple[bytes, int] | None]] = []
    for temp_path, destination in staged:
        try:
            previous = _snapshot(destination)
            temp_path.replace(destination)
        except OSError as error:
            _discard(staged)
            messages = [str(_write_error(root, destination, error)), *_restore(root, replaced)]
            raise BundleError(" ".join(messages)) from error
        replaced.append((destination, previous))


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
    build = load_build(root)
    # Every bundle renders before any write. A failed render then leaves
    # the committed bundles untouched.
    rendered = [
        (destination, render(root, scope, tier, build.manifest, cache, build=build))
        for scope, tier, destination in planned_outputs(root, build.manifest)
    ]
    if not check:
        _write_all(root, rendered)
        return [], len(rendered)
    stale: list[str] = []
    for destination, text in rendered:
        current = destination.read_text(encoding="utf-8") if destination.is_file() else None
        if current != text:
            stale.append(destination.relative_to(root).as_posix())
    return stale, 0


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
    except OSError as error:
        # A failed restore after a failed write lands here. The message
        # names the path the operating system reports.
        print(f"error: {error}. Check the persona directory and rebuild.", file=sys.stderr)
        return 1
    if not arguments.check:
        print(f"wrote {written} bundles")
        return 0
    for name in stale:
        print(f"error: {name} does not match its sources. Run {BUILDER_NAME} and commit the result.", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
