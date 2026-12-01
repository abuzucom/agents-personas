"""Test the scripts/complete_gate_adoption.py command line entry point.

main refuses a candidate outside .gate-staging, a missing staging root, and
a candidate that fails check_gate_adoption.py. Each refusal exits 1 and
leaves the adoption root unchanged.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPOSITORY_ROOT / "scripts" / "complete_gate_adoption.py"
CLI_TIMEOUT_SECONDS = 60
FAILURE_PREFIX = "gate adoption transaction failed:"


class MainEntryTest(unittest.TestCase):
    """main exits 1 with a stated cause and installs nothing on a refused candidate."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "adopter"
        self.root.mkdir()
        (self.root / "README.md").write_text("adopter\n", encoding="utf-8")

    def run_main(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *arguments],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            timeout=CLI_TIMEOUT_SECONDS,
        )

    def snapshot(self) -> list[str]:
        return sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*"))

    def test_missing_candidate_option_fails(self):
        completed = self.run_main()
        self.assertEqual(completed.returncode, 2)
        self.assertIn("--candidate", completed.stderr)

    def test_missing_staging_root_fails(self):
        before = self.snapshot()
        completed = self.run_main("--candidate", ".gate-staging/candidate")
        self.assertEqual(completed.returncode, 1)
        self.assertIn(FAILURE_PREFIX, completed.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_candidate_outside_staging_fails(self):
        (self.root / ".gate-staging").mkdir()
        (self.root / "elsewhere").mkdir()
        before = self.snapshot()
        completed = self.run_main("--candidate", "elsewhere")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("candidate must be a directory below .gate-staging", completed.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_unvalidated_candidate_installs_nothing(self):
        # The adopter root holds no check_gate_adoption.py, so validation
        # cannot pass and main must refuse before any copy.
        (self.root / ".gate-staging" / "candidate").mkdir(parents=True)
        before = self.snapshot()
        completed = self.run_main("--candidate", ".gate-staging/candidate")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("candidate fails check_gate_adoption.py", completed.stderr)
        self.assertNotIn("transaction completed", completed.stdout)
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
