"""Test the Freeman eval extension and the coverage of its case tree.

reviewers/freeman/eval/extra_checks.py validates each expected.json. Every
sub-check needs one positive case and one negative case. A tests-mode
verdict follows the tiers of the expected checks.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PERSONA_DIR = REPO_ROOT / "reviewers" / "freeman"
ENGINE_DIR = REPO_ROOT / "engine"
sys.path.insert(0, str(ENGINE_DIR))

import reviewers  # resolved through the path set above
import run_eval  # resolved through the path set above


def _load_extension():
    spec = importlib.util.spec_from_file_location("freeman_extra_checks", PERSONA_DIR / "eval" / "extra_checks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


extension = _load_extension()


def _expected(**overrides) -> dict:
    expected = {
        "mode": "PR",
        "expected_verdict": "BLOCK",
        "expected_classes": ["T1.2"],
        "expected_checks": ["T1.2"],
        "covers": ["T1.2", "T1.1a"],
        "expect_json": True,
        "notes": "A test body holds no assertion.",
    }
    expected.update(overrides)
    return expected


class ExpectedRuleTest(unittest.TestCase):
    """validate_expected refuses inconsistent case metadata."""

    def test_valid_case_passes(self):
        self.assertEqual(extension.validate_expected("tests", _expected()), [])

    def test_unknown_check_rejected(self):
        problems = extension.validate_expected("tests", _expected(covers=["T1.2", "T9.9z"]))
        self.assertTrue(any("T9.9z" in item for item in problems), problems)

    def test_checks_stay_within_covers(self):
        problems = extension.validate_expected("tests", _expected(covers=["T1.1a"]))
        self.assertTrue(any("covers" in item for item in problems), problems)

    def test_classes_match_expected_checks(self):
        problems = extension.validate_expected("tests", _expected(expected_classes=["T1.1"]))
        self.assertTrue(any("expected_classes" in item for item in problems), problems)

    def test_empty_notes_rejected(self):
        problems = extension.validate_expected("tests", _expected(notes=" "))
        self.assertTrue(any("notes" in item for item in problems), problems)

    def test_unknown_persona_route_rejected(self):
        problems = extension.validate_expected("tests", _expected(out_of_scope=["nobody"]))
        self.assertTrue(any("out_of_scope" in item for item in problems), problems)


class VerdictRuleTest(unittest.TestCase):
    """A tests-mode verdict follows the tiers of the expected checks."""

    def test_blocking_check_requires_block(self):
        problems = extension.validate_expected("tests", _expected(expected_verdict="APPROVE"))
        self.assertTrue(any("BLOCK" in item for item in problems), problems)

    def test_escalate_alone_requires_needs_human(self):
        expected = _expected(
            expected_verdict="BLOCK", expected_classes=["T1.3"], expected_checks=["T1.3b"], covers=["T1.3b"]
        )
        problems = extension.validate_expected("tests", expected)
        self.assertTrue(any("NEEDS-HUMAN" in item for item in problems), problems)

    def test_graded_block_names_high_checks(self):
        expected = _expected(expected_classes=["T6.1"], expected_checks=["T6.1a"], covers=["T6.1a"])
        problems = extension.validate_expected("tests", expected)
        self.assertTrue(any("high_checks" in item for item in problems), problems)
        expected["high_checks"] = ["T6.1a"]
        self.assertEqual(extension.validate_expected("tests", expected), [])

    def test_capped_check_cannot_block(self):
        expected = _expected(
            expected_classes=["T7.6"], expected_checks=["T7.6b"], covers=["T7.6b"], high_checks=["T7.6b"]
        )
        problems = extension.validate_expected("tests", expected)
        self.assertTrue(any("cap" in item for item in problems), problems)

    def test_advisory_needs_include_option(self):
        expected = _expected(
            expected_verdict="APPROVE", expected_classes=["T7.2"], expected_checks=["T7.2b"], covers=["T7.2b"]
        )
        problems = extension.validate_expected("tests", expected)
        self.assertTrue(any("include_advisory" in item for item in problems), problems)
        expected["options"] = {"include_advisory": True}
        self.assertEqual(extension.validate_expected("tests", expected), [])


class CaseFileRuleTest(unittest.TestCase):
    """Each mode requires its input file shape."""

    def _case(self, mode: str, files: list[str]) -> dict:
        return {"mode": mode, "files": files, "expected": _expected()}

    def test_tests_mode_requires_diff(self):
        self.assertEqual(extension.validate_case(self._case("tests", ["diff.patch"])), [])
        self.assertNotEqual(extension.validate_case(self._case("tests", ["input.py"])), [])

    def test_triage_mode_requires_log(self):
        self.assertEqual(extension.validate_case(self._case("triage", ["log.txt", "input.py"])), [])
        self.assertNotEqual(extension.validate_case(self._case("triage", ["input.py"])), [])

    def test_local_mode_requires_input(self):
        self.assertEqual(extension.validate_case(self._case("file", ["input.py"])), [])
        self.assertNotEqual(extension.validate_case(self._case("file", ["notes.txt"])), [])


class CoverageTest(unittest.TestCase):
    """The committed case tree covers every sub-check both ways."""

    @classmethod
    def setUpClass(cls):
        persona_dir, manifest = reviewers.load_persona(REPO_ROOT, "freeman")
        cls.cases, cls.findings = run_eval.collect_cases(persona_dir, manifest, extension=extension)

    def test_case_tree_is_valid(self):
        self.assertEqual(self.findings, [])

    def test_every_check_has_positive_case(self):
        positive = {check for case in self.cases for check in case["expected"]["expected_checks"]}
        self.assertEqual(sorted(set(extension.KNOWN_CHECKS) - positive), [])

    def test_every_check_has_negative_case(self):
        negative = {
            check
            for case in self.cases
            for check in case["expected"]["covers"]
            if check not in case["expected"]["expected_checks"]
        }
        self.assertEqual(sorted(set(extension.KNOWN_CHECKS) - negative), [])

    def test_every_local_mode_has_case(self):
        modes = {case["mode"] for case in self.cases}
        self.assertEqual(sorted({"tests", "file", "piece", "wholesale", "contract", "triage"} - modes), [])

    def test_clean_case_approves_nothing(self):
        clean = [case for case in self.cases if case["mode"] == "tests" and not case["expected"]["expected_checks"]]
        self.assertTrue(clean)
        for case in clean:
            with self.subTest(case=case["name"]):
                self.assertEqual(case["expected"]["expected_verdict"], "APPROVE")


if __name__ == "__main__":
    unittest.main()
