#!/usr/bin/env python3
"""The sync change guard sees a rewrite that keeps size and mtime.

Size and mtime alone miss an in-place rewrite of equal length inside one
timestamp tick. The file state must change whenever the bytes change.
"""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

# scripts/ is never on the path, however the suite is launched.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import sync

ORIGINAL_BYTES = b"policy text A\n"
REWRITTEN_BYTES = b"policy text B\n"


class RegularStateTest(unittest.TestCase):
    """_regular_state tracks file content."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "AGENTS.md"
        self.path.write_bytes(ORIGINAL_BYTES)

    def _rewrite_keeping_times(self, content: bytes) -> None:
        """Rewrite the file in place and restore its recorded times."""
        details = self.path.stat()
        with self.path.open("r+b") as handle:
            handle.write(content)
        os.utime(self.path, ns=(details.st_atime_ns, details.st_mtime_ns))

    def test_state_changes_with_content(self):
        before = sync._regular_state(self.path)
        self._rewrite_keeping_times(REWRITTEN_BYTES)
        after = sync._regular_state(self.path)
        self.assertNotEqual(after, before)
        self.assertEqual(before[-1], hashlib.sha256(ORIGINAL_BYTES).hexdigest())
        self.assertEqual(after[-1], hashlib.sha256(REWRITTEN_BYTES).hexdigest())

    def test_state_stable_without_change(self):
        before = sync._regular_state(self.path)
        self.assertEqual(sync._regular_state(self.path), before)


if __name__ == "__main__":
    unittest.main()
