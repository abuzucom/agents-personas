"""Test that the finding rules reject only the construction each rule names.

A Fix line fails only when its first sentence is a no-action phrase. A Fix
line that opens with such a phrase and then names a change stays a fix. An
impact line fails only when it calls the finding itself no defect. A line
that says the reviewed code treats input as no violation describes the
defect. A finding block runs past blank lines to the next finding header,
code fence, or markdown heading.
"""

import importlib.util
import json
import unittest
from pathlib import Path

VALIDATOR_PATH = Path(__file__).resolve().parent.parent / "engine" / "check_review_response.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("check_review_response", VALIDATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = _load_validator()

PARTIAL_NO_ACTION_FIXES = (
    "Not required for the API path, but the CLI path needs a check.",
    "Acceptable as written for the parser, but the router needs a check.",
    "No change required in the parser; add the check to the router.",
    "None of the existing checks cover the new path. Add a 401 case.",
)

WHOLE_NO_ACTION_FIXES = (
    "None. Add a 401 case.",
    "Not required; the router already rejects the request.",
    "Acceptable as written: the router already rejects the request.",
    "No change required.",
)

CODE_DESCRIPTIONS = (
    "The handler treats a missing token as not a violation, so the session stays open.",
    "The parser decides the header is not a defect and forwards the request.",
)

FINDING_DISMISSALS = (
    "Not a defect.",
    "It is not a vulnerability.",
    "That is not a security defect in practice.",
    "The check is loud, which is not a defect.",
)

FIELDS = (
    "  What: one sentence.",
    "  Why it matters: an attacker reads every invoice.",
    "  Fix: add the tenant filter.",
)


def _response(report: str) -> str:
    """Return a report that ends in the two verdict lines with one finding."""
    finding = {"severity": "LOW", "class": "2.4", "file": "app.py", "line": 3, "title": "Short title"}
    payload = {"mode": "PR", "verdict": "APPROVE", "findings": [finding]}
    return "\n".join([report, "VERDICT: APPROVE", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _block(why: str = "an attacker reads every invoice.", fix: str = "add the tenant filter.") -> str:
    """Return one finding block with the given impact and fix lines."""
    return "\n".join([
        "[LOW] app.py:3 - Short title",
        "  What: one sentence.",
        f"  Why it matters: {why}",
        f"  Fix: {fix}",
        "  Class: 2.4",
    ])


class NoActionFixScopeTest(unittest.TestCase):
    """Only a Fix line with a no-action first sentence fails."""

    def test_partial_no_action_accepted(self):
        for fix in PARTIAL_NO_ACTION_FIXES:
            with self.subTest(fix=fix):
                self.assertEqual(validator.no_action_fix_lines(_block(fix=fix).split("\n")), [])
                self.assertEqual(validator.validate_response(_response(_block(fix=fix)))[0], "APPROVE")

    def test_whole_no_action_rejected(self):
        for fix in WHOLE_NO_ACTION_FIXES:
            with self.subTest(fix=fix):
                self.assertEqual(validator.no_action_fix_lines(_block(fix=fix).split("\n")), [4])
                with self.assertRaisesRegex(validator.ResponseError, "requires no change"):
                    validator.validate_response(_response(_block(fix=fix)))


class SelfDismissalSubjectTest(unittest.TestCase):
    """Only an impact line that calls the finding itself no defect fails."""

    def test_code_description_accepted(self):
        for why in CODE_DESCRIPTIONS:
            with self.subTest(why=why):
                self.assertEqual(validator.self_dismissal_lines(_block(why=why).split("\n")), [])
                self.assertEqual(validator.validate_response(_response(_block(why=why)))[0], "APPROVE")

    def test_finding_dismissal_rejected(self):
        for why in FINDING_DISMISSALS:
            with self.subTest(why=why):
                self.assertEqual(validator.self_dismissal_lines(_block(why=why).split("\n")), [3])
                with self.assertRaisesRegex(validator.ResponseError, "states that the finding is not a defect"):
                    validator.validate_response(_response(_block(why=why)))


class BlockBoundaryTest(unittest.TestCase):
    """A blank line inside a finding block keeps the fields in the block."""

    def test_blank_after_header_accepted(self):
        report = "\n".join(["[LOW] app.py:3 - Short title", "", *FIELDS])
        self.assertEqual(validator.block_field_problems(report.split("\n"), None), [])
        self.assertEqual(validator.validate_response(_response(report))[0], "APPROVE")

    def test_blank_between_fields_accepted(self):
        report = "\n".join(["[LOW] app.py:3 - Short title", FIELDS[0], "", FIELDS[1], "", FIELDS[2]])
        self.assertEqual(validator.block_field_problems(report.split("\n"), None), [])

    def test_next_header_ends_block(self):
        report = "\n".join(["[LOW] app.py:1 - Bare note", "", "[LOW] app.py:3 - Short title", *FIELDS])
        self.assertEqual(
            validator.block_field_problems(report.split("\n"), None),
            ["report line 1 lacks What:, Why it matters:, Fix:"],
        )

    def test_markdown_heading_ends_block(self):
        report = "\n".join(["[LOW] app.py:1 - Bare note", "", "## Notes", *FIELDS])
        self.assertEqual(
            validator.block_field_problems(report.split("\n"), None),
            ["report line 1 lacks What:, Why it matters:, Fix:"],
        )


if __name__ == "__main__":
    unittest.main()
