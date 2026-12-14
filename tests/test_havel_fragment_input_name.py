"""Test that havel eval cases accept the fragment input name input.py.txt.

Fragment fixtures cannot compile as Python. The Pi broker pin compiles every
.py file in the committed tree, so fragment fixtures carry a .txt suffix.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "engine"
EXTENSION_PATH = REPO_ROOT / "reviewers" / "havel" / "eval" / "extra_checks.py"
FRAGMENT_NAME = "input.py.txt"
PIECE_CASES = REPO_ROOT / "reviewers" / "havel" / "eval" / "cases" / "piece"


def load_extension():
    """Return the havel eval extension loaded from its file."""
    if str(ENGINE_DIR) not in sys.path:
        sys.path.insert(0, str(ENGINE_DIR))
    spec = importlib.util.spec_from_file_location("havel_extra_checks_fragment", EXTENSION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FragmentInputNameTest(unittest.TestCase):
    """validate_case accepts a Python fragment stored as input.py.txt."""

    def test_fragment_input_accepted(self):
        extension = load_extension()
        self.assertEqual(extension.validate_case({"files": [FRAGMENT_NAME]}), [])

    def test_piece_cases_hold_no_py(self):
        python_inputs = sorted(path.relative_to(REPO_ROOT).as_posix()
                               for path in PIECE_CASES.glob("*/input.py"))
        self.assertEqual(python_inputs, [])


if __name__ == "__main__":
    unittest.main()
