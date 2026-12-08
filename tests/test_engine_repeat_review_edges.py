"""Test repeat removal and the distinct findings rules on edge shapes from the persona reviews.

An oversized reply keeps its size for the limit check. Entries that differ
only in key order count as one. Blocks with equal fields under different
titles survive removal and fail the restatement rule. A block of a severity
the persona does not list is no finding block. A field label that appears
twice joins its texts for the restatement key.
"""

import json
import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    validator = engine_loader.load_module(
        "check_review_response", engine_loader.REPO_ROOT / "engine" / "check_review_response.py"
    )

SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
FIELDS = (
    "  What: the parser drops the empty part.",
    "  Why it matters: a list with an empty part runs as two commands.",
    "  Fix: reject the empty part.",
)
FIRST = "\n".join(["[HIGH] parser.py:4 - The parser drops the empty part", *FIELDS])
RETITLED = "\n".join(["[HIGH] parser.py:4 - The split loses an empty entry", *FIELDS])


def _reply(blocks: list[str], findings_json: str) -> str:
    report = "\n\n".join(blocks)
    return f"{report}\n\nVERDICT: NEEDS-HUMAN - findings\nVERDICT_JSON: {findings_json}\n"


class RepeatReviewEdgeTest(unittest.TestCase):
    """Each edge shape keeps the outcome the rules state."""

    def test_oversized_reply_unchanged(self):
        padding = "x" * validator.RESPONSE_LIMIT
        reply = _reply([FIRST, FIRST, padding], '{"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": []}')
        self.assertEqual(validator.remove_repeated_findings_counted(reply, SEVERITY_RULES), (reply, 0, 0))
        with self.assertRaisesRegex(validator.ResponseError, "response exceeds the configured limit"):
            validator.validate_response(reply, "PR", SEVERITY_RULES)

    def test_reordered_entry_keys_dropped(self):
        first = '{"severity": "HIGH", "file": "parser.py", "line": 4}'
        reordered = '{"line": 4, "file": "parser.py", "severity": "HIGH"}'
        line = '{"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [' + first + ", " + reordered + "]}"
        cleaned = validator.remove_repeated_findings_counted(_reply([FIRST, FIRST], line), SEVERITY_RULES)
        self.assertEqual((cleaned.blocks_removed, cleaned.entries_removed), (1, 1))
        self.assertEqual(
            validator.verdict_json_findings(cleaned.response.split("\n")),
            [{"severity": "HIGH", "file": "parser.py", "line": 4}],
        )

    def test_retitled_copy_survives_then_fails(self):
        finding = {"severity": "HIGH", "file": "parser.py", "line": 4}
        entries = json.dumps({"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [finding, finding]})
        reply = _reply([FIRST, RETITLED], entries)
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned, (reply, 0, 0))
        self.assertEqual(cleaned.response.count("[HIGH] parser.py:4"), 2)
        self.assertEqual(validator.finding_block_count(cleaned.response.split("\n"), SEVERITY_RULES), 2)
        with self.assertRaisesRegex(validator.ResponseError, "repeats the What, Why it matters, and Fix"):
            validator.validate_response(cleaned.response, "PR", SEVERITY_RULES)

    def test_unlisted_severity_field_unread(self):
        # A line under an unlisted severity that follows a block stays inside that block, so the note opens the reply.
        block = "\n".join(["[NOTE] parser.py:4 - Note", "  What: Same as above.", *FIELDS[1:]])
        lines = _reply([block, FIRST], "{}").split("\n")
        self.assertEqual(validator.back_reference_lines(lines, SEVERITY_RULES), [])
        self.assertEqual(validator.finding_block_count(lines, SEVERITY_RULES), 1)

    def test_repeated_label_joins_text(self):
        split = "\n".join([
            "[HIGH] parser.py:9 - The split drops a part",
            "  What: the parser drops",
            "  What: the empty part.",
            *FIELDS[1:],
        ])
        joined = "\n".join([
            "[HIGH] parser.py:9 - The split drops a part",
            "  What: the parser drops the empty part.",
            *FIELDS[1:],
        ])
        lines = _reply([joined, split], "{}").split("\n")
        second_header = [index for index, line in enumerate(lines, 1) if line.startswith("[HIGH] parser.py:9")][1]
        self.assertEqual(validator.restated_block_lines(lines, SEVERITY_RULES), [second_header])
        other = split.replace("  What: the empty part.", "  What: the last part.")
        self.assertEqual(validator.restated_block_lines(_reply([joined, other], "{}").split("\n"), SEVERITY_RULES), [])


if __name__ == "__main__":
    unittest.main()
