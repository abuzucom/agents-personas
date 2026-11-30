"""Test the Freeman prescan scope on edited tests and on a partial test index.

A test function enters the assertion scan when the diff adds any line in its
body. An index walk that stops at the cap or skips a test file marks each
index item incomplete. The model then states the gap on the Unseen line in
place of a missing-test finding.
"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "reviewers" / "freeman" / "scripts"
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}


def _load_prescan():
    sys.path.insert(0, str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location("freeman_prescan_scope", SCRIPTS_DIR / "freeman_prescan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prescan = _load_prescan()


def _patch_adding(path: str, text: str, added_lines: set[int]) -> str:
    """Return a patch that adds the given line numbers and keeps the rest as context."""
    lines = text.splitlines()
    body = "".join(("+" if number in added_lines else " ") + line + "\n" for number, line in enumerate(lines, 1))
    old_count = len(lines) - len(added_lines)
    return f"--- a/{path}\n+++ b/{path}\n@@ -1,{old_count} +1,{len(lines)} @@\n{body}"


class TreeCase(unittest.TestCase):
    """Write files into a temporary head tree."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tree = Path(self.temp.name)

    def write(self, path: str, text: str) -> None:
        target = self.tree / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def scan(self, path: str, text: str, added_lines: set[int]) -> dict:
        self.write(path, text)
        patches = {path: _patch_adding(path, text, added_lines)}
        context, _ = prescan.build_prescan(self.tree, [path], patches, dict(OPTIONS))
        return context


class EditedTestScopeTest(TreeCase):
    """An existing test that gains a weak or empty body gets scanned."""

    def test_weak_assert_in_existing_test(self):
        text = "def test_old():\n    value = compute()\n    assert value\n"
        context = self.scan("tests/test_a.py", text, {3})
        self.assertEqual([item["check"] for item in context["prescan"]], ["T1.1a"])

    def test_removed_assert_leaves_empty_test(self):
        text = "def test_old():\n    compute()\n    log_done()\n"
        context = self.scan("tests/test_a.py", text, {3})
        self.assertEqual([item["check"] for item in context["prescan"]], ["T1.2"])

    def test_not_none_compare_is_weak(self):
        text = "def test_new():\n    assert compute() is not None\n"
        context = self.scan("tests/test_a.py", text, {1, 2})
        self.assertEqual([item["check"] for item in context["prescan"]], ["T1.1a"])

    def test_value_compare_stays_strong(self):
        text = "def test_new():\n    assert compute() == 3\n"
        context = self.scan("tests/test_a.py", text, {1, 2})
        self.assertEqual(context["prescan"], [])

    def test_untouched_function_stays_unscanned(self):
        text = "def test_old():\n    compute()\n\ndef test_new():\n    assert compute() == 3\n"
        context = self.scan("tests/test_a.py", text, {5})
        self.assertEqual(context["prescan"], [])


class PartialIndexTest(TreeCase):
    """A capped or lossy index walk marks the index items incomplete."""

    def test_complete_index_has_no_flag(self):
        self.write("tests/test_tax.py", "from billing.tax import vat\n\ndef test_vat():\n    assert vat(1) == 1\n")
        context = self.scan("billing/tax.py", "def vat(amount):\n    return amount\n", {1, 2})
        self.assertNotIn("incomplete", context["test_index"][0])

    def test_capped_walk_marks_incomplete(self):
        for number in range(3):
            self.write(f"tests/test_{number}.py", "def test_x():\n    assert 1 == 1\n")
        with mock.patch.object(prescan, "MAX_INDEXED_TESTS", 2):
            context = self.scan("billing/tax.py", "def vat(amount):\n    return amount\n", {1, 2})
        item = context["test_index"][0]
        self.assertTrue(item["incomplete"])
        self.assertEqual(item["skipped_tests"], 1)

    def test_oversized_test_marks_incomplete(self):
        self.write("tests/test_big.py", "# filler\n" * (prescan.MAX_FILE_BYTES // 9 + 1))
        context = self.scan("billing/tax.py", "def vat(amount):\n    return amount\n", {1, 2})
        item = context["test_index"][0]
        self.assertTrue(item["incomplete"])
        self.assertEqual(item["skipped_tests"], 1)


if __name__ == "__main__":
    unittest.main()
