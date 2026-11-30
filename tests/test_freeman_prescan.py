"""Test reviewers/freeman/scripts/freeman_prescan.py on synthetic head trees.

The prescan finds test files, sorts each into a layer, scans added lines for
near-certain candidates, reports existing skip markers and CI suppressions,
and indexes which tests reach each changed source symbol.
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
    spec = importlib.util.spec_from_file_location("freeman_prescan_unit", SCRIPTS_DIR / "freeman_prescan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prescan = _load_prescan()


def _added_patch(path: str, text: str) -> str:
    lines = text.splitlines()
    body = "".join(f"+{line}\n" for line in lines)
    return f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n{body}"


def _context_patch(path: str, text: str, added_line: int) -> str:
    """Return a patch that adds only one line of text and keeps the rest as context."""
    lines = text.splitlines()
    body = "".join(("+" if number == added_line else " ") + line + "\n" for number, line in enumerate(lines, 1))
    return f"--- a/{path}\n+++ b/{path}\n@@ -1,{len(lines) - 1} +1,{len(lines)} @@\n{body}"


class TreeCase(unittest.TestCase):
    """Write files into a temporary head tree and run the prescan."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tree = Path(self.temp.name)

    def write(self, path: str, text: str) -> None:
        target = self.tree / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def run_added(self, files: dict, options: dict | None = None) -> tuple[dict, list]:
        for path, text in files.items():
            self.write(path, text)
        patches = {path: _added_patch(path, text) for path, text in files.items()}
        return prescan.build_prescan(self.tree, list(files), patches, options or dict(OPTIONS))

    def checks(self, context: dict) -> list[str]:
        return sorted(item["check"] for item in context["prescan"])


class TestFileDetectionTest(TreeCase):
    """Test paths follow the common naming conventions."""

    def test_common_test_paths_detected(self):
        for path in ("tests/x.py", "pkg/test_x.py", "pkg/x_test.py", "web/a.test.ts", "web/a.spec.jsx", "go/a_test.go"):
            with self.subTest(path=path):
                self.assertTrue(prescan.is_test_path(path, []))

    def test_source_paths_not_detected(self):
        for path in ("pkg/app.py", "web/a.ts", "go/a.go", "docs/testing.md"):
            with self.subTest(path=path):
                self.assertFalse(prescan.is_test_path(path, []))

    def test_layout_glob_marks_test(self):
        layout = prescan.parse_layout("e2e=checks/**/*.py")
        self.assertTrue(prescan.is_test_path("checks/flow/run.py", layout))


class OptionTest(TreeCase):
    """Bad option values fail before any scan."""

    def test_unknown_layer_rejected(self):
        with self.assertRaisesRegex(ValueError, "smoke=tests/\\*"):
            prescan.parse_layout("smoke=tests/*")

    def test_entry_without_glob_rejected(self):
        with self.assertRaisesRegex(ValueError, "unit"):
            prescan.parse_layout("unit")

    def test_layout_accepts_commas_and_newlines(self):
        layout = prescan.parse_layout("unit=tests/unit/*\ne2e=tests/e2e/*, integration=tests/it/*")
        self.assertEqual([layer for layer, _glob in layout], ["unit", "e2e", "integration"])

    def test_control_character_flows_rejected(self):
        with self.assertRaisesRegex(ValueError, "critical_flows"):
            self.run_added(
                {"tests/test_a.py": "def test_a():\n    assert 1 == 1\n"}, {**OPTIONS, "critical_flows": "a\x07"}
            )


class LayerTest(TreeCase):
    """Each changed test file gets a layer and a source."""

    def layers(self, files: dict, layout: str = "") -> dict:
        context, _unreviewed = self.run_added(files, {**OPTIONS, "test_layout": layout})
        return {item["file"]: (item["layer"], item["source"]) for item in context["test_layers"]}

    def test_classifier_reads_path_segments(self):
        layers = self.layers({
            "tests/integration/test_db.py": "def test_db():\n    assert 1 == 1\n",
            "tests/unit/test_fee.py": "def test_fee():\n    assert 1 == 1\n",
        })
        self.assertEqual(layers["tests/integration/test_db.py"], ("integration", "classifier"))
        self.assertEqual(layers["tests/unit/test_fee.py"], ("unit", "classifier"))

    def test_playwright_import_means_e2e(self):
        layers = self.layers({"web/login.spec.ts": "import { test } from '@playwright/test';\n"})
        self.assertEqual(layers["web/login.spec.ts"], ("e2e", "classifier"))

    def test_layout_option_wins(self):
        layers = self.layers({"tests/unit/test_fee.py": "def test_fee():\n    assert 1 == 1\n"}, "e2e=tests/unit/*")
        self.assertEqual(layers["tests/unit/test_fee.py"], ("e2e", "test_layout"))


