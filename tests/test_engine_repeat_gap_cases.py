"""Test the repeat and distinct findings paths that the persona reviews named as untested.

The cases cover a VERDICT_JSON line outside the tail, an oversized looping
reply run end to end, the chunk repeat count on each attempt, a narrating
reply that also refers back, two eval grade combinations, a failure record
without a repeat count, and a prompt that already holds two rules.
"""

import json
import unittest

from tests import test_engine_run_eval as eval_fixture
from tests import test_engine_run_review as fixture

run_review = fixture.run_review
run_eval = eval_fixture.run_eval
validator = run_review.check_review_response
envelope = run_review.envelope
review_output = run_review.review_output
SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
BLOCK = (
    "[HIGH] app.py:1 - The value is never read\n"
    "  What: the value is assigned and never read.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value or read it in the check."
)
RETITLED = BLOCK.replace("The value is never read", "The assignment is dead")
REFERRING = (
    "[HIGH] app.py:1 - The value repeats the defect\n"
    "  What: Same as above.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value."
)
ENTRY = {"severity": "HIGH", "file": "app.py", "line": 1}
OTHER_ENTRY = {"severity": "HIGH", "file": "app.py", "line": 2}


def _payload(findings: list[dict], verdict: str = "NEEDS-HUMAN") -> str:
    return "VERDICT_JSON: " + json.dumps({"mode": "PR", "verdict": verdict, "findings": findings})


def _reply(blocks: list[str], findings: list[dict], verdict: str = "NEEDS-HUMAN", opening: str = "") -> str:
    report = "\n\n".join(["Mode: PR\nScope: one file.", *([opening] if opening else []), *blocks])
    return f"{report}\n\nVERDICT: {verdict} - findings\n{_payload(findings, verdict)}\n"


def _note(count: int) -> str:
    return f"The engine removed {count} repeated finding block(s) from the model replies before validation."


class JsonPlacementTest(unittest.TestCase):
    """A VERDICT_JSON line outside the tail keeps its entries, and the reply fails validation."""

    # A finding block keeps blank lines and runs until the next header, fence, or
    # heading. A VERDICT_JSON line above the final VERDICT line joins the last
    # block, so that block differs from its copy and nothing is removed.

    def test_json_before_verdict_kept(self):
        reply = f"{BLOCK}\n\n{BLOCK}\n\n{_payload([ENTRY, ENTRY])}\nVERDICT: NEEDS-HUMAN - findings\n"
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned, (reply, 0, 0))
        self.assertEqual(cleaned.response.count(json.dumps(ENTRY)), 2)
        with self.assertRaisesRegex(validator.ResponseError, "VERDICT_JSON must be the final report line"):
            validator.validate_response(cleaned.response, "PR", SEVERITY_RULES)

    def test_reply_without_verdict_line(self):
        reply = f"{BLOCK}\n\n{BLOCK}\n\n{_payload([ENTRY, ENTRY])}\n"
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned, (reply, 0, 0))
        self.assertEqual(cleaned.response.count(json.dumps(ENTRY)), 2)
        with self.assertRaisesRegex(validator.ResponseError, "no VERDICT line at column zero"):
            validator.validate_response(cleaned.response, "PR", SEVERITY_RULES)


