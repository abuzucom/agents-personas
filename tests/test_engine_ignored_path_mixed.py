"""Test the ignore_paths check on a reply that mixes cited files.

A reply can hold one finding on a reviewed file and one on an ignored file.
The check names only the ignored file. A reply with no ignored file passes.
"""

import unittest

from tests import test_engine_run_review as fixture

IGNORE_PATHS = ("**/CHANGELOG.md",)
IGNORED_FILE = "CHANGELOG.md"
REVIEWED_FILE = "app.py"


def _finding(file: str) -> dict:
    """Return one LOW finding on the given file."""
    return {"file": file, "line": 3, "severity": "LOW", "class": "2.13", "title": "t"}


class IgnoredPathMixedTest(unittest.TestCase):
    """The ignore_paths problem names each ignored file and no other file."""

    def test_mixed_reply_names_ignored_file(self):
        findings = [_finding(REVIEWED_FILE), _finding(IGNORED_FILE)]
        problem = fixture.run_review.ignored_path_problem(findings, IGNORE_PATHS)
        self.assertIn(IGNORED_FILE, problem)
        self.assertNotIn(REVIEWED_FILE, problem)

    def test_reviewed_files_return_empty(self):
        problem = fixture.run_review.ignored_path_problem([_finding(REVIEWED_FILE)], IGNORE_PATHS)
        self.assertEqual(problem, "")


if __name__ == "__main__":
    unittest.main()
