"""Test the restore edge cases of tests/engine_loader.py.

isolated_imports puts back every saved module the block deleted or
replaced. load_module removes its own registration when the module raises
during execution.
"""

import sys
import tempfile
import types
import unittest
from pathlib import Path

from tests import engine_loader

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
PROBE_NAME = "engine_loader_restore_probe"


class RestoreSavedModuleTest(unittest.TestCase):
    """A saved module returns after the block deletes or replaces it."""

    def setUp(self):
        self.saved = engine_loader.load_module(PROBE_NAME, ENGINE_DIR / "envelope.py")
        self.addCleanup(sys.modules.pop, PROBE_NAME, None)

    def test_deleted_module_is_restored(self):
        with engine_loader.isolated_imports():
            del sys.modules[PROBE_NAME]
        self.assertIs(sys.modules.get(PROBE_NAME), self.saved)

    def test_foreign_replacement_is_restored(self):
        with engine_loader.isolated_imports():
            sys.modules[PROBE_NAME] = types.ModuleType(PROBE_NAME)
        self.assertIs(sys.modules.get(PROBE_NAME), self.saved)


class FailedLoadTest(unittest.TestCase):
    """A module that raises during execution leaves no registration."""

    def test_failed_load_unregisters_module(self):
        with tempfile.TemporaryDirectory() as directory:
            broken = Path(directory) / "broken.py"
            broken.write_text("raise RuntimeError('load failure')\n", encoding="ascii")
            with self.assertRaisesRegex(RuntimeError, "load failure"):
                engine_loader.load_module(PROBE_NAME, broken)
        self.assertNotIn(PROBE_NAME, sys.modules)

    def test_failed_load_restores_previous(self):
        previous = types.ModuleType(PROBE_NAME)
        sys.modules[PROBE_NAME] = previous
        self.addCleanup(sys.modules.pop, PROBE_NAME, None)
        with tempfile.TemporaryDirectory() as directory:
            broken = Path(directory) / "broken.py"
            broken.write_text("raise RuntimeError('load failure')\n", encoding="ascii")
            with self.assertRaises(RuntimeError):
                engine_loader.load_module(PROBE_NAME, broken)
        self.assertIs(sys.modules.get(PROBE_NAME), previous)


if __name__ == "__main__":
    unittest.main()
