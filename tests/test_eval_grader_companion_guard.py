"""Test the findings guard in the Freeman and Adorno eval graders.

engine/run_eval.py json_companion rejects a companion without a findings
list today. Each grader still checks the list itself, so a contract change
in json_companion fails the grade instead of raising. The tests replace only
json_companion. The graders run unchanged.
"""

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "engine"
PAYLOADS_WITHOUT_LIST = ({"verdict": "BLOCK"}, {"verdict": "BLOCK", "findings": None}, {"findings": "x"})


def _load(persona: str):
    if str(ENGINE_DIR) not in sys.path:
        sys.path.insert(0, str(ENGINE_DIR))
    path = REPO_ROOT / "reviewers" / persona / "eval" / "extra_checks.py"
    spec = importlib.util.spec_from_file_location(f"{persona}_extra_checks_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


freeman = _load("freeman")
adorno = _load("adorno")


def _freeman_case() -> dict:
    expected = {
        "expected_checks": ["T1.2"],
        "covers": ["T1.2"],
        "expected_classes": ["T1.2"],
        "high_checks": ["T1.2"],
        "expect_json": True,
        "notes": "n",
    }
    return {"name": "c", "mode": "tests", "expected": expected}


def _adorno_case() -> dict:
    return {"name": "c", "mode": "file", "expected": {"expected_classes": ["2.1"], "notes": "n"}}


class FreemanGuardTest(unittest.TestCase):
    """The Freeman grader fails its check grade on a payload without a findings list."""

    def test_freeman_missing_list_fails(self):
        for payload in PAYLOADS_WITHOUT_LIST:
            with self.subTest(payload=payload):
                with patch.object(freeman, "json_companion", return_value=(payload, "parsed")):
                    grades = {label: passed for label, passed, _detail in freeman.grade_response(_freeman_case(), "")}
                self.assertIs(grades["freeman checks"], False)


class AdornoGuardTest(unittest.TestCase):
    """The Adorno grader fails its class grade on a payload without a findings list."""

    def test_adorno_missing_list_fails(self):
        for payload in PAYLOADS_WITHOUT_LIST:
            with self.subTest(payload=payload):
                with patch.object(adorno, "json_companion", return_value=(payload, "parsed")):
                    grades = adorno.grade_response(_adorno_case(), "")
                self.assertEqual([(label, passed) for label, passed, _detail in grades], [("adorno classes", False)])


if __name__ == "__main__":
    unittest.main()
