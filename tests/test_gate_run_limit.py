"""The gate transaction tests keep most of the shard limit for one script run.

tests/test_complete_gate_adoption_main.py derives one subprocess limit from
the shard limit. tests/test_gate_transaction_route.py imports that limit. A
limit of half the shard time leaves one run 45 of the 90 seconds that the
Windows job sets. Each case reads the limit in a fresh interpreter under one
shard limit.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT_VARIABLE = "AGENTS_TEST_SHARD_TIMEOUT_SECONDS"
PRINT_LIMIT = "from tests.test_complete_gate_adoption_main import TIMEOUT_SECONDS; print(TIMEOUT_SECONDS)"
RESERVE_SECONDS = 5
DEFAULT_SHARD_LIMIT = 30
WINDOWS_SHARD_LIMIT = 90
# Shorter than twice the reserve. Half of the limit then exceeds the limit
# less the reserve.
SHORT_SHARD_LIMIT = 8
READ_TIMEOUT_SECONDS = 30


def read_run_limit(shard_limit: int) -> float:
    """Return the limit per script run under one shard limit."""
    environment = dict(os.environ)
    environment[TIMEOUT_VARIABLE] = str(shard_limit)
    completed = subprocess.run(
        [sys.executable, "-c", PRINT_LIMIT],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=READ_TIMEOUT_SECONDS,
        check=True,
    )
    return float(completed.stdout)


class GateRunLimitTest(unittest.TestCase):
    """One script run gets the shard limit less the reserve, with half the limit as the floor."""

    def test_windows_limit_keeps_reserve_only(self):
        self.assertEqual(read_run_limit(WINDOWS_SHARD_LIMIT), WINDOWS_SHARD_LIMIT - RESERVE_SECONDS)

    def test_default_limit_keeps_reserve_only(self):
        self.assertEqual(read_run_limit(DEFAULT_SHARD_LIMIT), DEFAULT_SHARD_LIMIT - RESERVE_SECONDS)

    def test_short_limit_keeps_half(self):
        self.assertEqual(read_run_limit(SHORT_SHARD_LIMIT), SHORT_SHARD_LIMIT / 2)

    def test_run_limit_below_shard_limit(self):
        for shard_limit in (SHORT_SHARD_LIMIT, DEFAULT_SHARD_LIMIT, WINDOWS_SHARD_LIMIT):
            with self.subTest(shard_limit=shard_limit):
                self.assertLess(read_run_limit(shard_limit), shard_limit)


if __name__ == "__main__":
    unittest.main()
