"""Test that a removed repeat stays visible in the prompt, the result, and the failure record.

engine/run_review.py drops repeated finding blocks before validation. The
retry note tells the model that it looped. result.json gains a note that
counts the removed blocks. failure.json and its pull request comment count
them per rejected reply. A reply that keeps extra VERDICT_JSON entries after
the removal fails validation.
"""

import json
import unittest

from tests import test_engine_run_review as fixture

run_review = fixture.run_review
envelope = run_review.envelope
review_output = run_review.review_output
PERSONA_POLICY = "Review code quality.\n"
OWN_BLOCK = (
    "[HIGH] app.py:1 - The value is never read\n"
    "  What: the value is assigned and never read.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value or read it in the check."
)
REFERRING_BLOCK = (
    "[HIGH] app.py:1 - The value repeats the defect\n"
    "  What: Same as above.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value."
)
FINDING = {"severity": "HIGH", "file": "app.py", "line": 1}


def _blocks_reply(blocks: list[str], findings: list[dict]) -> str:
    """Return a NEEDS-HUMAN reply with the coverage lines, blocks, and findings."""
    payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": findings}
    report = "\n\n".join(["Mode: PR\nScope: one file.", *blocks])
    return f"{report}\n\nVERDICT: NEEDS-HUMAN - findings\nVERDICT_JSON: {json.dumps(payload)}\n"


class RepeatVisibilityTest(unittest.TestCase):
    """A removed repeat reaches the model, the result, and the failure record."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def test_adapter_prompt_equals_review_rules(self):
        self.script(fixture._reply("APPROVE"))
        run_review.run_mode(self.options())
        self.assertEqual(self.prompts(), [envelope.with_review_rules(PERSONA_POLICY)])

    def test_retry_note_counts_removed_repeats(self):
        looping = _blocks_reply([OWN_BLOCK, OWN_BLOCK, REFERRING_BLOCK], [FINDING, FINDING])
        self.script(looping, fixture._reply("APPROVE"))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "APPROVE")
        prompts = self.prompts()
        self.assertEqual(len(prompts), 2)
        self.assertIn("refers to another finding", prompts[1])
        self.assertIn(run_review.REPEAT_NOTE.format(count=1), prompts[1])
        self.assertNotIn(run_review.REPEAT_NOTE.format(count=1), prompts[0])
        self.assertEqual(result["notes"], [])

    def test_result_note_counts_removed_repeats(self):
        self.script(_blocks_reply([OWN_BLOCK, OWN_BLOCK, OWN_BLOCK], [FINDING]))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["findings"], [FINDING])
        self.assertEqual(result["notes"], [run_review.REPEAT_RESULT_NOTE.format(count=2)])
        self.assertEqual(result["reports"][0].count(OWN_BLOCK), 1)
        stored = json.loads((self.out / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["notes"], result["notes"])
        summary = review_output.summary(stored)
        self.assertIn(f"Note: {run_review.REPEAT_RESULT_NOTE.format(count=2)}", summary)

    def test_failure_record_counts_repeats(self):
        looping = _blocks_reply([OWN_BLOCK, OWN_BLOCK, REFERRING_BLOCK], [FINDING, FINDING])
        self.script(looping, looping)
        with self.assertRaises(run_review.ReviewError) as raised:
            run_review.run_mode(self.options())
        attempts = raised.exception.attempts
        self.assertEqual([item["repeats_removed"] for item in attempts], [1, 1])
        self.assertTrue(all(item["reply"].count(OWN_BLOCK) == 1 for item in attempts))
        run_review.write_failure_record(self.options(), raised.exception)
        record = json.loads((self.out / "failure.json").read_text(encoding="utf-8"))
        self.assertEqual([item["repeats_removed"] for item in record["attempts"]], [1, 1])
        comment = review_output.failure_comment_body(record)
        removal_line = "The engine removed 1 repeated finding block(s) from this reply before validation."
        self.assertEqual(comment.count(removal_line), 2)

    def test_extra_entries_after_removal_rejected(self):
        second = {**FINDING, "line": 2}
        self.script(_blocks_reply([OWN_BLOCK, OWN_BLOCK], [FINDING, second]), fixture._reply("APPROVE"))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "APPROVE")
        self.assertIn("VERDICT_JSON holds 2 entries for 1 block(s)", self.prompts()[1])

    def test_equal_entries_after_removal_accepted(self):
        self.script(_blocks_reply([OWN_BLOCK, OWN_BLOCK], [FINDING]))
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", [FINDING]))
        self.assertEqual(len(self.prompts()), 1)


class RemovalLineTest(unittest.TestCase):
    """The failure comment states a positive integer count only."""

    def test_removal_line_values(self):
        self.assertEqual(review_output.repeat_removal_lines(0), [])
        self.assertEqual(review_output.repeat_removal_lines(True), [])
        self.assertEqual(review_output.repeat_removal_lines("3"), [])
        self.assertEqual(review_output.repeat_removal_lines(None), [])
        self.assertEqual(
            review_output.repeat_removal_lines(3),
            ["", "The engine removed 3 repeated finding block(s) from this reply before validation."],
        )

    def test_retry_note_without_repeats(self):
        self.assertNotIn("more than once", run_review.retry_note("no VERDICT line", 0))
        self.assertIn(run_review.REPEAT_NOTE.format(count=2), run_review.retry_note("no VERDICT line", 2))


if __name__ == "__main__":
    unittest.main()
