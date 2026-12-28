#!/usr/bin/env python3
"""Test that the commit field reader rejects malformed Git output."""
import unittest
from types import SimpleNamespace

from scripts._commit_trailers import read_commit_fields

FIRST = "a" * 40
SECOND = "b" * 40


def read(output: str, shas: list[str]) -> list[list[str]]:
    """Read one message field per commit from fixed Git output."""
    return read_commit_fields(
        lambda *_arguments, **_options: SimpleNamespace(stdout=output), ".", shas, ("%B",))


class CommitFieldGuardTest(unittest.TestCase):
    """Shifted or reordered records never reach a checker."""

    def test_valid_records_returned(self):
        output = f"{FIRST}\0one\0{SECOND}\0two\0"
        self.assertEqual(read(output, [FIRST, SECOND]), [[FIRST, "one"], [SECOND, "two"]])

    def test_wrong_field_count_rejected(self):
        for output in (
            "",
            f"{FIRST}\0one\0",
            f"{FIRST}\0one\0{SECOND}\0",
            f"{FIRST}\0one\0{SECOND}\0two\0extra\0",
            f"{FIRST}\0one\0{SECOND}\0two",
        ):
            with self.subTest(output=output):
                with self.assertRaisesRegex(ValueError, "malformed"):
                    read(output, [FIRST, SECOND])

    def test_reordered_commits_rejected(self):
        output = f"{SECOND}\0two\0{FIRST}\0one\0"
        with self.assertRaisesRegex(ValueError, "out of order"):
            read(output, [FIRST, SECOND])

    def test_repeated_commit_rejected(self):
        output = f"{FIRST}\0one\0{FIRST}\0one\0"
        with self.assertRaisesRegex(ValueError, "out of order"):
            read(output, [FIRST, SECOND])


if __name__ == "__main__":
    unittest.main()
