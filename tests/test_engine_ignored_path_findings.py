"""Test that a finding cannot cite a file the mode ignores.

A mode's ignore_paths list keeps matching files out of every envelope. A
finding on such a file cites material the model never received. The
engine rejects the reply, and the single retry asks the model to drop the
finding.
"""

import json
import unittest

from tests import test_engine_run_review as fixture

IGNORED_FILE = "CHANGELOG.md"


def _finding(file: str) -> dict:
    """Return one LOW finding on the given file."""
    return {"file": file, "line": 3, "severity": "LOW", "class": "2.13", "title": "t"}


class IgnoredPathFindingTest(unittest.TestCase):
    """A reply with a finding on an ignored path counts as invalid."""

    tearDown = fixture.RunReviewTest.tearDown
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def setUp(self):
        fixture.RunReviewTest.setUp(self)
        manifest_path = self.root / "reviewers" / "euler" / "reviewer.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["modes"]["quality"]["ignore_paths"] = ["**/CHANGELOG.md"]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    def test_ignored_path_finding_fails_run(self):
        reply = fixture._reply("APPROVE", [_finding(IGNORED_FILE)])
        self.script(reply, reply)
        with self.assertRaisesRegex(fixture.run_review.ReviewError, "ignore_paths"):
            fixture.run_review.run_mode(self.options())

    def test_retry_drops_ignored_finding(self):
        self.script(fixture._reply("APPROVE", [_finding(IGNORED_FILE)]), fixture._reply("APPROVE"))
        result = fixture.run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("APPROVE", []))
        retry_prompt = self.prompts()[1]
        self.assertIn(IGNORED_FILE, retry_prompt)
        self.assertIn("Remove each such block and its VERDICT_JSON entry", retry_prompt)

    def test_changed_file_finding_passes(self):
        self.script(fixture._reply("APPROVE", [_finding("app.py")]))
        result = fixture.run_review.run_mode(self.options())
        self.assertEqual(result["findings"], [_finding("app.py")])

    def test_nested_ignored_path_rejected(self):
        reply = fixture._reply("APPROVE", [_finding("docs/CHANGELOG.md")])
        self.script(reply, reply)
        with self.assertRaisesRegex(fixture.run_review.ReviewError, "ignore_paths"):
            fixture.run_review.run_mode(self.options())


if __name__ == "__main__":
    unittest.main()
