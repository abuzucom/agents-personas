"""Test the pull request comment that engine/review_output.py renders for a failed review.

A review that ends without a verdict leaves failure.json. The renderer turns
it into a comment that shows each rejected reply and its rejection reason.
The comment carries its own marker, so a later successful run on the same
head still posts its review. It carries no annotations.
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ENGINE_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


from tests import engine_loader

with engine_loader.isolated_imports():
    review_output = _load("review_output")

HEAD = "a" * 40
BASE = "b" * 40
RUN_URL = "https://github.com/owner/repo/actions/runs/1"


def _failure(**changes) -> dict:
    record = {
        "persona": "freeman",
        "mode": "tests",
        "base_sha": BASE,
        "head_sha": HEAD,
        "stage": "review",
        "error": "invalid response after one retry: finding blocks lack required fields",
        "attempts": [
            {"reply": "first reply", "problem": "no VERDICT line at column zero"},
            {"reply": "second reply", "problem": "finding blocks lack required fields"},
        ],
    }
    record.update(changes)
    return record


class FailureCommentTest(unittest.TestCase):
    """The failure comment shows each rejected reply under its rejection reason."""

    def test_heading_names_failure(self):
        body = review_output.failure_comment_body(_failure(), RUN_URL)
        self.assertIn("## Freeman tests review: FAILED BEFORE A VERDICT", body)
        self.assertIn(f"Workflow run: {RUN_URL}", body)

    def test_attempts_shown_in_order(self):
        body = review_output.failure_comment_body(_failure())
        first = body.index("first reply")
        second = body.index("second reply")
        self.assertLess(first, second)
        self.assertIn("no VERDICT line at column zero", body)
        self.assertIn("finding blocks lack required fields", body)

    def test_marker_differs_from_review(self):
        body = review_output.failure_comment_body(_failure())
        review_marker = review_output.comment_marker("freeman", "tests", HEAD)
        self.assertFalse(body.startswith(review_marker))
        self.assertTrue(body.startswith(review_output.failure_marker("freeman", "tests", HEAD)))

    def test_hostile_backticks_fenced(self):
        reply = "````\n[link](https://example.invalid)\n````"
        body = review_output.failure_comment_body(_failure(attempts=[{"reply": reply, "problem": "p"}]))
        self.assertIn("`````\n" + reply + "\n`````", body)

    def test_error_without_attempts_shown(self):
        body = review_output.failure_comment_body(_failure(attempts=[], error="model command failed with exit code 7"))
        self.assertIn("model command failed with exit code 7", body)
        self.assertIn("No model reply", body)

    def test_comment_size_capped(self):
        attempts = [{"reply": "x" * 50_000, "problem": "p"}, {"reply": "y" * 50_000, "problem": "p"}]
        body = review_output.failure_comment_body(_failure(attempts=attempts))
        self.assertLessEqual(len(body), review_output.MAX_COMMENT_CHARS)
        self.assertTrue(body.endswith(review_output.TRUNCATION_NOTE))


class FailureCliTest(unittest.TestCase):
    """The --failure form writes the comment body and no check fields."""

    def test_cli_writes_comment_only(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "failure.json"
            out = Path(directory) / "failure-rendered.json"
            source.write_text(json.dumps(_failure()), encoding="utf-8")
            code = review_output.main(["--failure", str(source), "--out", str(out), "--run-url", RUN_URL])
            rendered = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(set(rendered), {"comment_body"})
        self.assertIn("FAILED BEFORE A VERDICT", rendered["comment_body"])

    def test_cli_rejects_malformed_record(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "failure.json"
            source.write_text("[]", encoding="utf-8")
            code = review_output.main(["--failure", str(source), "--out", str(Path(directory) / "out.json")])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
