"""Test the shared rules that a finding must state a defect and a required fix.

A report block with a Fix line that requires no change is not a finding.
A block with a "Why it matters:" line that calls the finding no defect
is not a finding either. engine/check_review_response.py rejects the
reply for every persona. The engine retry asks the model to drop or
rewrite the block.
"""

import importlib.util
import json
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
VALIDATOR_PATH = ENGINE_DIR / "check_review_response.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("check_review_response", VALIDATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = _load_validator()

NO_ACTION_FIXES = (
    "None required.",
    "None required. Optionally assert the discovered label.",
    "None needed.",
    "None.",
    "Acceptable as written.",
    "Acceptable as written. If the runtime grows, split the class.",
    "Acceptable as is.",
    "Acceptable.",
    "Acceptable. If the module adds a class, select the shard by name.",
    "Acceptable as-is.",
    "No change required.",
    "No changes needed.",
    "No fix required.",
    "No action needed.",
    "Nothing to fix.",
    "Not required.",
    "N/A",
    "Advisory only.",
    "Advisory only. Consider splitting the shard later.",
)

REAL_FIXES = (
    "Pass the value as a bound parameter.",
    "Nonetheless reject the request before the query runs.",
    "No-op handlers must return 403. Add the check before dispatch.",
    "Acceptance tests must cover the 401 path. Add one.",
)


SELF_DISMISSALS = (
    "This is a release-process conflict, not a security defect.",
    "Two versions on one date is not a decrease, so this is not a violation.",
    "This is a coverage gap, not a defect.",
    "The failure is loud, so this is more a maintenance coupling than a defect.",
    "The shard is test-only, so there is no security impact.",
    "This is NOT A VULNERABILITY in any deployed path.",
)

REAL_IMPACTS = (
    "An attacker reads every tenant's invoices.",
    "The check treats an expired token as valid, so a stolen token never stops working.",
    "The parser does not reject a defective header, so a smuggled request reaches the backend.",
)


def _report(fix: str, indent: str = "  ", why: str = "one sentence.") -> str:
    """Return one finding block in the shared persona report format."""
    return "\n".join([
        "[LOW] app.py:3 - Short title",
        f"{indent}What: one sentence.",
        f"{indent}Why it matters: {why}",
        f"{indent}Fix: {fix}",
        f"{indent}Class: 2.13",
    ])


def _response(report: str) -> str:
    """Return a report that ends in the two verdict lines with one finding."""
    finding = {"severity": "LOW", "class": "2.13", "file": "app.py", "line": 3, "title": "Short title"}
    payload = {"mode": "PR", "verdict": "APPROVE", "findings": [finding]}
    lines = [report, "VERDICT: APPROVE", "VERDICT_JSON: " + json.dumps(payload)]
    return "\n".join(lines) + "\n"


class NoActionFindingTest(unittest.TestCase):
    """A finding with a Fix line that requires no change fails validation."""

    def test_no_action_fix_rejected(self):
        for fix in NO_ACTION_FIXES:
            with self.subTest(fix=fix):
                with self.assertRaisesRegex(validator.ResponseError, "requires no change"):
                    validator.validate_response(_response(_report(fix)))

    def test_no_action_fix_case_insensitive(self):
        with self.assertRaises(validator.ResponseError):
            validator.validate_response(_response(_report("NONE REQUIRED")))

    def test_bullet_fix_line_rejected(self):
        with self.assertRaises(validator.ResponseError):
            validator.validate_response(_response(_report("Acceptable as written.", indent="- ")))

    def test_fenced_report_still_rejected(self):
        report = "```\n" + _report("None required.") + "\n```"
        with self.assertRaises(validator.ResponseError):
            validator.validate_response(_response(report))

    def test_rejection_names_report_line(self):
        with self.assertRaisesRegex(validator.ResponseError, r"report line\(s\) 4\b"):
            validator.validate_response(_response(_report("None required.")))

    def test_rejection_offers_rewrite_or_removal(self):
        with self.assertRaisesRegex(validator.ResponseError, "remove each such block or rewrite its Fix line"):
            validator.validate_response(_response(_report("None required. Add the missing 401 check.")))

    def test_rejection_survives_narration_allowance(self):
        with self.assertRaises(validator.ResponseError):
            validator.validate_response(_response(_report("None required.")), allow_narration=True)

    def test_rejection_is_not_narration(self):
        try:
            validator.validate_response(_response(_report("None required.")))
        except validator.ResponseError as error:
            self.assertNotIsInstance(error, validator.NarrationError)
        else:
            self.fail("a no-action finding passed validation")

    def test_real_fix_accepted(self):
        for fix in REAL_FIXES:
            with self.subTest(fix=fix):
                verdict, _payload = validator.validate_response(_response(_report(fix)))
                self.assertEqual(verdict, "APPROVE")


class SelfDismissedFindingTest(unittest.TestCase):
    """A finding with an impact line that calls the finding no defect fails validation."""

    def test_self_dismissal_rejected(self):
        for why in SELF_DISMISSALS:
            with self.subTest(why=why):
                report = _report("Pass the value as a bound parameter.", why=why)
                with self.assertRaisesRegex(validator.ResponseError, "states that the finding is not a defect"):
                    validator.validate_response(_response(report))

    def test_self_dismissal_names_line(self):
        report = _report("Pass the value as a bound parameter.", why=SELF_DISMISSALS[0])
        with self.assertRaisesRegex(validator.ResponseError, r"report line\(s\) 3\b"):
            validator.validate_response(_response(report))

    def test_dismissal_in_what_accepted(self):
        report = _report("Reject the request.").replace("What: one sentence.", "What: this is not a violation path.")
        verdict, _payload = validator.validate_response(_response(report))
        self.assertEqual(verdict, "APPROVE")

    def test_real_impact_accepted(self):
        for why in REAL_IMPACTS:
            with self.subTest(why=why):
                report = _report("Pass the value as a bound parameter.", why=why)
                verdict, _payload = validator.validate_response(_response(report))
                self.assertEqual(verdict, "APPROVE")

    def test_dismissal_survives_narration_allowance(self):
        report = _report("Pass the value as a bound parameter.", why=SELF_DISMISSALS[0])
        with self.assertRaises(validator.ResponseError):
            validator.validate_response(_response(report), allow_narration=True)


if __name__ == "__main__":
    unittest.main()
