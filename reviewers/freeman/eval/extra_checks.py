"""Freeman eval checks beyond the engine core, loaded by engine/run_eval.py.

Each expected.json names the checks a case exercises in `covers` and the
checks it should trigger in `expected_checks`. A tests-mode verdict follows
the tiers of the expected checks. Every check needs one positive case and
one negative case across the tree.

A live reply gets these grades beyond the engine core:
- the VERDICT_JSON check IDs equal expected_checks
- each high_checks entry carries a HIGH finding
- each out_of_scope persona has its own `Out of scope:` line
- every finding follows the freeman_reply.py rules under the case options

build_model_input places the case options in TRUSTED_CONTEXT.options, the
field the CI envelope uses.
"""

from __future__ import annotations

import json
import string
import sys
from pathlib import Path

PERSONA_DIR = Path(__file__).resolve().parent.parent
ENGINE_DIR = PERSONA_DIR.parent.parent / "engine"
sys.path.insert(0, str(PERSONA_DIR / "scripts"))
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import check_audit_policy  # resolved through the path set above
import freeman_reply  # resolved through the path set above
from run_eval import default_model_input, json_companion  # resolved through the path set above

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


def trusted_options(case: dict) -> dict:
    """Return the trusted options of one case with include_advisory as a boolean."""
    options = case["expected"].get("options", {})
    return {"include_advisory": isinstance(options, dict) and options.get("include_advisory") is True}


def build_model_input(case: dict, system_prompt: str) -> str:
    """Return the engine eval envelope with the case options in TRUSTED_CONTEXT."""
    envelope = json.loads(default_model_input(case, system_prompt))
    envelope["TRUSTED_CONTEXT"] = {"options": trusted_options(case)}
    return json.dumps(envelope, ensure_ascii=True, sort_keys=True)


ROUTE_PREFIX = "Out of scope:"
ROUTE_REASON_SEPARATOR = " - "


def _reported_checks(findings: list, severity: str | None = None) -> set[str] | None:
    """Return the string check IDs of the findings, or None when one is malformed.

    A model reply is untrusted. A non-string check value would raise on the
    set build, so it fails the grade instead.
    """
    checks = set()
    for item in findings:
        if not isinstance(item, dict) or not isinstance(item.get("check"), str):
            return None
        if severity is None or item.get("severity") == severity:
            checks.add(item["check"])
    return checks


def _checks_grade(expected: dict, findings: list) -> tuple[str, bool, str]:
    """Grade the reported check IDs against expected_checks."""
    reported = _reported_checks(findings)
    if reported is None:
        return ("freeman checks", False, "VERDICT_JSON carries a finding without a string check")
    wanted = set(expected["expected_checks"])
    problems = [f"missing expected check {item}" for item in sorted(wanted - reported)]
    problems += [f"unexpected check {item}" for item in sorted(reported - wanted)]
    return ("freeman checks", not problems, "; ".join(problems) or "checks match")


def _high_checks_grade(expected: dict, findings: list) -> tuple[str, bool, str]:
    """Grade that every high_checks entry carries a HIGH finding."""
    high = _reported_checks(findings, "HIGH")
    if high is None:
        return ("freeman high checks", False, "VERDICT_JSON carries a finding without a string check")
    missing = [item for item in expected["high_checks"] if item not in high]
    detail = f"no HIGH finding for {', '.join(missing)}" if missing else "high checks rated HIGH"
    return ("freeman high checks", not missing, detail)


def _route_targets(response: str) -> set[str]:
    """Return the persona token each `Out of scope:` line names.

    The token runs from the prefix to the reason separator. A line that
    names a longer token or two personas matches neither persona.
    """
    targets = set()
    for line in response.splitlines():
        if line.startswith(ROUTE_PREFIX):
            target = line[len(ROUTE_PREFIX) :].split(ROUTE_REASON_SEPARATOR, 1)[0]
            targets.add(target.strip().casefold())
    return targets


def _routes_grade(expected: dict, targets: set[str]) -> tuple[str, bool, str]:
    """Grade the routes: each expected persona has its own line, and every route names a known persona.

    A known extra route passes. A reply can route a real defect the case
    does not list.
    """
    missing = [item for item in expected.get("out_of_scope", []) if item.casefold() not in targets]
    unknown = sorted(targets - ROUTES)
    problems = []
    if missing:
        problems.append(f"no Out of scope line names exactly {', '.join(missing)}")
    if unknown:
        problems.append(f"Out of scope line names unknown persona {', '.join(unknown)}")
    return ("freeman routes", not problems, "; ".join(problems) or "routes named")


def grade_response(case: dict, response: str) -> list[tuple[str, bool, str]]:
    """Return the Freeman grades beyond the engine verdict and JSON syntax grades."""
    expected = case["expected"]
    grades = []
    targets = _route_targets(response)
    if expected.get("out_of_scope") or targets:
        grades.append(_routes_grade(expected, targets))
    if not expected.get("expect_json"):
        return grades
    payload, detail = json_companion(response)
    if payload is None:
        return [*grades, ("freeman checks", False, detail)]
    # json_companion already requires a findings list. The grader checks it
    # again, so a change in that contract fails the grade and never raises.
    findings = payload.get("findings")
    if not isinstance(findings, list):
        return [*grades, ("freeman checks", False, "VERDICT_JSON carries no findings list")]
    grades.append(_checks_grade(expected, findings))
    if expected.get("high_checks"):
        grades.append(_high_checks_grade(expected, findings))
    envelope = {"TRUSTED_CONTEXT": {"options": trusted_options(case)}}
    problems = freeman_reply.validate(payload, response, envelope)
    grades.append(("freeman finding rules", not problems, " ".join(problems) or "findings follow AUDIT.md"))
    return grades
