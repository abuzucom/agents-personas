"""Test the Freeman reply validator rules for the finding check field.

AUDIT.md states two forms. A class with sub-checks takes a sub-check ID in
the check field, for example class T1.1 with check T1.1a. A class without
sub-checks repeats its class ID, for example T1.2 in both fields. A parent
class ID with sub-checks is never a check value. The validator rejects it
because the sub-check severity caps key on the sub-check ID.
"""

import unittest

from tests import engine_loader

ENGINE_DIR = engine_loader.REPO_ROOT / "engine"
PERSONA_DIR = engine_loader.REPO_ROOT / "reviewers" / "freeman"
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}

with engine_loader.isolated_imports():
    persona_hooks = engine_loader.load_module("persona_hooks", ENGINE_DIR / "persona_hooks.py")
    hooks = persona_hooks.load_review_hooks(PERSONA_DIR)


def _problems(finding_class: str, check: str, severity: str = "HIGH") -> list[str]:
    """Return the validator problems for one PR finding."""
    finding = {
        "severity": severity,
        "class": finding_class,
        "check": check,
        "file": "tests/test_fees.py",
        "line": 12,
        "title": "Assertion accepts any fee",
        "consequence": "A wrong late fee passes the suite.",
    }
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": [finding]}
    envelope = {"TRUSTED_CONTEXT": {"persona": "freeman", "options": dict(OPTIONS)}}
    return hooks.validate_reply(payload, "", envelope)


class CheckFieldRulesTest(unittest.TestCase):
    """The validator enforces both check field forms."""

    def test_parent_class_check_fails(self):
        expected = "finding 1 check 'T1.1' is not an AUDIT.md check. Use a check ID such as T1.1a."
        self.assertEqual(_problems("T1.1", "T1.1"), [expected])

    def test_subcheck_check_passes(self):
        self.assertEqual(_problems("T1.1", "T1.1a"), [])

    def test_plain_class_check_passes(self):
        self.assertEqual(_problems("T1.2", "T1.2"), [])

    def test_subcheck_cap_still_applies(self):
        expected = "finding 1 severity HIGH exceeds the LOW cap of T1.1h."
        self.assertEqual(_problems("T1.1", "T1.1h"), [expected])


if __name__ == "__main__":
    unittest.main()
