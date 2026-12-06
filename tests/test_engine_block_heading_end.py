"""Test that only a markdown heading ends a finding block.

A markdown heading opens with one to six "#" characters and a space. A line
that starts with "#" in another form, such as an issue reference, a C
include, or a shebang, stays inside the finding block. The fields after it
still count for the block.
"""

import importlib.util
import unittest
from pathlib import Path

VALIDATOR_PATH = Path(__file__).resolve().parent.parent / "engine" / "check_review_response.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("check_review_response", VALIDATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = _load_validator()

HASH_LINES = (
    "#123 tracks the same defect.",
    "#include <stdio.h>",
    "#!/usr/bin/env bash",
    "#pragma once",
)

HEADINGS = ("# Notes", "## Notes", "###### Notes", "#")


def _report(middle: str) -> list[str]:
    """Return one finding block with the given line between What and the other fields."""
    return [
        "[LOW] app.py:3 - Short title",
        "  What: one sentence.",
        middle,
        "  Why it matters: an attacker reads every invoice.",
        "  Fix: add the tenant filter.",
    ]


class BlockHeadingEndTest(unittest.TestCase):
    """A markdown heading ends a block. Another line that starts with "#" does not."""

    def test_hash_line_stays_in_block(self):
        for line in HASH_LINES:
            with self.subTest(line=line):
                self.assertEqual(validator.block_field_problems(_report(line), None), [])

    def test_markdown_heading_ends_block(self):
        for line in HEADINGS:
            with self.subTest(line=line):
                self.assertEqual(
                    validator.block_field_problems(_report(line), None),
                    ["report line 1 lacks Why it matters:, Fix:"],
                )


if __name__ == "__main__":
    unittest.main()
