"""Test that a reply the retry cannot repair still ends in a verdict.

A finding block with a Fix line that asks for no change, or an impact line
that calls its finding no defect, is a note. The first such reply gets the
retry. When the retry still holds note blocks, the engine drops each block
and its VERDICT_JSON entry and validates the rest. Any other reply that
stays invalid after the retry records NEEDS-HUMAN with no finding.
"""

import json
import unittest

from tests import test_engine_run_review as fixture

run_review = fixture.run_review
validator = run_review.check_review_response
REAL = (
    "[MEDIUM] app.py:1 - The value stays unused\n"
    "  What: the value is assigned and stays unused.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value or read it in the check.\n"
    "  Class: M14"
)
NOTE = (
    "[LOW] app.py:1 - Value name\n"
    "  What: The value has a short name.\n"
    "  Why it matters: The name is clear from context.\n"
    "  Fix: None required.\n"
    "  Class: M11"
)
SELF_DISMISSED = (
    "[LOW] app.py:1 - Value name\n"
    "  What: The value has a short name.\n"
    "  Why it matters: This is not a defect.\n"
    "  Fix: Rename the value.\n"
    "  Class: M11"
)
REAL_ENTRY = {"severity": "MEDIUM", "file": "app.py", "line": 1, "class": "M14"}
NOTE_ENTRY = {"severity": "LOW", "file": "app.py", "line": 1, "class": "M11"}
OTHER_LINE_ENTRY = {"severity": "LOW", "file": "app.py", "line": 7, "class": "M11"}
TRAILING_TEXT = "Out of scope: the release notes."


def _reply(blocks: list[str], findings: list[dict], verdict: str = "APPROVE") -> str:
    report = "\n\n".join(["Mode: PR\nScope: one file.", *blocks])
    payload = json.dumps({"mode": "PR", "verdict": verdict, "findings": findings})
    return f"{report}\n\nVERDICT: {verdict} - findings\nVERDICT_JSON: {payload}\n"


class RunFixture(unittest.TestCase):
    """The scripted adapter and repository of the run_review tests."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def stored(self) -> dict:
        return json.loads((self.out / "result.json").read_text(encoding="utf-8"))


class NoteBlockSalvageTest(RunFixture):
    """A retry that still holds note blocks loses them and keeps its verdict."""

    def test_note_reply_retries_first(self):
        self.script(_reply([REAL, NOTE], [REAL_ENTRY, NOTE_ENTRY]), _reply([REAL], [REAL_ENTRY]))
        result = run_review.run_mode(self.options())
        self.assertEqual(len(self.prompts()), 2)
        self.assertEqual((result["verdict"], result["findings"], result["notes"]), ("APPROVE", [REAL_ENTRY], []))

    def test_note_block_dropped_after_retry(self):
        noted = _reply([REAL, NOTE], [REAL_ENTRY, NOTE_ENTRY])
        self.script(noted, noted)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("APPROVE", [REAL_ENTRY]))
        self.assertEqual(result["reports"], [_reply([REAL], [REAL_ENTRY])])
        self.assertEqual(result["notes"], [run_review.NOTE_RESULT_NOTE.format(count=1)])

    def test_only_note_blocks_approve(self):
        noted = _reply([NOTE], [NOTE_ENTRY])
        self.script(noted, noted)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"], result["reasons"]), ("APPROVE", [], []))

    def test_self_dismissed_block_dropped(self):
        noted = _reply([REAL, SELF_DISMISSED], [REAL_ENTRY, NOTE_ENTRY])
        self.script(noted, noted)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("APPROVE", [REAL_ENTRY]))

    def test_unmatched_note_entry_needs_human(self):
        # The entry cites another line, so no removal can pair it with the note block.
        noted = _reply([NOTE], [OTHER_LINE_ENTRY])
        self.script(noted, noted)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))


class InvalidReplyFallbackTest(RunFixture):
    """A reply that stays invalid after the retry records NEEDS-HUMAN."""

    def test_invalid_replies_need_human(self):
        self.script("no verdict", "still no verdict")
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))
        self.assertEqual(self.stored()["verdict"], "NEEDS-HUMAN")

    def test_reason_holds_no_model_text(self):
        self.script("no verdict", "still no verdict")
        result = run_review.run_mode(self.options())
        self.assertEqual(result["reasons"], [run_review.INVALID_REPLY_REASON])

    def test_report_holds_rejected_reply(self):
        self.script("no verdict", "still no verdict")
        run_review.run_mode(self.options())
        report = self.stored()["chunk_results"][0]["report"]
        self.assertIn("Rejection reason: no VERDICT line at column zero", report)
        self.assertIn("still no verdict", report)


class NoteRemovalTest(unittest.TestCase):
    """remove_note_findings_counted drops note blocks and nothing else."""

    def test_removal_counts_blocks_and_entries(self):
        removal = validator.remove_note_findings_counted(_reply([REAL, NOTE], [REAL_ENTRY, NOTE_ENTRY]))
        self.assertEqual((removal.blocks_removed, removal.entries_removed), (1, 1))
        self.assertEqual(removal.response, _reply([REAL], [REAL_ENTRY]))

    def test_removal_keeps_trailing_text(self):
        removal = validator.remove_note_findings_counted(_reply([NOTE, TRAILING_TEXT], [NOTE_ENTRY]))
        self.assertEqual(removal.response, _reply([TRAILING_TEXT], []))

    def test_real_blocks_stay(self):
        reply = _reply([REAL], [REAL_ENTRY])
        self.assertEqual(validator.remove_note_findings_counted(reply), (reply, 0, 0))


if __name__ == "__main__":
    unittest.main()
