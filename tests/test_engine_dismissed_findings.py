"""Test that the engine drops a finding block that its own Class line marks dismissed.

A persona with tiers writes "Class: M11 (Advisory, dismissed)" under a
candidate it checked and cleared. Such a block states no finding. The
engine removes the block and its VERDICT_JSON entry before validation, so
no comment, annotation, or verdict rule reads it.
"""

import json
import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    validator = engine_loader.load_module(
        "check_review_response", engine_loader.REPO_ROOT / "engine" / "check_review_response.py"
    )

SEVERITY_RULES = {"severities": ["HIGH", "MEDIUM", "LOW"]}
REAL = "\n".join([
    "[HIGH] parser.py:4 - The parser drops the empty part",
    "  What: the parser drops the empty part.",
    "  Why it matters: a list with an empty part runs as two commands.",
    "  Fix: reject the empty part.",
    "  Class: Q1 (Blocking)",
])
REAL_ENTRY = {"severity": "HIGH", "class": "Q1", "file": "parser.py", "line": 4, "title": "Empty part"}


def _dismissed(location: str = "tests/test_sort.py:43", class_line: str = "Class: M11 (Advisory, dismissed)") -> str:
    """Return one block in the shape a persona prints for a cleared candidate."""
    return "\n".join([
        f"[LOW] {location} - `2` track id literal",
        "  What: The test calls the row builder with a bare integer.",
        "  Why it matters: The value is clear from context.",
        "  Fix: None required.",
        f"  {class_line}",
    ])


def _entry(file: str = "tests/test_sort.py", line: int = 43, class_id: str = "M11") -> dict:
    return {"severity": "LOW", "class": class_id, "file": file, "line": line, "title": "Literal"}


def _reply(blocks: list[str], findings: list[dict], verdict: str = "BLOCK") -> str:
    payload = {"schema_version": "1", "mode": "PR", "verdict": verdict, "findings": findings, "prescan": []}
    report = "\n\n".join(blocks)
    return f"{report}\n\nVERDICT: {verdict} - summary\nVERDICT_JSON: {json.dumps(payload)}\n"


def _findings(response: str) -> list:
    return validator.verdict_json_findings(response.split("\n"))


