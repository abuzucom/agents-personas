"""Test that a removed repeat stays visible in the prompt, the result, and the failure record.

engine/run_review.py drops repeated finding blocks before validation. The
retry note tells the model that it looped. result.json gains a note that
counts the removed blocks, on the plain path, the narration fallback, and the
BLOCK confirmation. failure.json and its pull request comment count them per
rejected reply. A reply whose VERDICT_JSON entries differ from its blocks in
number fails validation.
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
OTHER_BLOCK = (
    "[HIGH] app.py:2 - The guard skips the empty value\n"
    "  What: the guard returns early on an empty value.\n"
    "  Why it matters: an empty value bypasses the check.\n"
    "  Fix: check the empty value before the return."
)
REFERRING_BLOCK = (
    "[HIGH] app.py:1 - The value repeats the defect\n"
    "  What: Same as above.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value."
)
FINDING = {"severity": "HIGH", "file": "app.py", "line": 1}
OTHER_FINDING = {"severity": "HIGH", "file": "app.py", "line": 2}
REPEAT_NOTE_ONE = (
    "Engine note: the previous response printed 1 finding block(s) more than once. "
    "The engine removed each copy. Report each defect once, in one block."
)
REPEAT_NOTE_TWO = REPEAT_NOTE_ONE.replace("printed 1", "printed 2")


def _blocks_reply(blocks: list[str], findings: list[dict], verdict: str = "NEEDS-HUMAN", opening: str = "") -> str:
    """Return a reply with the coverage lines, an optional opening line, blocks, and findings."""
    payload = {"mode": "PR", "verdict": verdict, "findings": findings}
    report = "\n\n".join(["Mode: PR\nScope: one file.", *([opening] if opening else []), *blocks])
    suffix = " - findings" if verdict != "APPROVE" else ""
    return f"{report}\n\nVERDICT: {verdict}{suffix}\nVERDICT_JSON: {json.dumps(payload)}\n"


class RepeatVisibilityTest(unittest.TestCase):
    """A removed repeat reaches the model, the result, and the failure record."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def failed_attempts(self, *replies: str) -> list[dict]:
        """Script replies that all fail and return the attempts of the NEEDS-HUMAN chunk."""
        self.script(*replies)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))
        return result["chunk_results"][0]["attempts"]

    def test_adapter_prompt_equals_review_rules(self):
        self.script(fixture._reply("APPROVE"))
        run_review.run_mode(self.options())
        self.assertEqual(self.prompts(), [envelope.with_review_rules(PERSONA_POLICY)])

    def test_retry_note_counts_one_repeat(self):
        looping = _blocks_reply([OWN_BLOCK, OWN_BLOCK, REFERRING_BLOCK], [FINDING, FINDING])
        self.script(looping, fixture._reply("APPROVE"))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "APPROVE")
        prompts = self.prompts()
        self.assertEqual(len(prompts), 2)
        self.assertTrue(prompts[1].endswith(f"{REPEAT_NOTE_ONE}\n"))
        self.assertIn("refers to another finding", prompts[1])
        cleaned = run_review.check_review_response.remove_repeated_findings(looping)
        referring_line = cleaned.split("\n").index("  What: Same as above.") + 1
        self.assertIn(f"a finding block on report line(s) {referring_line} refers to another finding", prompts[1])
        self.assertNotIn("more than once", prompts[0])
        note = "The engine removed 1 repeated finding block(s) from the model replies before validation."
        self.assertEqual(result["notes"], [note])

    def test_retry_note_counts_two_repeats(self):
        looping = _blocks_reply([OWN_BLOCK, OWN_BLOCK, OWN_BLOCK, REFERRING_BLOCK], [FINDING, FINDING])
        self.script(looping, fixture._reply("APPROVE"))
        run_review.run_mode(self.options())
        self.assertTrue(self.prompts()[1].endswith(f"{REPEAT_NOTE_TWO}\n"))
        self.assertIn("printed 2 finding block(s) more than once", self.prompts()[1])
        self.assertNotIn("printed 1 finding block(s)", self.prompts()[1])

    def test_result_note_counts_removed_repeats(self):
        self.script(_blocks_reply([OWN_BLOCK, OWN_BLOCK, OWN_BLOCK], [FINDING]))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["findings"], [FINDING])
        note = "The engine removed 2 repeated finding block(s) from the model replies before validation."
        self.assertEqual(result["notes"], [note])
        self.assertEqual(result["reports"][0].count("[HIGH] app.py:1 - The value is never read"), 1)
        stored = json.loads((self.out / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["notes"], [note])
        self.assertIn(f"Note: {note}", review_output.summary(stored))

    def test_failure_record_counts_repeats(self):
        looping = _blocks_reply([OWN_BLOCK, OWN_BLOCK, REFERRING_BLOCK], [FINDING, FINDING])
        attempts = self.failed_attempts(looping, looping)
        self.assertEqual([item["repeats_removed"] for item in attempts], [1, 1])
        self.assertTrue(all("refers to another finding" in item["problem"] for item in attempts))
        self.assertTrue(all(item["reply"].count("[HIGH] app.py:1 - The value is never read") == 1 for item in attempts))
        self.assertTrue(all(item["reply"].count(REFERRING_BLOCK) == 1 for item in attempts))
        error = run_review.ReviewError("invalid response after one retry", attempts)
        run_review.write_failure_record(self.options(), error)
        record = json.loads((self.out / "failure.json").read_text(encoding="utf-8"))
        self.assertEqual([item["repeats_removed"] for item in record["attempts"]], [1, 1])
        comment = review_output.failure_comment_body(record)
        removal_line = "The engine removed 1 repeated finding block(s) from this reply before validation."
        self.assertEqual(comment.count(removal_line), 2)

    def test_extra_entries_after_removal_rejected(self):
        reply = _blocks_reply([OWN_BLOCK, OWN_BLOCK], [FINDING, OTHER_FINDING])
        attempts = self.failed_attempts(reply, reply)
        problem = "VERDICT_JSON holds 2 entries for 1 finding block(s). Keep one VERDICT_JSON entry per block"
        self.assertEqual([item["problem"] for item in attempts], [problem, problem])
        self.assertEqual([item["repeats_removed"] for item in attempts], [1, 1])
        for item in attempts:
            lines = item["reply"].split("\n")
            self.assertEqual(run_review.check_review_response.finding_block_count(lines, None), 1)
            self.assertEqual(len(run_review.check_review_response.verdict_json_findings(lines)), 2)

    def test_extra_entry_without_repeat_rejected(self):
        reply = _blocks_reply([OWN_BLOCK], [FINDING, OTHER_FINDING])
        attempts = self.failed_attempts(reply, reply)
        problem = "VERDICT_JSON holds 2 entries for 1 finding block(s). Keep one VERDICT_JSON entry per block"
        self.assertEqual([item["problem"] for item in attempts], [problem, problem])
        self.assertEqual([item["repeats_removed"] for item in attempts], [0, 0])

    def test_missing_entry_rejected(self):
        reply = _blocks_reply([OWN_BLOCK, OTHER_BLOCK], [FINDING])
        attempts = self.failed_attempts(reply, reply)
        problem = "VERDICT_JSON holds 1 entries for 2 finding block(s). Keep one VERDICT_JSON entry per block"
        self.assertEqual([item["problem"] for item in attempts], [problem, problem])
        self.assertEqual([item["repeats_removed"] for item in attempts], [0, 0])
        for item in attempts:
            lines = item["reply"].split("\n")
            self.assertEqual(run_review.check_review_response.finding_block_count(lines, None), 2)
            self.assertEqual(len(run_review.check_review_response.verdict_json_findings(lines)), 1)

    def test_equal_entries_after_removal_accepted(self):
        self.script(_blocks_reply([OWN_BLOCK, OWN_BLOCK], [FINDING]))
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", [FINDING]))
        self.assertEqual(len(self.prompts()), 1)

    def test_narration_fallback_keeps_count(self):
        narrating = _blocks_reply([OWN_BLOCK, OWN_BLOCK], [FINDING], opening="I traced the value through the module.")
        self.script(narrating, narrating)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", [FINDING]))
        self.assertTrue(result["chunk_results"][0]["reason"].startswith("process narration after one retry"))
        # Each of the two narrating replies repeats one block. The chunk counts both attempts.
        note = "The engine removed 2 repeated finding block(s) from the model replies before validation."
        self.assertEqual(result["notes"], [note])

    def test_confirmation_sums_counts(self):
        blocking = _blocks_reply([OWN_BLOCK, OWN_BLOCK], [FINDING], verdict="BLOCK")
        self.script(blocking, blocking)
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "BLOCK")
        self.assertEqual(len(self.prompts()), 2)
        note = "The engine removed 2 repeated finding block(s) from the model replies before validation."
        self.assertEqual(result["notes"], [note])


class RemovalLineTest(unittest.TestCase):
    """The failure comment states a positive integer count only."""

    def test_removal_line_values(self):
        for value in (0, -1, True, "3", None):
            with self.subTest(value=value):
                self.assertEqual(review_output.repeat_removal_lines(value), [])
        self.assertEqual(
            review_output.repeat_removal_lines(3),
            ["", "The engine removed 3 repeated finding block(s) from this reply before validation."],
        )

    def test_retry_note_without_repeats(self):
        self.assertNotIn("more than once", run_review.retry_note("no VERDICT line", 0))
        self.assertTrue(run_review.retry_note("no VERDICT line", 2).endswith(f"{REPEAT_NOTE_TWO}\n"))


if __name__ == "__main__":
    unittest.main()
