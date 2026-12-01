"""Test malformed check values and exact route parsing in the Freeman grader.

A model reply is untrusted. A non-string check value fails the grade and
never raises. Each `Out of scope:` line names exactly one persona token.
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
    spec = importlib.util.spec_from_file_location("freeman_extra_checks_routes", EXTENSION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


extension = _load()


def _case(**changes) -> dict:
    expected = {
        "mode": "Tests",
        "expected_verdict": "BLOCK",
        "expected_classes": ["T1.2"],
        "expected_checks": ["T1.2"],
        "covers": ["T1.2"],
        "high_checks": ["T1.2"],
        "expect_json": True,
        "notes": "n",
    }
    expected.update(changes)
    return {"name": "c", "mode": "tests", "prompt_mode": "PR", "expected": expected, "files": ["diff.patch"]}


def _finding(**changes) -> dict:
    finding = {
        "severity": "HIGH",
        "class": "T1.2",
        "check": "T1.2",
        "file": "tests/test_fees.py",
        "line": 12,
        "title": "Test body holds no assertion",
        "consequence": "A wrong late fee passes the suite.",
    }
    finding.update(changes)
    return finding


def _reply(findings: list, route_lines: tuple = ()) -> str:
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": findings}
    routes = "".join(f"{line}\n" for line in route_lines)
    return f"Findings.\n{routes}VERDICT: BLOCK\nVERDICT_JSON: {json.dumps(payload)}\n"


def _grades(response: str, **changes) -> dict:
    return {label: (passed, detail) for label, passed, detail in extension.grade_response(_case(**changes), response)}


class MalformedCheckTest(unittest.TestCase):
    """A non-string check value fails the check grades without an exception."""

    def test_unhashable_check_fails_grade(self):
        for value in ([], {}, ["T1.2"]):
            with self.subTest(value=value):
                grades = _grades(_reply([_finding(check=value)]))
                self.assertFalse(grades["freeman checks"][0])
                self.assertIn("string check", grades["freeman checks"][1])
                self.assertFalse(grades["freeman high checks"][0])

    def test_numeric_check_fails_grade(self):
        grades = _grades(_reply([_finding(check=12)]))
        self.assertFalse(grades["freeman checks"][0])


class ExactRouteTest(unittest.TestCase):
    """A route counts only when one line names exactly that persona."""

    def test_exact_route_passes(self):
        response = _reply([_finding()], ("Out of scope: euler - production defect",))
        passed, detail = _grades(response, out_of_scope=["euler"])["freeman routes"]
        self.assertTrue(passed, detail)

    def test_prefixed_persona_fails(self):
        response = _reply([_finding()], ("Out of scope: euler-not-a-persona - x",))
        passed, _detail = _grades(response, out_of_scope=["euler"])["freeman routes"]
        self.assertFalse(passed)

    def test_shared_line_fails_both(self):
        response = _reply([_finding()], ("Out of scope: euler and foucault - x",))
        passed, detail = _grades(response, out_of_scope=["euler", "foucault"])["freeman routes"]
        self.assertFalse(passed)
        self.assertIn("foucault", detail)

    def test_separate_lines_pass(self):
        lines = ("Out of scope: euler - quality defect", "Out of scope: Foucault - security defect")
        passed, detail = _grades(_reply([_finding()], lines), out_of_scope=["euler", "foucault"])["freeman routes"]
        self.assertTrue(passed, detail)


if __name__ == "__main__":
    unittest.main()
