"""Test that the Freeman test index credits a test only to the symbols it names.

A module import alone covers no symbol. A test of one function must not
hide a missing test of another function in the same module.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "reviewers" / "freeman" / "scripts"
SOURCE_PATH = "billing/fees.py"
SOURCE_TEXT = "def late_fee(days):\n    return days * 2\n\ndef fee_total(items):\n    return sum(items)\n"


def _load_prescan():
    sys.path.insert(0, str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location("freeman_prescan_attribution", SCRIPTS_DIR / "freeman_prescan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prescan = _load_prescan()


def _index(tests: dict[str, str]) -> dict:
    items = prescan.index_source_file(SOURCE_PATH, SOURCE_TEXT, tests)
    return {item["symbol"]: item["tests"] for item in items}


class SymbolAttributionTest(unittest.TestCase):
    """index_source_file links each symbol to the importers that name it."""

    def test_attribution_skips_unnamed_symbol(self):
        tests = {
            "tests/test_fees.py": "from billing import fees\n\ndef test_fee():\n    assert fees.late_fee(1) == 2\n"
        }
        self.assertEqual(_index(tests), {"late_fee": ["tests/test_fees.py"], "fee_total": []})

    def test_attribution_ignores_name_prefix(self):
        tests = {
            "tests/test_fees.py": "import billing.fees\n\ndef test_fee():\n    assert billing.fees.late_fee_v2 is None\n"
        }
        self.assertEqual(_index(tests), {"late_fee": [], "fee_total": []})

    def test_attribution_accepts_source_layout(self):
        tests = {
            "tests/test_fees.py": "from billing.fees import late_fee\n\ndef test_fee():\n    assert late_fee(1) == 2\n"
        }
        items = prescan.index_source_file("src/billing/fees.py", SOURCE_TEXT, tests)
        index = {item["symbol"]: item["tests"] for item in items}
        self.assertEqual(index, {"late_fee": ["tests/test_fees.py"], "fee_total": []})

    def test_attribution_requires_module_import(self):
        tests = {"tests/test_other.py": "def test_other():\n    assert late_fee(1) == 2\n"}
        self.assertEqual(_index(tests), {"late_fee": [], "fee_total": []})


if __name__ == "__main__":
    unittest.main()
