"""Freeman eval checks beyond the engine core, loaded by engine/run_eval.py.

Each expected.json names the checks a case exercises in `covers` and the
checks it should trigger in `expected_checks`. A tests-mode verdict follows
the tiers of the expected checks. Every check needs one positive case and
one negative case across the tree.
"""

from __future__ import annotations

import string
import sys
from pathlib import Path

PERSONA_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PERSONA_DIR / "scripts"))

import check_audit_policy  # resolved through the path set above

REVIEW_MODE = "tests"
TRIAGE_MODE = "triage"
KNOWN_CHECKS = tuple(check_audit_policy.parse_checks(PERSONA_DIR))
CLASS_TIERS = check_audit_policy.CLASS_TIERS
# Capped checks and classes never rate HIGH, so they never drive BLOCK.
CAPPED_CHECKS = frozenset({"T1.1h", "T8.3b"})
CAPPED_CLASSES = frozenset({"T7.6"})
ROUTES = frozenset({"euler", "foucault", "adorno", "havel", "generay"})
LIST_KEYS = ("expected_classes", "expected_checks", "covers")
REQUIRED_KEYS = (*LIST_KEYS, "expect_json")


def class_of(check: str) -> str:
    """Return the class ID of a check ID, for example T1.1 for T1.1a."""
    return check.rstrip(string.ascii_lowercase)


def _is_string_list(value: object) -> bool:
    """Return whether a value is a list of strings."""
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _shape_problems(expected: dict) -> list[str]:
    """Return problems in key presence and field types."""
    problems = [f"missing key '{key}'" for key in REQUIRED_KEYS if key not in expected]
    problems += [f"{key} must be a list of strings" for key in LIST_KEYS if not _is_string_list(expected.get(key, []))]
    if not isinstance(expected.get("expect_json", False), bool):
        problems.append("expect_json must be a boolean")
    if not isinstance(expected.get("notes"), str) or not expected["notes"].strip():
        problems.append("notes must be a non-empty string")
    for key in ("high_checks", "out_of_scope"):
        if not _is_string_list(expected.get(key, [])):
            problems.append(f"{key} must be a list of strings")
    options = expected.get("options", {})
    if not isinstance(options, dict) or not isinstance(options.get("include_advisory", False), bool):
        problems.append("options.include_advisory must be a boolean")
    return problems


def _check_problems(expected: dict) -> list[str]:
    """Return problems in check IDs, covers, classes, routes, and high checks."""
    covers, checks = expected["covers"], expected["expected_checks"]
    known = set(KNOWN_CHECKS)
    problems = [f"unknown check '{item}'" for item in [*covers, *checks] if item not in known]
    problems += [f"expected check '{item}' is outside covers" for item in checks if item not in covers]
    classes = sorted({class_of(item) for item in checks})
    if sorted(expected["expected_classes"]) != classes:
        problems.append(f"expected_classes must equal {classes}")
    routes = expected.get("out_of_scope", [])
    problems += [f"unknown out_of_scope persona '{item}'" for item in routes if item not in ROUTES]
    for item in expected.get("high_checks", []):
        if item not in checks:
            problems.append(f"high check '{item}' is outside expected_checks")
        elif item in CAPPED_CHECKS or class_of(item) in CAPPED_CLASSES:
            problems.append(f"high check '{item}' has a severity cap below HIGH")
        elif CLASS_TIERS.get(class_of(item)) != "Graded":
            problems.append(f"high check '{item}' needs a Graded class")
    return problems


def required_verdict(expected: dict) -> str:
    """Return the tests-mode verdict the expected checks and high checks imply."""
    tiers = {CLASS_TIERS.get(class_of(item)) for item in expected["expected_checks"]}
    uncapped_high = [
        item
        for item in expected.get("high_checks", [])
        if item not in CAPPED_CHECKS and class_of(item) not in CAPPED_CLASSES
    ]
    if "Blocking" in tiers or uncapped_high:
        return "BLOCK"
    if "Escalate" in tiers:
        return "NEEDS-HUMAN"
    return "APPROVE"


def _verdict_problems(expected: dict) -> list[str]:
    """Return tests-mode problems in the verdict and the advisory gate."""
    problems = []
    advisory = [item for item in expected["expected_checks"] if CLASS_TIERS.get(class_of(item)) == "Advisory"]
    if advisory and not expected.get("options", {}).get("include_advisory", False):
        problems.append(f"Advisory checks {advisory} need options.include_advisory true")
    verdict = expected.get("expected_verdict")
    required = required_verdict(expected)
    if verdict != required:
        problems.append(
            f"expected_verdict {verdict} conflicts with the checks. The checks require {required}. "
            "A Graded BLOCK names its checks in high_checks."
        )
    return problems


def validate_expected(mode: str, expected: dict) -> list[str]:
    """Return Freeman structure problems for one expected.json."""
    problems = _shape_problems(expected)
    if problems:
        return problems
    problems = _check_problems(expected)
    if mode == REVIEW_MODE:
        problems += _verdict_problems(expected)
    return problems


def validate_case(case: dict) -> list[str]:
    """Return the Freeman fixture rule problems for one case."""
    names = case["files"]
    if case["mode"] == REVIEW_MODE:
        return [] if "diff.patch" in names else ["tests mode requires diff.patch"]
    if case["mode"] == TRIAGE_MODE:
        return [] if "log.txt" in names else ["triage mode requires log.txt"]
    return [] if any(name.startswith("input.") for name in names) else ["local mode requires an input.<ext> file"]