class RunPathTest(unittest.TestCase):
    """The run path counts repeats per chunk and keeps the oversized and narrating failures."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def test_oversized_looping_reply_fails(self):
        copies = validator.RESPONSE_LIMIT // len(BLOCK) + 1
        oversized = _reply([BLOCK] * copies, [ENTRY])
        self.script(oversized, oversized)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))
        attempts = result["chunk_results"][0]["attempts"]
        self.assertEqual([item["problem"] for item in attempts], ["response exceeds the configured limit"] * 2)
        self.assertEqual([item["repeats_removed"] for item in attempts], [0, 0])
        # The record cuts each reply to its bound. No repeat removal ran, so the cut text is the reply start.
        self.assertTrue(all(oversized.startswith(item["reply"]) and BLOCK in item["reply"] for item in attempts))

    def test_failed_attempt_counted(self):
        self.script(_reply([BLOCK, BLOCK, REFERRING], [ENTRY, OTHER_ENTRY]), _reply([BLOCK], [ENTRY]))
        result = run_review.run_mode(self.options())
        self.assertEqual(len(self.prompts()), 2)
        self.assertEqual(result["notes"], [_note(1)])

    def test_first_attempt_counted(self):
        self.script(_reply([BLOCK, BLOCK, BLOCK], [ENTRY]))
        result = run_review.run_mode(self.options())
        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(result["notes"], [_note(2)])

    def test_narrating_reference_gets_no_fallback(self):
        narrating = _reply([BLOCK, REFERRING], [ENTRY, OTHER_ENTRY], opening="I traced the value through the module.")
        self.script(narrating, narrating)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))
        chunk = result["chunk_results"][0]
        self.assertIn("refers to another finding", chunk["report"])
        self.assertTrue(all("refers to another finding" in item["problem"] for item in chunk["attempts"]))


class EvalGradeTest(unittest.TestCase):
    """Eval adds every grade that a combined reply earns."""

    def test_mismatch_left_after_removal(self):
        cleaned, grades = run_eval.apply_review_rules(_reply([BLOCK, BLOCK, BLOCK], [ENTRY, ENTRY, OTHER_ENTRY]), {})
        self.assertEqual(validator.verdict_json_findings(cleaned.split("\n")), [ENTRY, OTHER_ENTRY])
        self.assertEqual(
            grades,
            [
                (
                    "repeated findings",
                    False,
                    "the engine removed 2 repeated finding block(s) and 1 repeated VERDICT_JSON entries",
                ),
                (
                    "entry count",
                    False,
                    "VERDICT_JSON holds 2 entries for 1 finding block(s). Keep one VERDICT_JSON entry per block",
                ),
            ],
        )

    def test_repeat_and_restatement_grades(self):
        cleaned, grades = run_eval.apply_review_rules(_reply([BLOCK, BLOCK, RETITLED], [ENTRY, ENTRY, OTHER_ENTRY]), {})
        header_line = cleaned.split("\n").index("[HIGH] app.py:1 - The assignment is dead") + 1
        self.assertEqual(
            grades,
            [
                (
                    "repeated findings",
                    False,
                    "the engine removed 1 repeated finding block(s) and 1 repeated VERDICT_JSON entries",
                ),
                (
                    "restated findings",
                    False,
                    f"the finding block on cleaned reply line(s) {header_line} repeats an earlier one",
                ),
            ],
        )


class OutputShapeTest(unittest.TestCase):
    """The failure comment and the prompt helper handle partial input."""

    def test_attempt_without_count(self):
        failure = {
            "persona": "euler",
            "mode": "quality",
            "head_sha": "abc",
            "error": "invalid response after one retry",
            "attempts": [{"reply": "first reply", "problem": "no VERDICT line at column zero"}],
        }
        comment = review_output.failure_comment_body(failure)
        self.assertIn("### Attempt 1", comment)
        self.assertIn("first reply", comment)
        self.assertNotIn("repeated finding block(s)", comment)

    def test_prompt_with_two_rules(self):
        # A prompt that already holds the contract keeps it in place. Only the missing rule follows.
        prompt = f"Persona.\n\n{envelope.REPORT_CONTRACT}\n"
        result = envelope.with_review_rules(prompt)
        for rule in (envelope.FENCE_RULE, envelope.REPORT_CONTRACT):
            self.assertEqual(result.count(rule), 1)
        self.assertTrue(result.startswith(prompt.rstrip()))
        self.assertLess(result.index(envelope.REPORT_CONTRACT), result.index(envelope.FENCE_RULE))


if __name__ == "__main__":
    unittest.main()