class PythonScanTest(TreeCase):
    """Python test functions get the T1.2 and T1.1a candidates."""

    def test_empty_test_flags_t12(self):
        context, _ = self.run_added({"tests/test_a.py": "def test_a():\n    compute()\n"})
        self.assertEqual(self.checks(context), ["T1.2"])

    def test_raises_block_counts_as_assertion(self):
        text = "import pytest\n\ndef test_a():\n    with pytest.raises(ValueError):\n        compute()\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), [])

    def test_truthy_assert_flags_t11a(self):
        context, _ = self.run_added({"tests/test_a.py": "def test_a():\n    assert compute()\n"})
        self.assertEqual(self.checks(context), ["T1.1a"])

    def test_assert_true_flags_t11a(self):
        text = "class T:\n    def test_a(self):\n        self.assertIsNotNone(compute())\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), ["T1.1a"])

    def test_equality_assert_passes(self):
        context, _ = self.run_added({"tests/test_a.py": "def test_a():\n    assert compute() == 3\n"})
        self.assertEqual(self.checks(context), [])

    def test_unchanged_test_not_scanned(self):
        text = "def test_old():\n    compute()\n\ndef test_new():\n    assert compute() == 3\n"
        self.write("tests/test_a.py", text)
        patches = {"tests/test_a.py": _context_patch("tests/test_a.py", text, 5)}
        context, _ = prescan.build_prescan(self.tree, ["tests/test_a.py"], patches, dict(OPTIONS))
        self.assertEqual(self.checks(context), [])


class JavaScriptScanTest(TreeCase):
    """JS and TS test lines get the T1.2 and T1.1a candidates."""

    def test_expect_without_matcher_flags(self):
        context, _ = self.run_added({"web/a.test.ts": "test('a', () => {\n  expect(total());\n});\n"})
        self.assertEqual(self.checks(context), ["T1.2"])

    def test_weak_matchers_only_flag(self):
        text = "test('a', () => {\n  expect(total()).toBeTruthy();\n  expect(user).toBeDefined();\n});\n"
        context, _ = self.run_added({"web/a.test.ts": text})
        self.assertEqual(self.checks(context), ["T1.1a", "T1.1a"])

    def test_strong_matcher_clears_file(self):
        text = "test('a', () => {\n  expect(user).toBeDefined();\n  expect(total()).toBe(4);\n});\n"
        context, _ = self.run_added({"web/a.test.ts": text})
        self.assertEqual(self.checks(context), [])


class DeterminismScanTest(TreeCase):
    """Clock, randomness, and sleep candidates on added test lines."""

    def test_live_clock_flags_t61a(self):
        text = "from datetime import datetime\n\ndef test_a():\n    assert stamp(datetime.now()) == 1\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), ["T6.1a"])

    def test_frozen_clock_passes(self):
        text = (
            "import freezegun\nfrom datetime import datetime\n\ndef test_a():\n    assert stamp(datetime.now()) == 1\n"
        )
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), [])

    def test_unseeded_random_flags_t61b(self):
        text = "import random\n\ndef test_a():\n    assert pick(random.choice([1, 2])) == 1\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), ["T6.1b"])

    def test_seeded_random_passes(self):
        text = "import random\nrandom.seed(4)\n\ndef test_a():\n    assert pick(random.choice([1, 2])) == 1\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), [])

    def test_sleep_flags_t62a(self):
        text = "import time\n\ndef test_a():\n    time.sleep(2)\n    assert done() == 1\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), ["T6.2a"])

    def test_zero_sleep_passes(self):
        text = "import time\n\ndef test_a():\n    time.sleep(0)\n    assert done() == 1\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), [])

    def test_numeric_cypress_wait_flags(self):
        context, _ = self.run_added({"web/a.spec.ts": "it('a', () => {\n  cy.wait(500);\n  cy.get('#x');\n});\n"})
        self.assertIn("T6.2a", self.checks(context))


