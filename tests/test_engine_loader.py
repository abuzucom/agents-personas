"""Test tests/engine_loader.py, the import isolation for engine test files."""

import sys
import tempfile
import unittest
from pathlib import Path

from tests import engine_loader

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"


class IsolatedImportsTest(unittest.TestCase):
    """Modules share one registration inside a block and leave none after it."""

    def test_block_shares_sibling_modules(self):
        with engine_loader.isolated_imports():
            sandbox = engine_loader.load_module("sandbox", ENGINE_DIR / "sandbox.py")
            run_review = engine_loader.load_module("run_review", ENGINE_DIR / "run_review.py")
        self.assertIs(run_review.sandbox, sandbox)

    def test_block_drops_repository_modules(self):
        saved = {name: sys.modules.get(name) for name in ("sandbox", "run_review", "reviewers", "envelope")}
        with engine_loader.isolated_imports():
            engine_loader.load_module("run_review", ENGINE_DIR / "run_review.py")
        for name, module in saved.items():
            with self.subTest(name=name):
                self.assertIs(sys.modules.get(name), module)

    def test_block_restores_sys_path(self):
        saved_path = list(sys.path)
        with engine_loader.isolated_imports():
            engine_loader.load_module("build_pr_case", ENGINE_DIR / "build_pr_case.py")
            sys.path.insert(0, "/nonexistent/test/path")
        self.assertEqual(sys.path, saved_path)

    def test_standard_modules_stay_registered(self):
        with engine_loader.isolated_imports():
            engine_loader.load_module("call_model", ENGINE_DIR / "call_model.py")
        self.assertIn("http.client", sys.modules)
        self.assertIn("urllib.error", sys.modules)

    def test_replaced_module_is_restored(self):
        with engine_loader.isolated_imports():
            first = engine_loader.load_module("envelope", ENGINE_DIR / "envelope.py")
            with engine_loader.isolated_imports():
                engine_loader.load_module("envelope", ENGINE_DIR / "envelope.py")
            self.assertIs(sys.modules["envelope"], first)

    def test_missing_file_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            with engine_loader.isolated_imports(), self.assertRaises((ImportError, FileNotFoundError)):
                engine_loader.load_module("absent", Path(directory) / "absent.py")


if __name__ == "__main__":
    unittest.main()
