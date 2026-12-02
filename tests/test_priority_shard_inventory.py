"""Test that every PRIORITY_TEST_SHARDS entry names an existing test class.

scripts/check_hook_coverage.py starts the listed shards first and gives
them the resource timeout. An entry for an absent file or class orders
nothing and hides a stale list.
"""

import ast
import importlib.util
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = REPO_ROOT / "tests"
SCRIPT_PATH = REPO_ROOT / "scripts" / "check_hook_coverage.py"


def _load():
    """Load the coverage script without registering it in sys.modules."""
    spec = importlib.util.spec_from_file_location("check_hook_coverage_inventory", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


coverage = _load()


def _class_names(test_file: Path) -> set[str]:
    """Return the top-level class names that a test file defines."""
    tree = ast.parse(test_file.read_text(encoding="utf-8"))
    return {node.name for node in tree.body if isinstance(node, ast.ClassDef)}


class PriorityShardInventoryTest(unittest.TestCase):
    """Each priority entry resolves to a test class on disk."""

    def test_priority_entries_name_classes(self):
        for label in coverage.PRIORITY_TEST_SHARDS:
            with self.subTest(label=label):
                file_name, _, class_name = label.partition("::")
                test_file = TESTS_DIR / file_name
                self.assertTrue(test_file.is_file(), f"{file_name} is absent")
                self.assertIn(class_name, _class_names(test_file))

    def test_priority_entries_are_unique(self):
        self.assertEqual(len(coverage.PRIORITY_TEST_SHARDS), len(set(coverage.PRIORITY_TEST_SHARDS)))


if __name__ == "__main__":
    unittest.main()
