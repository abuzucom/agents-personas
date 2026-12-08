"""Test how repeat removal counts and keeps blocks and VERDICT_JSON entries.

Two distinct findings on one file and line keep both equal entries. A copy
that differs only in spacing inside a line counts as a repeat. The chunk
result counts the repeats of every attempt and of the BLOCK confirmation, so
result.json shows each removed block.
"""

import json
import unittest
from pathlib import Path

from tests import test_engine_run_review as fixture

run_review = fixture.run_review
validator = run_review.check_review_response
SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
FIRST = (
    "[HIGH] app.py:1 - The value is never read\n"
    "  What: the value is assigned and never read.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value or read it in the check."
)
SAME_LINE = (
    "[HIGH] app.py:1 - The value name shadows a builtin\n"
    "  What: the name value shadows the builtin of the same name.\n"
    "  Why it matters: a later call reaches the wrong object.\n"
    "  Fix: rename the value."
)
SPACED_COPY = FIRST.replace("assigned and never", "assigned  and   never")
REFERRING = (
    "[HIGH] app.py:1 - The value repeats the defect\n"
    "  What: Same as above.\n"
    "  Why it matters: dead code hides the intended check.\n"
    "  Fix: remove the value."
)
ENTRY = {"severity": "HIGH", "file": "app.py", "line": 1}


def _reply(blocks: list[str], findings: list[dict], verdict: str = "NEEDS-HUMAN") -> str:
    payload = {"mode": "PR", "verdict": verdict, "findings": findings}
    report = "\n\n".join(["Mode: PR\nScope: one file.", *blocks])
    return f"{report}\n\nVERDICT: {verdict} - findings\nVERDICT_JSON: {json.dumps(payload)}\n"


def _note(count: int) -> str:
    return f"The engine removed {count} repeated finding block(s) from the model replies before validation."


class EntryBudgetTest(unittest.TestCase):
    """Entry removal stops once one entry per kept block remains."""

    def test_same_line_findings_keep_entries(self):
        reply = _reply([FIRST, SAME_LINE], [ENTRY, ENTRY])
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned, (reply, 0, 0))
        verdict, payload = validator.validate_response(cleaned.response, "PR", SEVERITY_RULES)
        self.assertEqual((verdict, payload["findings"]), ("NEEDS-HUMAN", [ENTRY, ENTRY]))

    def test_looping_entries_trimmed_to_blocks(self):
        reply = _reply([FIRST, SAME_LINE, FIRST], [ENTRY, ENTRY, ENTRY])
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned, (_reply([FIRST, SAME_LINE], [ENTRY, ENTRY]), 1, 1))
        lines = cleaned.response.split("\n")
        self.assertEqual(validator.finding_block_count(lines, SEVERITY_RULES), 2)
        self.assertEqual(len(validator.verdict_json_findings(lines)), 2)

    def test_blockless_reply_drops_every_copy(self):
        payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [ENTRY, ENTRY, ENTRY]}
        reply = f"Mode: PR\n\nVERDICT: NEEDS-HUMAN - findings\nVERDICT_JSON: {json.dumps(payload)}\n"
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned.entries_removed, 2)
        self.assertEqual(validator.verdict_json_findings(cleaned.response.split("\n")), [ENTRY])

    def test_inner_spacing_copy_removed(self):
        reply = _reply([FIRST, SPACED_COPY], [ENTRY, ENTRY])
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned, (_reply([FIRST], [ENTRY]), 1, 1))


class ChunkCountTest(unittest.TestCase):
    """The chunk result counts the repeats of every model reply behind it."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def test_retry_counts_both_attempts(self):
        looping = _reply([FIRST, FIRST, REFERRING], [ENTRY, ENTRY])
        second = _reply([FIRST, FIRST, FIRST], [ENTRY])
        self.script(looping, second)
        result = run_review.run_mode(self.options())
        self.assertEqual(len(self.prompts()), 2)
        self.assertEqual(result["notes"], [_note(3)])

    def test_confirmation_sums_distinct_counts(self):
        self.script(_reply([FIRST, FIRST], [ENTRY], "BLOCK"), _reply([FIRST, FIRST, FIRST], [ENTRY], "BLOCK"))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "BLOCK")
        self.assertEqual(result["notes"], [_note(3)])

    def test_narration_counts_both_attempts(self):
        narrating = _reply(["I traced the value through the module.", FIRST, FIRST], [ENTRY])
        self.script(narrating, _reply(["I traced the value again.", FIRST, FIRST, FIRST], [ENTRY]))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["chunk_results"][0]["reason"][:33], "process narration after one retry")
        self.assertEqual(result["notes"], [_note(3)])

    def test_fallback_accepts_legacy_tuple(self):
        reply = _reply([FIRST], [ENTRY])
        case_path = Path(self.temp.name) / "case.json"
        case_path.write_text("{}", encoding="utf-8")
        usage_path = Path(self.temp.name) / "usage.json"
        chunk = run_review.narration_fallback((reply, usage_path), case_path, "PR", None, None, "narration")
        self.assertEqual((chunk.verdict, chunk.findings, chunk.repeats_removed), ("NEEDS-HUMAN", [ENTRY], 0))


class HeaderTitleDigitTest(unittest.TestCase):
    """A title that opens with a digit keeps it."""

    def test_digit_title_kept(self):
        header = "[HIGH] gate.py:10 2FA tokens are not rotated"
        block = header + "\n  What: Same as above.\n  Why it matters: x.\n  Fix: y."
        reply = _reply([FIRST, block], [ENTRY, ENTRY])
        lines = reply.split("\n")
        self.assertEqual(
            validator.back_reference_lines(lines, SEVERITY_RULES), [lines.index("  What: Same as above.") + 1]
        )
        with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
            validator.validate_response(reply, "PR", SEVERITY_RULES)
        titled = _reply([FIRST, "[HIGH] gate.py:10 2 Same as above"], [ENTRY, ENTRY]).split("\n")
        self.assertEqual(validator.back_reference_lines(titled, SEVERITY_RULES), [])


if __name__ == "__main__":
    unittest.main()
