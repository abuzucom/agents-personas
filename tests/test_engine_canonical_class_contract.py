"""Test the canonical class contract edges in engine/run_review.py and the Freeman hook.

finding_classes() and merge_findings() accept a canonical list from any
caller. A list whose length differs from the findings list fails loudly. The
Freeman canonical_classes hook returns None for a finding without a usable
check, so the engine keeps that finding's raw class.
"""

import os
import unittest
from pathlib import Path

from tests import test_engine_run_review as fixture

REPO_ROOT = Path(__file__).resolve().parent.parent
FREEMAN_DIR = REPO_ROOT / "reviewers" / "freeman"
SANDBOX_VARIABLE = "PERSONAS_REQUIRE_SANDBOX"


def _finding(finding_class: str, line: int = 1) -> dict:
    return {"file": "app.py", "line": line, "class": finding_class}


class CanonicalListLengthTest(unittest.TestCase):
    """A canonical list must hold one entry per finding."""

    def test_short_list_fails_finding_classes(self):
        with self.assertRaises(ValueError):
            fixture.run_review.finding_classes([_finding("A"), _finding("B")], ["A"])

    def test_short_list_fails_merge_findings(self):
        with self.assertRaises(ValueError):
            fixture.run_review.merge_findings([_finding("A")], [_finding("B"), _finding("C", 2)], ["A"], ["B"])

    def test_long_list_fails_finding_classes(self):
        with self.assertRaises(ValueError):
            fixture.run_review.finding_classes([_finding("A")], ["A", "B"])


class FreemanUnusableCheckTest(unittest.TestCase):
    """The Freeman hook keeps the raw class of a finding without a usable check."""

    def setUp(self):
        # This test covers the hook result. tests/test_engine_hook_sandbox.py
        # covers the sandbox around call_hook.
        previous_mode = os.environ.get(SANDBOX_VARIABLE)
        os.environ[SANDBOX_VARIABLE] = "off"
        self.addCleanup(self.restore_sandbox_mode, previous_mode)

    @staticmethod
    def restore_sandbox_mode(previous_mode: str | None) -> None:
        if previous_mode is None:
            os.environ.pop(SANDBOX_VARIABLE, None)
            return
        os.environ[SANDBOX_VARIABLE] = previous_mode

    def test_unusable_check_returns_none(self):
        findings = [
            _finding("T1.1"),
            dict(_finding("T1.1"), check=7),
            dict(_finding("T1.1"), check=""),
            "not a finding",
        ]
        present, classes = fixture.run_review.call_hook(FREEMAN_DIR, "canonical_classes", [findings])
        self.assertTrue(present)
        self.assertEqual(classes, [None, None, None, None])


if __name__ == "__main__":
    unittest.main()
