"""Test that the euler pin check accepts SHA-256 commit pins.

A SHA-256 repository names a commit with 64 hexadecimal characters. A
SHA-1 repository uses 40. The D1 check counts a full ID of either length
as a pin. A ref of any other length stays unpinned.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from tests import engine_loader

EULER_DIR = Path(__file__).resolve().parent.parent / "reviewers" / "euler"

with engine_loader.isolated_imports():
    sys.path.insert(0, str(EULER_DIR / "scripts"))
    import quality_checks  # resolved through the path set above

SHA1_HEX_LENGTH = 40
SHA256_HEX_LENGTH = 64
FULL_LENGTHS = (SHA1_HEX_LENGTH, SHA256_HEX_LENGTH)
OTHER_LENGTHS = (SHA1_HEX_LENGTH - 1, SHA1_HEX_LENGTH + 1, SHA256_HEX_LENGTH - 1, SHA256_HEX_LENGTH + 1)
WORKFLOW_PATH = ".github/workflows/ci.yml"
UNPINNED_CLASS = "D1"


def _workflow(ref: str) -> str:
    return f"jobs:\n  a:\n    steps:\n      - uses: actions/checkout@{ref} # v4\n"


def _reusable_workflow(ref: str) -> str:
    return f"jobs:\n  a:\n    uses: example-owner/example/.github/workflows/ci.yml@{ref}\n"


def _package(ref: str) -> str:
    return '{"dependencies": {"left-pad": "git+https://example.invalid/left-pad.git#' + ref + '"}}'


class Sha256PinTest(unittest.TestCase):
    """The unpinned check reads a 40 or 64 character commit ID as a pin."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def classes_for(self, relative: str, content: str) -> set[str]:
        """Run the unpinned check on one file and return the class IDs."""
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        findings = quality_checks.run_checks(["unpinned"], [path], self.root, changed=None)
        return {finding.class_id for finding in findings}

    def test_full_action_pin_is_clean(self):
        for length in FULL_LENGTHS:
            with self.subTest(length=length):
                self.assertNotIn(UNPINNED_CLASS, self.classes_for(WORKFLOW_PATH, _workflow("a" * length)))

    def test_other_action_ref_is_flagged(self):
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                self.assertIn(UNPINNED_CLASS, self.classes_for(WORKFLOW_PATH, _workflow("a" * length)))

    def test_uppercase_action_ref_is_flagged(self):
        classes = self.classes_for(WORKFLOW_PATH, _workflow("A" * SHA256_HEX_LENGTH))
        self.assertIn(UNPINNED_CLASS, classes)

    def test_full_workflow_pin_is_clean(self):
        for length in FULL_LENGTHS:
            with self.subTest(length=length):
                classes = self.classes_for(WORKFLOW_PATH, _reusable_workflow("a" * length))
                self.assertNotIn(UNPINNED_CLASS, classes)

    def test_other_workflow_ref_is_flagged(self):
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                classes = self.classes_for(WORKFLOW_PATH, _reusable_workflow("a" * length))
                self.assertIn(UNPINNED_CLASS, classes)

    def test_full_git_pin_is_clean(self):
        for length in FULL_LENGTHS:
            with self.subTest(length=length):
                self.assertNotIn(UNPINNED_CLASS, self.classes_for("package.json", _package("a" * length)))

    def test_other_git_ref_is_flagged(self):
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                self.assertIn(UNPINNED_CLASS, self.classes_for("package.json", _package("a" * length)))


if __name__ == "__main__":
    unittest.main()
