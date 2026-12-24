"""Test the failure record that engine/run_review.py writes when a mode yields no verdict.

A review that fails before a verdict writes failure.json beside the case.
A model command failure is such a run. It exits 1 and writes no
result.json. A reply that stays invalid after the retry ends in a
NEEDS-HUMAN verdict instead. result.json then keeps each rejected model
reply and its rejection reason under the chunk entry.
"""

import json
import os
import unittest
from unittest import mock

from tests import test_engine_run_review as fixture

run_review = fixture.run_review


class FailureRecordTest(unittest.TestCase):
    """main() writes failure.json for every error that ends a mode without a verdict."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script

    def run_main(self) -> int:
        argv = [
            "--root",
            str(self.root),
            "--persona",
            "euler",
            "--mode",
            "quality",
            "--repo",
            str(self.repo),
            "--base",
            self.base,
            "--head",
            self.head,
            "--pr-number",
            "3",
            "--out-dir",
            str(self.out),
        ]
        environment = {"MODEL_CALL_COMMAND": "python adapter/fake.py", "PR_TITLE": "Title", "PR_BODY": "Body"}
        with mock.patch.dict(os.environ, environment):
            return run_review.main(argv)

    def failure(self) -> dict:
        return json.loads((self.out / "failure.json").read_text(encoding="utf-8"))

    def attempts(self) -> list[dict]:
        """Return the rejected replies that result.json stores for the one chunk."""
        result = json.loads((self.out / "result.json").read_text(encoding="utf-8"))
        return result["chunk_results"][0]["attempts"]

    def test_invalid_replies_recorded(self):
        self.script("first reply without verdict", "second reply without verdict")
        self.assertEqual(self.run_main(), 0)
        attempts = self.attempts()
        self.assertEqual(
            [item["reply"] for item in attempts],
            [
                "first reply without verdict",
                "second reply without verdict",
            ],
        )
        self.assertTrue(all(item["problem"] for item in attempts))
        self.assertFalse((self.out / "failure.json").exists())

    def test_record_names_the_run(self):
        self.script(7)
        self.run_main()
        record = self.failure()
        self.assertEqual(
            (record["persona"], record["mode"], record["base_sha"], record["head_sha"]),
            ("euler", "quality", self.base, self.head),
        )

    def test_failure_writes_no_result(self):
        self.script(7)
        self.run_main()
        self.assertFalse((self.out / "result.json").exists())

    def test_model_exit_recorded_without_attempts(self):
        self.script(7)
        self.assertEqual(self.run_main(), 1)
        record = self.failure()
        self.assertEqual(record["attempts"], [])
        self.assertIn("model command failed with exit code 7", record["error"])

    def test_control_characters_removed(self):
        self.script("bad\x07 reply", "bad\x1b reply")
        self.run_main()
        self.assertEqual([item["reply"] for item in self.attempts()], ["bad reply", "bad reply"])

    def test_valid_run_writes_no_failure(self):
        self.script(fixture._reply("APPROVE"))
        self.assertEqual(self.run_main(), 0)
        self.assertFalse((self.out / "failure.json").exists())


if __name__ == "__main__":
    unittest.main()
