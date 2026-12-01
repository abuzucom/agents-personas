"""Test the live reply grading in reviewers/freeman/eval/extra_checks.py.

engine/run_eval.py grades only the verdict token and the VERDICT_JSON syntax.
The Freeman extension adds the reported check IDs, the HIGH checks, the
Out of scope routes, and the AUDIT.md finding rules. build_model_input puts
the case options in TRUSTED_CONTEXT.options, the field the CI envelope uses.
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
    spec = importlib.util.spec_from_file_location("freeman_extra_checks_grading", EXTENSION_PATH)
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
    return {
        "name": "c",
        "mode": "tests",
        "prompt_mode": "PR",
        "expected": expected,
        "context": "",
        "hook_context": "",
        "case_text": "diff --git a/t.py b/t.py\n",
        "files": ["diff.patch"],
    }


def _finding(check: str = "T1.2", severity: str = "HIGH", **changes) -> dict:
    finding = {
        "severity": severity,
        "class": extension.class_of(check),
        "check": check,
        "file": "tests/test_fees.py",
        "line": 12,
        "title": "Test body holds no assertion",
        "consequence": "A wrong late fee passes the suite.",
    }
    finding.update(changes)
    return finding


def _reply(findings: list | None = None, routes: tuple = ()) -> str:
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": [_finding()] if findings is None else findings}
    route_lines = "".join(f"Out of scope: {route} - production defect\n" for route in routes)
    return f"Findings.\n{route_lines}VERDICT: BLOCK\nVERDICT_JSON: {json.dumps(payload)}\n"


def _grades(response: str, **changes) -> dict:
    return {label: (passed, detail) for label, passed, detail in extension.grade_response(_case(**changes), response)}


class ChecksGradeTest(unittest.TestCase):
    """The reported check IDs must equal expected_checks."""

    def test_matching_reply_passes_every_grade(self):
        grades = _grades(_reply())
        self.assertTrue(grades)
        for label, (passed, detail) in grades.items():
            with self.subTest(label=label):
                self.assertTrue(passed, detail)

    def test_wrong_check_id_fails(self):
        passed, detail = _grades(_reply([_finding("T1.4d")]))["freeman checks"]
        self.assertFalse(passed)
        self.assertIn("T1.2", detail)
        self.assertIn("T1.4d", detail)

    def test_missing_finding_fails(self):
        passed, _detail = _grades(_reply([]))["freeman checks"]
        self.assertFalse(passed)

    def test_unparsed_companion_fails(self):
        passed, _detail = _grades("VERDICT: BLOCK\nVERDICT_JSON: {broken\n")["freeman checks"]
        self.assertFalse(passed)

    def test_no_json_case_skips_checks(self):
        self.assertNotIn("freeman checks", _grades("VERDICT: BLOCK\n", expect_json=False))


class HighChecksGradeTest(unittest.TestCase):
    """Every high_checks entry needs a HIGH finding with that check."""

    def test_medium_high_check_fails(self):
        passed, detail = _grades(_reply([_finding(severity="MEDIUM")]))["freeman high checks"]
        self.assertFalse(passed)
        self.assertIn("T1.2", detail)

    def test_no_high_checks_skips(self):
        self.assertNotIn("freeman high checks", _grades(_reply(), high_checks=[]))


class RouteGradeTest(unittest.TestCase):
    """Each out_of_scope persona needs its own Out of scope line."""

    def test_named_route_passes(self):
        passed, detail = _grades(_reply(routes=("euler",)), out_of_scope=["euler"])["freeman routes"]
        self.assertTrue(passed, detail)

    def test_missing_route_fails(self):
        passed, detail = _grades(_reply(), out_of_scope=["euler"])["freeman routes"]
        self.assertFalse(passed)
        self.assertIn("euler", detail)

    def test_route_in_prose_fails(self):
        response = _reply().replace("Findings.", "Findings. Route this to euler.")
        passed, _detail = _grades(response, out_of_scope=["euler"])["freeman routes"]
        self.assertFalse(passed)


class FindingRulesGradeTest(unittest.TestCase):
    """The AUDIT.md finding rules apply with the case options as trusted context."""

    def test_missing_consequence_fails(self):
        passed, detail = _grades(_reply([_finding(consequence="")]))["freeman finding rules"]
        self.assertFalse(passed)
        self.assertIn("consequence", detail)

    def test_advisory_without_option_fails(self):
        tiers = extension.CLASS_TIERS
        advisory = [check for check in extension.KNOWN_CHECKS if tiers.get(extension.class_of(check)) == "Advisory"]
        self.assertTrue(advisory)
        finding = _finding(advisory[0], severity="LOW")
        changes = {"expected_checks": [advisory[0]], "covers": [advisory[0]], "high_checks": []}
        blocked = _grades(_reply([finding]), **changes)["freeman finding rules"]
        allowed = _grades(_reply([finding]), options={"include_advisory": True}, **changes)["freeman finding rules"]
        self.assertFalse(blocked[0])
        self.assertTrue(allowed[0], allowed[1])


class ModelInputTest(unittest.TestCase):
    """build_model_input carries the case options in TRUSTED_CONTEXT.options."""

    def test_options_reach_trusted_context(self):
        envelope = json.loads(extension.build_model_input(_case(options={"include_advisory": True}), "prompt"))
        self.assertEqual(envelope["TRUSTED_CONTEXT"], {"options": {"include_advisory": True}})
        self.assertIn("REVIEW_TARGET", envelope)

    def test_absent_options_default_false(self):
        envelope = json.loads(extension.build_model_input(_case(), "prompt"))
        self.assertEqual(envelope["TRUSTED_CONTEXT"], {"options": {"include_advisory": False}})


if __name__ == "__main__":
    unittest.main()
