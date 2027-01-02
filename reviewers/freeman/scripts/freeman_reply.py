"""Check a Freeman reply against the AUDIT.md finding rules.

The engine validator checks the verdict line, the VERDICT_JSON shape, and
the finding_rules key set. This module adds the rules the engine cannot know:

- each check exists and belongs to the finding class
- a class equal to the check ID passes and stays unchanged
- severity caps hold for T7.6, T1.1h, T8.3b, and Advisory classes
- a PR reply reports Advisory findings only when include_advisory holds true
- each finding states a consequence
"""

from __future__ import annotations

import string
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PERSONA_DIR = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import check_audit_policy  # resolved through the path set above

KNOWN_CHECKS = frozenset(check_audit_policy.parse_checks(PERSONA_DIR))
CLASS_TIERS = check_audit_policy.CLASS_TIERS
SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
CLASS_CAPS = {"T7.6": "MEDIUM"}
CHECK_CAPS = {"T1.1h": "LOW", "T8.3b": "LOW"}
ADVISORY_CAP = "LOW"
REVIEW_JSON_MODE = "PR"
MAX_QUOTED_CHARS = 80
QUOTE_CUT_MARKER = " [cut]"


def quote_value(value: object) -> str:
    """Return a reply value for a problem text, cut to MAX_QUOTED_CHARS.

    The retry prompt repeats each problem. A long value would crowd out the
    problems after it.
    """
    text = str(value)
    return text if len(text) <= MAX_QUOTED_CHARS else text[:MAX_QUOTED_CHARS] + QUOTE_CUT_MARKER


def class_of(check: str) -> str:
    """Return the class ID of a check ID, for example T1.1 for T1.1a."""
    return check.rstrip(string.ascii_lowercase)


def severity_cap(check: str) -> str | None:
    """Return the highest severity a check may carry, or None when no cap applies."""
    if check in CHECK_CAPS:
        return CHECK_CAPS[check]
    if CLASS_TIERS.get(class_of(check)) == "Advisory":
        return ADVISORY_CAP
    return CLASS_CAPS.get(class_of(check))


def include_advisory(envelope: dict) -> bool:
    """Return the trusted include_advisory value the envelope carries."""
    options = envelope.get("TRUSTED_CONTEXT", {}).get("options", {})
    return isinstance(options, dict) and options.get("include_advisory") is True


def finding_problems(index: int, finding: dict, review_mode: bool, advisory_allowed: bool) -> list[str]:
    """Return the problems of one finding."""
    label = f"finding {index}"
    check = finding.get("check")
    if not isinstance(check, str) or check not in KNOWN_CHECKS:
        return [f"{label} check '{quote_value(check)}' is not an AUDIT.md check. Use a check ID such as T1.1a."]
    problems = []
    # The class field holds the check ID or its parent class. Both name the same class.
    finding_class = finding.get("class")
    if finding_class not in (check, class_of(check)):
        found = quote_value(finding_class)
        problems.append(f"{label} check {check} belongs to class {class_of(check)}, not {found}.")
    cap = severity_cap(check)
    severity = finding.get("severity")
    rank = SEVERITY_RANK.get(severity, 0) if isinstance(severity, str) else 0
    if cap and rank > SEVERITY_RANK[cap]:
        problems.append(f"{label} severity {severity} exceeds the {cap} cap of {check}.")
    if review_mode and CLASS_TIERS.get(class_of(check)) == "Advisory" and not advisory_allowed:
        problems.append(f"{label} reports Advisory check {check} while include_advisory is false. Drop the finding.")
    consequence = finding.get("consequence")
    if not isinstance(consequence, str) or not consequence.strip():
        problems.append(f"{label} states no consequence. Name the regression or the misleading effect.")
    return problems


def validate(payload: dict, response: str, envelope: dict) -> list[str]:
    """Return every Freeman rule problem in one reply."""
    del response
    findings = payload.get("findings")
    if not isinstance(findings, list):
        return ["VERDICT_JSON findings must be a list."]
    review_mode = payload.get("mode") == REVIEW_JSON_MODE
    advisory_allowed = include_advisory(envelope)
    problems = []
    for index, finding in enumerate(findings, 1):
        if not isinstance(finding, dict):
            problems.append(f"finding {index} must be an object.")
            continue
        problems += finding_problems(index, finding, review_mode, advisory_allowed)
    return problems
