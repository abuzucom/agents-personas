"""Test that the review run and the eval run both drop a dismissed finding block.

The review run posts the reply without a retry. The eval run drops the same
block and adds a failing grade, so an eval shows a persona that prints a
cleared candidate as a finding.
"""

import json
import unittest

from tests import test_engine_run_eval as eval_fixture
from tests import test_engine_run_review as fixture

run_review = fixture.run_review
run_eval = eval_fixture.run_eval
validator = run_review.check_review_response
BLOCK = (
    "[HIGH] app.py:1 - The value is never read\n"
    "  What: the value is assigned and never read.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value or read it in the check."
)
DISMISSED = (
    "[LOW] app.py:2 - `2` track id literal\n"
    "  What: The call passes a bare integer.\n"
    "  Why it matters: The value is clear from context.\n"
    "  Fix: None required.\n"
    "  Class: M11 (Advisory, dismissed)"
)
ENTRY = {"severity": "HIGH", "file": "app.py", "line": 1}
DISMISSED_ENTRY = {"severity": "LOW", "file": "app.py", "line": 2}


def _reply(blocks: list[str], findings: list[dict], verdict: str = "NEEDS-HUMAN") -> str:
    report = "\n\n".join(["Mode: PR\nScope: one file.", *blocks])
    payload = json.dumps({"mode": "PR", "verdict": verdict, "findings": findings})
    return f"{report}\n\nVERDICT: {verdict} - findings\nVERDICT_JSON: {payload}\n"


class DismissedReviewRunTest(unittest.TestCase):
    """A review run posts the confirmed finding alone and asks for no retry."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def test_dismissed_block_needs_no_retry(self):
        self.script(_reply([BLOCK, DISMISSED], [ENTRY, DISMISSED_ENTRY]))
        result = run_review.run_mode(self.options())
        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(result["findings"], [ENTRY])
        self.assertEqual(result["reports"], [_reply([BLOCK], [ENTRY])])

    def test_only_dismissed_blocks_approve(self):
        self.script(_reply([DISMISSED], [], "APPROVE"))
        result = run_review.run_mode(self.options())
        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual((result["verdict"], result["findings"]), ("APPROVE", []))


class DismissedEvalRunTest(unittest.TestCase):
    """An eval run drops the block and reports the removal as a failing grade."""

    def test_eval_drops_dismissed_block(self):
        cleaned, grades = run_eval.apply_review_rules(_reply([BLOCK, DISMISSED], [ENTRY, DISMISSED_ENTRY]), {})
        self.assertEqual(validator.verdict_json_findings(cleaned.split("\n")), [ENTRY])
        self.assertNotIn("track id literal", cleaned)
        detail = "the engine removed 1 dismissed finding block(s) and 1 matching VERDICT_JSON entries"
        self.assertEqual(grades, [("dismissed findings", False, detail)])

    def test_eval_keeps_confirmed_reply(self):
        reply = _reply([BLOCK], [ENTRY])
        self.assertEqual(run_eval.apply_review_rules(reply, {}), (reply, []))


if __name__ == "__main__":
    unittest.main()
