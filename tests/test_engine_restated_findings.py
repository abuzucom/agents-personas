"""Test the restated finding rule. One defect never appears under two titles.

remove_repeated_findings drops an exact copy of a block. A looping model can
also print one defect again under a new title with the same What, Why it
matters, and Fix. The validator fails such a reply in every mode, so the
retry asks the model to report the defect once.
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
FIRST_HEADER = "[HIGH] parser.py:4 - The parser drops the empty part"
SECOND_HEADER = "[HIGH] parser.py:4 - The split loses an empty list entry"


def _block(header: str, fields: tuple[str, ...] = FIELDS) -> str:
    return "\n".join([header, *fields])


def _response(blocks: list[str], mode: str = "PR") -> str:
    """Return a NEEDS-HUMAN reply that holds blocks and one VERDICT_JSON finding per block."""
    findings = [{"severity": "HIGH", "file": "parser.py", "line": 4 + index} for index in range(len(blocks))]
    payload = {"mode": mode, "verdict": "NEEDS-HUMAN", "findings": findings}
    report = "\n\n".join(blocks)
    return "\n".join([report, "", "VERDICT: NEEDS-HUMAN - findings", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _line_number(reply: str, text: str) -> int:
    return reply.split("\n").index(text) + 1


class RestatedFindingTest(unittest.TestCase):
    """A block that repeats the fields of an earlier block under another title fails the reply."""

    def test_new_title_same_fields_rejected(self):
        for mode in ("PR", "File", "Piece"):
            with self.subTest(mode=mode):
                reply = _response([_block(FIRST_HEADER), _block(SECOND_HEADER)], mode)
                lines = reply.split("\n")
                self.assertEqual(
                    validator.restated_block_lines(lines, SEVERITY_RULES), [_line_number(reply, SECOND_HEADER)]
                )
                with self.assertRaisesRegex(validator.ResponseError, "repeats the What, Why it matters, and Fix"):
                    validator.validate_response(reply, mode, SEVERITY_RULES)

    def test_case_and_spacing_variants_rejected(self):
        variant = (
            "    What: The parser  drops the EMPTY part.",
            "    Why it matters: a list with an empty part runs as two commands.",
            "    - Fix: Reject the empty part.",
        )
        reply = _response([_block(FIRST_HEADER), _block(SECOND_HEADER, variant)])
        self.assertEqual(
            validator.restated_block_lines(reply.split("\n"), SEVERITY_RULES), [_line_number(reply, SECOND_HEADER)]
        )

    def test_different_field_accepted(self):
        other = (*FIELDS[:2], "  Fix: reject the empty part in the export path too.")
        reply = _response([_block(FIRST_HEADER), _block(SECOND_HEADER, other)])
        self.assertEqual(validator.restated_block_lines(reply.split("\n"), SEVERITY_RULES), [])
        self.assertEqual(validator.validate_response(reply, "PR", SEVERITY_RULES)[0], "NEEDS-HUMAN")

    def test_block_missing_field_skipped(self):
        partial = FIELDS[:2]
        reply = _response([_block(FIRST_HEADER, partial), _block(SECOND_HEADER, partial)])
        self.assertEqual(validator.restated_block_lines(reply.split("\n"), SEVERITY_RULES), [])
        with self.assertRaisesRegex(validator.ResponseError, "lack required fields"):
            validator.validate_response(reply, "PR", SEVERITY_RULES)

    def test_exact_copy_removed_not_restated(self):
        reply = _response([_block(FIRST_HEADER), _block(FIRST_HEADER)])
        cleaned = validator.remove_repeated_findings(reply, SEVERITY_RULES)
        self.assertEqual(cleaned.count(FIRST_HEADER), 1)
        self.assertEqual(validator.restated_block_lines(cleaned.split("\n"), SEVERITY_RULES), [])

    def test_third_copy_names_each_line(self):
        third = "[HIGH] parser.py:4 - The list keeps no empty entry"
        reply = _response([_block(FIRST_HEADER), _block(SECOND_HEADER), _block(third)])
        self.assertEqual(
            validator.restated_block_lines(reply.split("\n"), SEVERITY_RULES),
            [_line_number(reply, SECOND_HEADER), _line_number(reply, third)],
        )


if __name__ == "__main__":
    unittest.main()
