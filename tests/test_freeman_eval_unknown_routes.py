"""Test that the Freeman route grade rejects a route to an unknown persona.

A route names one of the known personas in extra_checks.ROUTES. A known
extra route passes. An unknown token fails the grade, also when the case
expects no route.
"""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "engine"
EXTENSION_PATH = REPO_ROOT / "reviewers" / "freeman" / "eval" / "extra_checks.py"


def _load():
    if str(ENGINE_DIR) not in sys.path:
        sys.path.insert(0, str(ENGINE_DIR))
    spec = importlib.util.spec_from_file_location("freeman_extra_checks_unknown_routes", EXTENSION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


extension = _load()


def _case(**changes) -> dict:
    expected = {
        "expected_checks": ["T1.2"],
        "covers": ["T1.2"],
        "expected_classes": ["T1.2"],
        "high_checks": [],
        "expect_json": True,
        "notes": "n",
    }
    expected.update(changes)
    return {"name": "c", "mode": "tests", "expected": expected}


def _reply(*route_lines: str) -> str:
    finding = {
        "severity": "MEDIUM",
        "class": "T1.2",
        "check": "T1.2",
        "file": "tests/test_fees.py",
        "line": 12,
        "title": "Test body holds no assertion",
        "consequence": "A wrong late fee passes the suite.",
    }
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": [finding]}
    routes = "".join(f"{line}\n" for line in route_lines)
    return f"Findings.\n{routes}VERDICT: BLOCK\nVERDICT_JSON: {json.dumps(payload)}\n"


def _route_grade(response: str, **changes) -> tuple[bool, str] | None:
    for label, passed, detail in extension.grade_response(_case(**changes), response):
        if label == "freeman routes":
            return passed, detail
    return None


class UnknownRouteTest(unittest.TestCase):
    """An unknown route token fails the route grade."""

    def test_unknown_route_fails(self):
        response = _reply("Out of scope: euler - quality defect", "Out of scope: not-a-persona - x")
        passed, detail = _route_grade(response, out_of_scope=["euler"])
        self.assertFalse(passed)
        self.assertIn("not-a-persona", detail)

    def test_unknown_route_without_expectation(self):
        passed, detail = _route_grade(_reply("Out of scope: nobody - x"))
        self.assertFalse(passed)
        self.assertIn("nobody", detail)

    def test_known_extra_route_passes(self):
        response = _reply("Out of scope: euler - quality defect", "Out of scope: havel - privacy defect")
        passed, detail = _route_grade(response, out_of_scope=["euler"])
        self.assertTrue(passed, detail)

    def test_no_routes_skip_grade(self):
        self.assertIsNone(_route_grade(_reply()))


if __name__ == "__main__":
    unittest.main()