class DismissedFindingRemovalTest(unittest.TestCase):
    """A block with a dismissed Class line leaves the reply with its entry."""

    def test_dismissed_block_dropped(self):
        cleaned = validator.remove_dismissed_findings_counted(
            _reply([REAL, _dismissed()], [REAL_ENTRY, _entry()]), SEVERITY_RULES
        )
        self.assertEqual((cleaned.blocks_removed, cleaned.entries_removed), (1, 1))
        self.assertNotIn("tests/test_sort.py", cleaned.response)
        self.assertIn(REAL, cleaned.response)
        self.assertEqual(_findings(cleaned.response), [REAL_ENTRY])

    def test_cleaned_reply_validates(self):
        reply = _reply(
            [_dismissed(), REAL, _dismissed("pyproject.toml:1", "Class: D5 (Graded, dismissed)")], [REAL_ENTRY]
        )
        with self.assertRaises(validator.ResponseError):
            validator.validate_response(reply, "PR", SEVERITY_RULES)
        cleaned = validator.remove_dismissed_findings(reply, SEVERITY_RULES)
        verdict, payload = validator.validate_response(cleaned, "PR", SEVERITY_RULES)
        self.assertEqual((verdict, payload["findings"]), ("BLOCK", [REAL_ENTRY]))

    def test_every_tier_dropped(self):
        for class_line in (
            "Class: M11 (Advisory, dismissed)",
            "Class: D2 (Escalate, dismissed)",
            "Class: D5 (Graded, dismissed)",
            "Class: Q1 (Blocking, DISMISSED)",
            "- Class: M11 - dismissed",
        ):
            with self.subTest(class_line=class_line):
                cleaned = validator.remove_dismissed_findings_counted(
                    _reply([_dismissed(class_line=class_line)], [], "APPROVE"), SEVERITY_RULES
                )
                self.assertEqual(cleaned.blocks_removed, 1)
                self.assertEqual(validator.finding_block_count(cleaned.response.split("\n"), SEVERITY_RULES), 0)

    def test_confirmed_block_kept(self):
        dismissal_named = REAL.replace("the parser drops the empty part.", "the dismissed flag skips the parser.")
        for block in (REAL, dismissal_named, REAL.replace("Class: Q1 (Blocking)", "Class: Q1 (undismissed)")):
            with self.subTest(block=block):
                reply = _reply([block], [REAL_ENTRY])
                self.assertEqual(validator.remove_dismissed_findings_counted(reply, SEVERITY_RULES), (reply, 0, 0))
                self.assertEqual(validator.finding_block_count(reply.split("\n"), SEVERITY_RULES), 1)
                verdict, payload = validator.validate_response(reply, "PR", SEVERITY_RULES)
                self.assertEqual((verdict, payload["findings"]), ("BLOCK", [REAL_ENTRY]))

    def test_text_after_block_kept(self):
        note = "Out of scope: the token check belongs to another reviewer."
        cleaned = validator.remove_dismissed_findings(_reply([REAL, _dismissed(), note], [REAL_ENTRY]), SEVERITY_RULES)
        self.assertEqual(cleaned, _reply([REAL, note], [REAL_ENTRY]))

    def test_entry_matched_by_class(self):
        # Two blocks cite one location. Only the entry of the dismissed class leaves.
        real = REAL.replace("parser.py:4", "tests/test_sort.py:43")
        real_entry = {**REAL_ENTRY, "file": "tests/test_sort.py", "line": 43}
        cleaned = validator.remove_dismissed_findings(
            _reply([real, _dismissed()], [real_entry, _entry()]), SEVERITY_RULES
        )
        self.assertEqual(_findings(cleaned), [real_entry])

    def test_unlisted_entry_keeps_others(self):
        # The model recorded the dismissal in prescan only, so every entry belongs to a kept block.
        real = REAL.replace("parser.py:4", "tests/test_sort.py:43")
        real_entry = {**REAL_ENTRY, "file": "tests/test_sort.py", "line": 43}
        cleaned = validator.remove_dismissed_findings_counted(
            _reply([real, _dismissed()], [real_entry]), SEVERITY_RULES
        )
        self.assertEqual((cleaned.blocks_removed, cleaned.entries_removed), (1, 0))
        self.assertEqual(_findings(cleaned.response), [real_entry])

    def test_entry_matched_by_severity(self):
        # Neither entry names a class. The entry with the severity of the kept block stays.
        real = REAL.replace("parser.py:4", "tests/test_sort.py:43")
        kept_entry = {"severity": "HIGH", "file": "tests/test_sort.py", "line": 43}
        dismissed_entry = {"severity": "LOW", "file": "tests/test_sort.py", "line": 43}
        for entries in ([kept_entry, dismissed_entry], [dismissed_entry, kept_entry]):
            with self.subTest(entries=entries):
                cleaned = validator.remove_dismissed_findings(_reply([real, _dismissed()], entries), SEVERITY_RULES)
                self.assertEqual(_findings(cleaned), [kept_entry])

    def test_other_class_entry_kept(self):
        # Three entries for one kept block leave room in the budget. No entry names the dismissed class.
        entries = [REAL_ENTRY, _entry(class_id="Q4"), _entry(line=44)]
        cleaned = validator.remove_dismissed_findings_counted(_reply([REAL, _dismissed()], entries), SEVERITY_RULES)
        self.assertEqual((cleaned.blocks_removed, cleaned.entries_removed), (1, 0))
        self.assertEqual(_findings(cleaned.response), entries)

    def test_fewer_entries_all_kept(self):
        other = REAL.replace("parser.py:4", "parser.py:9")
        cleaned = validator.remove_dismissed_findings_counted(
            _reply([REAL, other, _dismissed()], [_entry()]), SEVERITY_RULES
        )
        self.assertEqual((cleaned.blocks_removed, cleaned.entries_removed), (1, 0))
        self.assertEqual(_findings(cleaned.response), [_entry()])

    def test_note_between_blocks_kept(self):
        note = "Out of scope: the token check belongs to another reviewer."
        cleaned = validator.remove_dismissed_findings(_reply([_dismissed(), note, REAL], [REAL_ENTRY]), SEVERITY_RULES)
        self.assertEqual(cleaned, _reply([note, REAL], [REAL_ENTRY]))

    def test_oversized_reply_unchanged(self):
        reply = _reply([_dismissed(), "x" * validator.RESPONSE_LIMIT], [])
        self.assertEqual(validator.remove_dismissed_findings_counted(reply, SEVERITY_RULES), (reply, 0, 0))

    def test_malformed_json_line_unchanged(self):
        reply = _dismissed() + "\n\nVERDICT: APPROVE - clean\nVERDICT_JSON: {broken\n"
        cleaned = validator.remove_dismissed_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual((cleaned.blocks_removed, cleaned.entries_removed), (1, 0))
        self.assertEqual(cleaned.response, "VERDICT: APPROVE - clean\nVERDICT_JSON: {broken\n")


if __name__ == "__main__":
    unittest.main()
