"""Load persona hook modules and check what they return.

A persona can ship reviewers/<name>/review_hooks.py with these optional
functions:

- case_context(head_dir, changed, patches, options) -> dict
  Runs in the build stage, which holds no provider key. head_dir holds the
  head tree as plain files. The engine never executes them. The result is
  {"context": {key: [item, ...]}, "unreviewed": [path, ...]}. Each item
  names a changed "file". Each chunk envelope carries the items of its own
  files under REVIEW_TARGET[key]. An item can quote pull request text, so
  it stays in the untrusted section.
engine/run_review.py runs every hook through engine/run_hook.py in a child
process. The child environment holds an allowlist without any credential.
The engine process never imports the hook file.

- validate_reply(payload, response, envelope) -> list[str]
  Returns problems with a reply that passed the engine validator. A problem
  triggers the same single retry as an engine problem. After a retry that
  still narrates, the engine keeps the findings under NEEDS-HUMAN. The
  envelope then holds "allow_narration": true, and a persona with its own
  narration rule skips that rule.
- forced_verdict(context) -> tuple[str, str] | None
  Returns a verdict and its reason that the run takes when it is more
  severe than the chunk verdicts.
- canonical_classes(findings) -> list[str | None]
  Returns one class per finding of a BLOCK and its BLOCK confirmation run.
  The list holds the first run's findings, then the confirmation run's
  findings. Entry i of the result maps finding i, so the hook keeps the
  order and length. The BLOCK confirmation compares these classes in place
  of the raw class. A
  persona that accepts two spellings of one class maps both to one value.
  An entry of None keeps the raw class. A persona without the hook keeps
  the raw class of every finding. A result without one entry per finding,
  or with an entry that is neither a nonempty string nor None, fails the run.
- required_verdict(payload, envelope) -> str | None
  Returns the minimum verdict that the persona tiers demand for the
  findings of one reply. The engine calls it only for a retry reply that
  failed validation. A reply verdict below the minimum rises to it. A
  verdict at or above the minimum stays as written. None, or a persona
  without the hook, leaves every verdict unchanged. A result that is no
  verdict token fails the run.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

REVIEW_HOOKS_NAME = "review_hooks.py"
CONTEXT_RESULT_KEYS = frozenset({"context", "unreviewed"})


def load_module(path: Path, module_name: str) -> ModuleType | None:
    """Return the module at path, or None when the file is absent.

    A symlink could point the engine at code outside the persona directory,
    so only a regular file loads.
    """
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path.name} must be a regular file")
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"{path.name} cannot load as a Python module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_review_hooks(persona_dir: Path) -> ModuleType | None:
    """Return the review hooks of one persona, or None when it ships none."""
    persona_dir = Path(persona_dir)
    return load_module(persona_dir / REVIEW_HOOKS_NAME, f"review_hooks_{persona_dir.name}")


def _check_items(key: object, items: object, changed: set[str]) -> None:
    """Reject a context entry that is not a list of items on changed files."""
    if not isinstance(key, str) or not key:
        raise ValueError("case_context keys must be non-empty strings")
    if not isinstance(items, list) or not all(
        isinstance(item, dict) and isinstance(item.get("file"), str) for item in items
    ):
        raise ValueError(f"case_context '{key}' must be a list of objects with a file")
    outside = sorted({item["file"] for item in items} - changed)
    if outside:
        raise ValueError(f"case_context '{key}' names files outside the changed files: {outside[:5]}")


def check_context_result(result: object, changed: list[str]) -> dict:
    """Return a case_context result after checking its shape."""
    if not isinstance(result, dict) or set(result) != CONTEXT_RESULT_KEYS:
        raise ValueError("case_context result is not an object with exactly the keys context and unreviewed")
    context, unreviewed = result["context"], result["unreviewed"]
    if not isinstance(context, dict):
        raise ValueError("case_context context must be an object")
    changed_set = set(changed)
    for key, items in context.items():
        _check_items(key, items, changed_set)
    if not isinstance(unreviewed, list) or not all(
        isinstance(path, str) and path in changed_set for path in unreviewed
    ):
        raise ValueError("case_context unreviewed must list changed files")
    return result


def chunk_context(context: dict, files: list[str]) -> dict:
    """Return the context items that belong to one chunk's files."""
    selected = set(files)
    return {key: [item for item in items if item["file"] in selected] for key, items in context.items()}
