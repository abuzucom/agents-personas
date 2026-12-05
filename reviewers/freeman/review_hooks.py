"""Freeman review hooks for the engine: the prescan context and the reply rules.

engine/build_pr_case.py calls case_context in the build stage, which holds
no provider key. engine/run_review.py calls validate_reply on each reply
and canonical_classes on the findings of a BLOCK and its confirmation.
Freeman defines no forced_verdict. Every prescan item is a candidate for the
model to confirm or dismiss.
"""

from __future__ import annotations

import sys
from pathlib import Path

PERSONA_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PERSONA_DIR / "scripts"))

import freeman_prescan  # resolved through the path set above
import freeman_reply  # resolved through the path set above


def case_context(head_dir: Path, changed: list[str], patches: dict[str, str], options: dict) -> dict:
    """Return the prescan, layer, and index context and the files the prescan could not read."""
    context, unreviewed = freeman_prescan.build_prescan(Path(head_dir), changed, patches, options)
    return {"context": context, "unreviewed": unreviewed}


def validate_reply(payload: dict, response: str, envelope: dict) -> list[str]:
    """Return every Freeman finding rule problem in one reply."""
    return freeman_reply.validate(payload, response, envelope)


def canonical_classes(findings: list) -> list[str | None]:
    """Return the parent class of each finding check, or None for a finding without a check.

    A reply can name the sub-check T1.1a or its class T1.1. Both map to T1.1,
    so the BLOCK confirmation sees one class.
    """
    return [
        freeman_reply.class_of(item["check"]) if isinstance(item, dict) and isinstance(item.get("check"), str) else None
        for item in findings
    ]
