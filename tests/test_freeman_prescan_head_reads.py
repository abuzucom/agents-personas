"""Test that Freeman prescan head reads stay inside the extracted head tree.

The engine extraction writes no symlinks. The prescan still refuses a
symlink or a path that resolves outside the head tree as defense in depth.
"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "reviewers" / "freeman" / "scripts"


def _load_prescan():
    sys.path.insert(0, str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location("freeman_prescan_head_reads", SCRIPTS_DIR / "freeman_prescan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prescan = _load_prescan()


class HeadReadTest(unittest.TestCase):
    """read_head_file returns text only for regular files inside the head tree."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.head = base / "head"
        self.head.mkdir()
        self.outside = base / "outside.txt"
        self.outside.write_text("host secret\n", encoding="utf-8")

    def test_head_read_regular_file(self):
        (self.head / "test_a.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
        self.assertEqual(prescan.read_head_file(self.head, "test_a.py"), ("def test_a():\n    pass\n", False))

    def test_head_read_refuses_symlink(self):
        link = self.head / "test_link.py"
        try:
            link.symlink_to(self.outside)
        except OSError as error:
            self.skipTest(f"symlink creation unavailable on this platform ({error})")
        self.assertEqual(prescan.read_head_file(self.head, "test_link.py"), (None, True))

    def test_head_read_refuses_escape(self):
        self.assertEqual(prescan.read_head_file(self.head, "../outside.txt"), (None, True))


if __name__ == "__main__":
    unittest.main()
