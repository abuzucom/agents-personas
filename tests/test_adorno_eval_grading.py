"""Test the live reply grading in reviewers/adorno/eval/extra_checks.py.

engine/run_eval.py grades only the verdict token and the VERDICT_JSON syntax.
The Adorno extension adds the reported finding classes against
expected_classes.
"""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "engine"
EXTENSION_PATH = REPO_ROOT / "reviewers" / "adorno" / "eval" / "extra_checks.py"


def _load():
    if str(ENGINE_DIR) not in sys.path:
        sys.path.insert(0, str(ENGINE_DIR))
    spec = importlib.util.spec_from_file_location("adorno_extra_checks_grading", EXTENSION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


extension = _load()


def _case(**changes) -> dict:
    expected = {"mode": "File", "expected_verdict": "RISK: HIGH", "expected_classes": ["2.1"], "notes": "n"}
    expected.update(changes)
    return {"name": "c", "mode": "file", "prompt_mode": "File", "expected": expected, "files": ["input.tsx"]}


def _reply(classes: list) -> str:
    findings = [{"severity": "HIGH", "class": item, "file": "a.tsx", "line": 1, "title": "t"} for item in classes]
    payload = {"mode": "File", "verdict": "HIGH", "findings": findings}
    return f"Findings.\nRISK: HIGH - unlabeled control\nVERDICT_JSON: {json.dumps(payload)}\n"


def _grade(response: str, **changes) -> tuple[bool, str]:
    grades = {label: (passed, detail) for label, passed, detail in extension.grade_response(_case(**changes), response)}
    return grades["adorno classes"]


class ClassesGradeTest(unittest.TestCase):
    """The reported finding classes must equal expected_classes."""

    def test_matching_classes_pass(self):
        passed, detail = _grade(_reply(["2.1"]))
        self.assertTrue(passed, detail)

    def test_wrong_class_fails(self):
        passed, detail = _grade(_reply(["2.4"]))
        self.assertFalse(passed)
        self.assertIn("2.1", detail)
        self.assertIn("2.4", detail)

    def test_clean_case_rejects_findings(self):
        passed, _detail = _grade(_reply(["2.1"]), expected_classes=[])
        self.assertFalse(passed)

    def test_clean_case_accepts_empty(self):
        passed, detail = _grade(_reply([]), expected_classes=[])
        self.assertTrue(passed, detail)

    def test_unparsed_companion_fails(self):
        passed, _detail = _grade("RISK: HIGH - x\nVERDICT_JSON: [1]\n")
        self.assertFalse(passed)

    def test_classless_finding_fails(self):
        payload = {"mode": "File", "verdict": "HIGH", "findings": [{"severity": "HIGH"}]}
        passed, _detail = _grade(f"RISK: HIGH - x\nVERDICT_JSON: {json.dumps(payload)}\n")
        self.assertFalse(passed)


if __name__ == "__main__":
    unittest.main()
