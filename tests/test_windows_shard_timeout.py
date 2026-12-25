#!/usr/bin/env python3
"""The Windows, macOS, and Linux test steps alone raise the per-shard time limit.

A Windows runner starts processes and writes files many times slower than a
Linux runner. Healthy shards that take about one second on Linux took 30 to
32 seconds there and crossed the 30 second default. On the macOS runner a
gate transaction test that copies and scans every tracked file passed the
15 second subprocess limit the default gives. The Linux coverage step met
the same limit. That shard took 9.8 to 19.3 seconds across five runs. Every
other job keeps the default.
"""
import unittest
from pathlib import Path

import yaml

from scripts import check_hook_coverage

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "sync-check.yml"
WINDOWS_JOB = "tests-windows"
RUN_TESTS_COMMAND = "python scripts/run_tests.py"
COVERAGE_COMMAND = "python scripts/check_hook_coverage.py"
WINDOWS_SHARD_TIMEOUT = "90"
MACOS_JOB = "tests-macos"
MACOS_SHARD_TIMEOUT = "60"
LINUX_JOB = "check-sync"
LINUX_SHARD_TIMEOUT = "60"
RAISED_JOBS = (WINDOWS_JOB, MACOS_JOB, LINUX_JOB)


def load_jobs() -> dict:
    """Return the jobs mapping of the sync check workflow."""
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return document["jobs"]


def find_command_step(job: dict, command: str) -> dict:
    """Return the one step of a job that runs the command."""
    steps = [step for step in job["steps"] if step.get("run") == command]
    if len(steps) != 1:
        raise AssertionError(f"expected one {command!r} step, found {len(steps)}")
    return steps[0]


def run_tests_step(job: dict) -> dict:
    """Return the one step of a job that runs the parallel test runner."""
    return find_command_step(job, RUN_TESTS_COMMAND)


class WindowsShardTimeoutTest(unittest.TestCase):
    """The Windows, macOS, and Linux test steps alone set the shard timeout."""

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

    def test_linux_step_sets_timeout(self):
        step = find_command_step(load_jobs()[LINUX_JOB], COVERAGE_COMMAND)
        variables = step.get("env", {})
        self.assertEqual(
            variables.get(check_hook_coverage.TIMEOUT_VARIABLE), LINUX_SHARD_TIMEOUT)

    def test_linux_timeout_passes_limits(self):
        environment = {check_hook_coverage.TIMEOUT_VARIABLE: LINUX_SHARD_TIMEOUT}
        _workers, timeout = check_hook_coverage.read_test_limits(environment)
        self.assertEqual(timeout, int(LINUX_SHARD_TIMEOUT))
        self.assertGreater(timeout, check_hook_coverage.TEST_SHARD_TIMEOUT_SECONDS)
        self.assertLess(timeout, check_hook_coverage.RESOURCE_SHARD_TIMEOUT_SECONDS)

    def test_other_jobs_keep_default(self):
        for name, job in load_jobs().items():
            if name in RAISED_JOBS:
                continue
            for step in job.get("steps", ()):
                with self.subTest(job=name, step=step.get("name")):
                    self.assertNotIn(
                        check_hook_coverage.TIMEOUT_VARIABLE, step.get("env", {}))
            with self.subTest(job=name):
                self.assertNotIn(check_hook_coverage.TIMEOUT_VARIABLE, job.get("env", {}))


if __name__ == "__main__":
    unittest.main()
