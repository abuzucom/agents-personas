"""Test that a review which fails before a verdict warns and blocks no pull request.

A mode run that ends without a verdict writes no rendered.json. The check
run concludes neutral with a warning title. The job keeps going past the
failed review step, and the gate step prints a warning and exits 0.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests import test_review_workflow as fixture
from tests import test_review_workflow_cache as cache

REVIEW_JOBS = fixture.REVIEW_JOBS
HEREDOC_START = "python3 - <<'PY'\n"
HEREDOC_END = "\nPY"
RENDERED_OPENER = "if (fs.existsSync(path)) {"
FAILURE_OPENER = "} else {"


def _job_steps(job: str) -> dict:
    return {step["name"]: step for name, step in fixture._steps(fixture._workflow()) if name == job}


def _gate_script(job: str) -> str:
    """Return the Python heredoc of the gate step."""
    body = _job_steps(job)["Fail on a gating verdict"]["run"]
    start = body.index(HEREDOC_START) + len(HEREDOC_START)
    return body[start : body.index(HEREDOC_END, start)]


def _failure_branch(job: str) -> str:
    """Return the publish script block that runs when no rendered verdict exists.

    The block is the else branch that directly follows the rendered.json
    existence check. Brace matching bounds it, so text after the block
    cannot satisfy an assertion on it.
    """
    code = cache._code_lines(_job_steps(job)["Publish check run"]["with"]["script"])
    rendered_start = code.index(RENDERED_OPENER) + len(RENDERED_OPENER)
    remainder = code[rendered_start + len(cache._braced_block(code, RENDERED_OPENER)) :]
    if not remainder.startswith(FAILURE_OPENER):
        raise AssertionError("the rendered.json check has no directly following else branch")
    return cache._braced_block(remainder, FAILURE_OPENER)


def _run_gate(job: str, runner_temp: Path) -> subprocess.CompletedProcess:
    """Run the gate step script with no cached review and the given runner temp."""
    environment = {**os.environ, "RUNNER_TEMP": str(runner_temp), "CACHED_HIT": "false", "CACHED_CONCLUSION": ""}
    return subprocess.run(
        [sys.executable, "-c", _gate_script(job)],
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class NoVerdictWarningTest(unittest.TestCase):
    """A review without a verdict concludes neutral and fails no job."""

    def test_gate_step_warns_without_verdict(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job), tempfile.TemporaryDirectory() as directory:
                completed = _run_gate(job, Path(directory))
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIn("::warning", completed.stdout)
                self.assertIn("failed before a verdict", completed.stdout)

    def test_check_run_concludes_neutral(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job):
                failure_branch = _failure_branch(job)
                self.assertEqual(failure_branch.count("conclusion:"), 1)
                self.assertIn('conclusion: "neutral"', failure_branch)
                self.assertIn("Review failed before a verdict", failure_branch)

    def test_review_step_continues_on_error(self):
        for job in REVIEW_JOBS:
            with self.subTest(job=job):
                self.assertIs(_job_steps(job)["Run review"].get("continue-on-error"), True)


if __name__ == "__main__":
    unittest.main()
