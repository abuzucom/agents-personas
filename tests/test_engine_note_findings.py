"""Test that a finding block cannot carry a note in place of a defect.

A review model that may not narrate can move its notes into finding blocks
with a Fix line that asks for nothing. The validator rejects those blocks so
the engine retries the chunk. The cases below come from a Foucault reply that
passed the validator with notes stored as LOW findings.
"""

import importlib.util
import json
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
SPEC = importlib.util.spec_from_file_location("check_review_response", ENGINE_DIR / "check_review_response.py")
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)

REQUIRED_FIX = "Fix: Replace the f-string with a parameterized query."
REQUIRED_IMPACT = "Why it matters: A crafted name reads every row of the users table."


def _response(fix_line: str, impact_line: str = REQUIRED_IMPACT) -> str:
    """Return a PR reply with one LOW finding block that uses the given lines."""
    finding = {"severity": "LOW", "class": "2.5", "file": "app/db.py", "line": 12, "title": "Query concatenation"}
    payload = {"mode": "PR", "verdict": "APPROVE", "findings": [finding]}
    return "\n".join((
        "**Mode:** PR",
        "Scope: app/db.py",
        "Unseen: callers",
        "",
        "[LOW] app/db.py:12 - Query concatenation",
        "  What: The lookup builds SQL with an f-string.",
        f"  {impact_line}",
        f"  {fix_line}",
        "  Class: 2.5",
        "",
        "VERDICT: APPROVE - one LOW finding",
        f"VERDICT_JSON: {json.dumps(payload)}",
    ))


NO_ACTION_MESSAGE = "requires no change"
SELF_DISMISSAL_MESSAGE = "states that the finding is not a defect"


def _assert_rejected(case: unittest.TestCase, response: str, message: str = NO_ACTION_MESSAGE) -> None:
    """Assert that the validator rejects the reply through the rule that names message."""
    with case.assertRaisesRegex(validator.ResponseError, message):
        validator.validate_response(response, "PR")


class NoteFindingTest(unittest.TestCase):
    """A finding block states a defect and a required change, never a note."""

    def test_required_fix_passes(self):
        self.assertEqual(validator.validate_response(_response(REQUIRED_FIX), "PR")[0], "APPROVE")

    def test_conditional_no_change_rejected(self):
        _assert_rejected(self, _response("Fix: No change required unless the release date differs."))

    def test_no_change_beyond_rejected(self):
        _assert_rejected(self, _response("Fix: No change required beyond correcting the installer description."))

    def test_confirm_only_fix_rejected(self):
        _assert_rejected(self, _response("Fix: Confirm both paths are tracked by `git ls-files`."))

    def test_consider_only_fix_rejected(self):
        _assert_rejected(self, _response("Fix: Consider adding a comment."))

    def test_optional_fix_rejected(self):
        _assert_rejected(self, _response("Fix: Optionally rename the helper."))

    def test_no_defect_impact_rejected(self):
        impact = "Why it matters: No defect; noted only because the comment is the only change in this hunk."
        _assert_rejected(self, _response(REQUIRED_FIX, impact), SELF_DISMISSAL_MESSAGE)

    def test_when_qualifier_rejected(self):
        _assert_rejected(self, _response("Fix: No change required when the parser changes."))

    def test_while_qualifier_rejected(self):
        _assert_rejected(self, _response("Fix: No change required while the flag stays off."))

    def test_later_no_defect_rejected(self):
        # A later sentence that dismisses the finding still marks a note.
        impacts = (
            "Why it matters: The change is correct. No defect exists.",
            "Why it matters: The entry is consistent with the diff; no defect. Recorded for completeness.",
        )
        for impact in impacts:
            with self.subTest(impact=impact):
                _assert_rejected(self, _response(REQUIRED_FIX, impact), SELF_DISMISSAL_MESSAGE)

    def test_no_vulnerability_but_passes(self):
        # A dismissal that a "but" clause overturns names a real harm.
        impact = "Why it matters: No vulnerability is introduced here, but the missing check admits an unsigned body."
        self.assertEqual(validator.validate_response(_response(REQUIRED_FIX, impact), "PR")[0], "APPROVE")

    def test_midline_note_verbs_pass(self):
        # The note openers bind to the start of the Fix text. A required fix
        # that uses those words later in the line stays a fix.
        fixes = (
            "Fix: Replace the parser and confirm the new grammar is accepted.",
            "Fix: Add the check and consider the timeout.",
            "Fix: Add the tenant filter. No change required unless the router changes.",
            "Fix: Bound the retry loop and optionally log each attempt.",
        )
        for fix in fixes:
            with self.subTest(fix=fix):
                self.assertEqual(validator.validate_response(_response(fix), "PR")[0], "APPROVE")

    def test_verify_fix_passes(self):
        # Verify names a required control in several personas, such as
        # verifying a webhook signature. It stays a required fix.
        response = _response("Fix: Verify the provider signature over the raw body.")
        self.assertEqual(validator.validate_response(response, "PR")[0], "APPROVE")


if __name__ == "__main__":
    unittest.main()
