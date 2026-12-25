#!/usr/bin/env python3
"""The Windows and macOS test jobs alone raise the per-shard time limit.

A Windows runner starts processes and writes files many times slower than a
Linux runner. Healthy shards that take about one second on Linux took 30 to
32 seconds there and crossed the 30 second default. On the macOS runner a
gate transaction test that copies and scans every tracked file passed the
15 second subprocess limit the default gives. The hook coverage step of
check-sync runs the suite under a tracer, and the same test passed that
limit there. Every other Linux step keeps the default. A shard that really
slows down still fails there.
"""
import unittest
from pathlib import Path

import yaml

from scripts import check_hook_coverage

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "sync-check.yml"
WINDOWS_JOB = "tests-windows"
RUN_TESTS_COMMAND = "python scripts/run_tests.py"
WINDOWS_SHARD_TIMEOUT = "90"
MACOS_JOB = "tests-macos"
MACOS_SHARD_TIMEOUT = "60"
RAISED_JOBS = (WINDOWS_JOB, MACOS_JOB)
COVERAGE_JOB = "check-sync"
COVERAGE_COMMAND = "python scripts/check_hook_coverage.py"
COVERAGE_SHARD_TIMEOUT = "60"


def load_jobs() -> dict:
    """Return the jobs mapping of the sync check workflow."""
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return document["jobs"]


def run_tests_step(job: dict) -> dict:
    """Return the one step of a job that runs the parallel test runner."""
    steps = [step for step in job["steps"] if step.get("run") == RUN_TESTS_COMMAND]
    if len(steps) != 1:
        raise AssertionError(f"expected one run_tests.py step, found {len(steps)}")
    return steps[0]


class WindowsShardTimeoutTest(unittest.TestCase):
    """Only the Windows job sets the shard timeout variable."""

    def test_windows_step_sets_timeout(self):
        step = run_tests_step(load_jobs()[WINDOWS_JOB])
        variables = step.get("env", {})
        self.assertEqual(
            variables.get(check_hook_coverage.TIMEOUT_VARIABLE), WINDOWS_SHARD_TIMEOUT)

    def test_windows_timeout_passes_limits(self):
        environment = {check_hook_coverage.TIMEOUT_VARIABLE: WINDOWS_SHARD_TIMEOUT}
        _workers, timeout = check_hook_coverage.read_test_limits(environment)
        self.assertEqual(timeout, int(WINDOWS_SHARD_TIMEOUT))
        self.assertGreater(timeout, check_hook_coverage.TEST_SHARD_TIMEOUT_SECONDS)
        self.assertLess(timeout, check_hook_coverage.RESOURCE_SHARD_TIMEOUT_SECONDS)

    def test_macos_step_sets_timeout(self):
        step = run_tests_step(load_jobs()[MACOS_JOB])
        variables = step.get("env", {})
        self.assertEqual(
            variables.get(check_hook_coverage.TIMEOUT_VARIABLE), MACOS_SHARD_TIMEOUT)

    def test_macos_timeout_passes_limits(self):
        environment = {check_hook_coverage.TIMEOUT_VARIABLE: MACOS_SHARD_TIMEOUT}
        _workers, timeout = check_hook_coverage.read_test_limits(environment)
        self.assertEqual(timeout, int(MACOS_SHARD_TIMEOUT))
        self.assertGreater(timeout, check_hook_coverage.TEST_SHARD_TIMEOUT_SECONDS)
        self.assertLess(timeout, check_hook_coverage.RESOURCE_SHARD_TIMEOUT_SECONDS)

    def test_coverage_step_sets_timeout(self):
        steps = [step for step in load_jobs()[COVERAGE_JOB]["steps"]
                 if step.get("run") == COVERAGE_COMMAND]
        self.assertEqual(len(steps), 1)
        variables = steps[0].get("env", {})
        self.assertEqual(
            variables.get(check_hook_coverage.TIMEOUT_VARIABLE), COVERAGE_SHARD_TIMEOUT)

    def test_other_jobs_keep_default(self):
        for name, job in load_jobs().items():
            if name in RAISED_JOBS:
                continue
            for step in job.get("steps", ()):
                if name == COVERAGE_JOB and step.get("run") == COVERAGE_COMMAND:
                    continue
                with self.subTest(job=name, step=step.get("name")):
                    self.assertNotIn(
                        check_hook_coverage.TIMEOUT_VARIABLE, step.get("env", {}))
            with self.subTest(job=name):
                self.assertNotIn(check_hook_coverage.TIMEOUT_VARIABLE, job.get("env", {}))


if __name__ == "__main__":
    unittest.main()