class StaleMarkerTest(TreeCase):
    """Existing skips and CI suppressions get T7.5. Added ones stay with euler."""

    def test_existing_skip_flags_t75(self):
        text = (
            "import pytest\n\n@pytest.mark.skip\ndef test_old():\n    assert 1 == 1\n\n"
            "def test_new():\n    assert 2 == 2\n"
        )
        self.write("tests/test_a.py", text)
        patches = {"tests/test_a.py": _context_patch("tests/test_a.py", text, 8)}
        context, _ = prescan.build_prescan(self.tree, ["tests/test_a.py"], patches, dict(OPTIONS))
        self.assertEqual([(item["check"], item["line"]) for item in context["prescan"]], [("T7.5", 3)])

    def test_added_skip_not_flagged(self):
        text = "import pytest\n\n@pytest.mark.skip\ndef test_new():\n    assert 1 == 1\n"
        context, _ = self.run_added({"tests/test_a.py": text})
        self.assertEqual(self.checks(context), [])

    def test_existing_ci_suppression_flags(self):
        text = "jobs:\n  test:\n    continue-on-error: true\n    steps:\n      - run: pytest\n      - run: echo done\n"
        self.write(".github/workflows/ci.yml", text)
        patches = {".github/workflows/ci.yml": _context_patch(".github/workflows/ci.yml", text, 6)}
        context, _ = prescan.build_prescan(self.tree, [".github/workflows/ci.yml"], patches, dict(OPTIONS))
        self.assertEqual([(item["check"], item["line"]) for item in context["prescan"]], [("T7.5", 3)])


class ItemShapeTest(TreeCase):
    """Items carry the documented keys and sequential identifiers."""

    def test_items_carry_documented_keys(self):
        context, _ = self.run_added({"tests/test_a.py": "def test_a():\n    compute()\n\ndef test_b():\n    go()\n"})
        self.assertEqual([item["id"] for item in context["prescan"]], ["P1", "P2"])
        for item in context["prescan"]:
            self.assertEqual(set(item), {"id", "file", "line", "check", "message"})

    def test_context_keys_are_fixed(self):
        context, _ = self.run_added({"tests/test_a.py": "def test_a():\n    assert 1 == 1\n"})
        self.assertEqual(set(context), {"prescan", "test_layers", "test_index"})


class BoundsTest(TreeCase):
    """Oversized and unparsable files go to the unreviewed list."""

    def test_oversized_file_unreviewed(self):
        text = "x = 1\n" * (prescan.MAX_FILE_BYTES // 6 + 1)
        context, unreviewed = self.run_added({"tests/test_big.py": text})
        self.assertEqual(unreviewed, ["tests/test_big.py"])
        self.assertEqual(context["prescan"], [])

    def test_syntax_error_unreviewed(self):
        _context, unreviewed = self.run_added({"tests/test_bad.py": "def test_a(:\n    pass\n"})
        self.assertEqual(unreviewed, ["tests/test_bad.py"])

    def test_deleted_file_is_skipped(self):
        patches = {"tests/test_gone.py": "--- a/tests/test_gone.py\n+++ /dev/null\n"}
        context, unreviewed = prescan.build_prescan(self.tree, ["tests/test_gone.py"], patches, dict(OPTIONS))
        self.assertEqual((context["prescan"], unreviewed), ([], []))


class TestIndexTest(TreeCase):
    """The index names the tests that reach each changed source symbol."""

    def test_python_symbols_list_tests(self):
        self.write(
            "tests/test_fees.py", "from billing.fees import late_fee\n\ndef test_fee():\n    assert late_fee(1) == 2\n"
        )
        source = "def late_fee(days):\n    return days * 2\n\nclass Ledger:\n    pass\n"
        context, _ = self.run_added({"billing/fees.py": source})
        index = {item["symbol"]: item["tests"] for item in context["test_index"]}
        self.assertEqual(index, {"late_fee": ["tests/test_fees.py"], "Ledger": ["tests/test_fees.py"]})

    def test_untested_symbol_lists_none(self):
        context, _ = self.run_added({"billing/tax.py": "def vat(amount):\n    return amount\n"})
        self.assertEqual(context["test_index"], [{"file": "billing/tax.py", "symbol": "vat", "tests": []}])

    def test_javascript_module_lists_importers(self):
        self.write("web/cart.test.ts", "import { total } from './cart';\n")
        context, _ = self.run_added({"web/cart.ts": "export function total() { return 1; }\n"})
        self.assertEqual(
            context["test_index"], [{"file": "web/cart.ts", "symbol": None, "tests": ["web/cart.test.ts"]}]
        )

    def test_index_walk_is_capped(self):
        self.assertEqual(prescan.MAX_INDEXED_TESTS, 2000)


if __name__ == "__main__":
    unittest.main()
