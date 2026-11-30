"""Test the Freeman prescan on assertion-free JS tests and on the bounded index walk.

An added JS or TS test block with no expect() and no assert call gets a
T1.2 candidate. The index walk keeps at most MAX_INDEXED_TESTS paths and
counts the rest.
"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "reviewers" / "freeman" / "scripts"
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}


def _load_prescan():
    sys.path.insert(0, str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location("freeman_prescan_gaps", SCRIPTS_DIR / "freeman_prescan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prescan = _load_prescan()


def _added_patch(path: str, text: str) -> str:
    lines = text.splitlines()
    body = "".join(f"+{line}\n" for line in lines)
    return f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n{body}"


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

    def checks_for(self, path: str, text: str) -> list[tuple[int, str]]:
        self.write(path, text)
        context, _ = prescan.build_prescan(self.tree, [path], {path: _added_patch(path, text)}, dict(OPTIONS))
        return [(item["line"], item["check"]) for item in context["prescan"]]


class JavaScriptEmptyTestTest(TreeCase):
    """An added JS test block that cannot fail gets a T1.2 candidate."""

    def test_js_block_without_expect_flags(self):
        text = "test('totals', () => {\n  total([1, 2]);\n});\n"
        self.assertEqual(self.checks_for("web/a.test.ts", text), [(1, "T1.2")])

    def test_js_it_block_flags(self):
        text = "describe('cart', () => {\n  it('adds', async () => {\n    await add(1);\n  });\n});\n"
        self.assertEqual(self.checks_for("web/cart.spec.js", text), [(2, "T1.2")])

    def test_js_block_with_expect_passes(self):
        text = "test('totals', () => {\n  expect(total([1, 2])).toBe(3);\n});\n"
        self.assertEqual(self.checks_for("web/a.test.ts", text), [])

    def test_js_block_with_assert_passes(self):
        text = "test('totals', () => {\n  assert.equal(total([1, 2]), 3);\n});\n"
        self.assertEqual(self.checks_for("web/a.test.ts", text), [])


class BoundedWalkTest(TreeCase):
    """The index walk keeps at most the cap of paths and counts the rest."""

    def test_walk_keeps_only_cap(self):
        for number in range(3):
            self.write(f"tests/test_{number}.py", "def test_x():\n    assert 1 == 1\n")
        paths, total = prescan._walk_test_files(self.tree, [], 2)
        self.assertEqual((paths, total), (["tests/test_0.py", "tests/test_1.py"], 3))


if __name__ == "__main__":
    unittest.main()
