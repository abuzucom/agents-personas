"""Test replies, hook output, and manifest text that the checkers read but cannot use.

Each sample must end in a stated problem or a result. None may raise an
exception that the caller does not handle.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import engine_loader
from tests import test_engine_run_review as fixture

REPO_ROOT = Path(__file__).resolve().parent.parent
REVIEWERS = REPO_ROOT / "reviewers"

with engine_loader.isolated_imports():
    validator = engine_loader.load_module("check_review_response", REPO_ROOT / "engine" / "check_review_response.py")
    review_output = engine_loader.load_module("edge_review_output", REPO_ROOT / "engine" / "review_output.py")
    build_bundle = engine_loader.load_module("edge_build_bundle", REPO_ROOT / "engine" / "build_bundle.py")
    foucault_eval = engine_loader.load_module("edge_foucault_eval", REVIEWERS / "foucault" / "eval" / "extra_checks.py")
    euler_report = engine_loader.load_module("edge_euler_report", REVIEWERS / "euler" / "scripts" / "review_report.py")
    euler_eval = engine_loader.load_module("edge_euler_eval", REVIEWERS / "euler" / "eval" / "extra_checks.py")
with engine_loader.isolated_imports():
    time_report = engine_loader.load_module("edge_time_report", REVIEWERS / "generay" / "scripts" / "time_report.py")
    time_reply = engine_loader.load_module("edge_time_reply", REVIEWERS / "generay" / "scripts" / "time_reply.py")
    generay_eval = engine_loader.load_module("edge_generay_eval", REVIEWERS / "generay" / "eval" / "extra_checks.py")
    registry = engine_loader.load_module(
        "edge_validate_registry", REVIEWERS / "generay" / "scripts" / "validate_registry.py"
    )
with engine_loader.isolated_imports():
    freeman = engine_loader.load_module(
        "edge_freeman_prescan", REVIEWERS / "freeman" / "scripts" / "freeman_prescan.py"
    )
    freeman_reply = engine_loader.load_module(
        "edge_freeman_reply", REVIEWERS / "freeman" / "scripts" / "freeman_reply.py"
    )

CPU_BUDGET_SECONDS = 1.0
# Python refuses integer text above 4300 digits.
OVERSIZED_DIGITS = "9" * 5000
NESTING_DEPTHS = (900, 5_000, 100_000)
NESTED_FUNCTIONS = 40
MAX_TREE_WALKS = 3
MAX_PROBLEM_CHARS = 300


def _payload_line(value: str) -> str:
    return 'VERDICT_JSON: {"mode": "PR", "verdict": "APPROVE", "findings": [' + value + "]}"


def _unreadable_replies() -> list[str]:
    values = [OVERSIZED_DIGITS, *("[" * depth + "]" * depth for depth in NESTING_DEPTHS)]
    return [f"Mode: PR\nVERDICT: APPROVE\n{_payload_line(value)}\n" for value in values]


class EngineReplyTest(unittest.TestCase):
    """The engine turns unreadable VERDICT_JSON into a reply problem."""

    def test_unreadable_json_fails_validation(self):
        for reply in _unreadable_replies():
            with self.subTest(size=len(reply)), self.assertRaises(validator.ResponseError):
                validator.validate_response(reply, "PR")

    def test_unreadable_json_survives_removal(self):
        for reply in _unreadable_replies():
            with self.subTest(size=len(reply)):
                self.assertEqual(validator.remove_repeated_findings_counted(reply).response, reply)
                self.assertEqual(validator.remove_dismissed_findings(reply), reply)

    def test_oversized_json_has_no_findings(self):
        self.assertIsNone(validator.verdict_json_findings([_payload_line(OVERSIZED_DIGITS)]))

    def test_dismissal_scan_stays_linear(self):
        line = "Why it matters: " + "it is " * 30_000
        started = time.process_time()
        self.assertEqual(validator.self_dismissal_lines([line]), [])
        self.assertLess(time.process_time() - started, CPU_BUDGET_SECONDS)

    def test_dismissal_forms_keep_meaning(self):
        samples = {
            "this is not a defect": True,
            "It's rather a style point than a finding": True,
            "the path, which was not a security vulnerability": True,
            "this is fine; that is not a violation": True,
            "this is slow. The token is not a defect": False,
            "the handler treats it as not a violation": False,
            "this is not a violation of the policy": False,
            "this is not a violation of any rule": True,
        }
        for text, dismissed in samples.items():
            with self.subTest(text=text):
                found = validator.self_dismissal_lines([f"  Why it matters: {text}"])
                self.assertEqual(found, [1] if dismissed else [])


class EngineRunTest(unittest.TestCase):
    """An unreadable reply gets its retry, and odd hook output ends in a stated error."""

    tearDown = fixture.RunReviewTest.tearDown
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def setUp(self):
        # Hosts without bubblewrap fall back to the plain child. CI sets 1 and keeps the sandbox required.
        if "PERSONAS_REQUIRE_SANDBOX" not in os.environ:
            os.environ["PERSONAS_REQUIRE_SANDBOX"] = "0"
            self.addCleanup(os.environ.pop, "PERSONAS_REQUIRE_SANDBOX", None)
        fixture.RunReviewTest.setUp(self)

    def test_unreadable_reply_gets_retry(self):
        self.script(_unreadable_replies()[0], fixture._reply("APPROVE"))
        self.assertEqual(fixture.run_review.run_mode(self.options())["verdict"], "APPROVE")
        self.assertEqual(len(self.prompts()), 2)

    def test_odd_hook_output_named(self):
        persona_dir = self.root / "reviewers" / "euler"
        for output in ("[1]", "{}", "null", "not json", "[" * 100_000):
            source = f"import os, sys\nsys.stdout.write({output!r})\nsys.stdout.flush()\nos._exit(0)\n"
            (persona_dir / "review_hooks.py").write_text(source, encoding="utf-8")
            with self.subTest(output=output[:10]), self.assertRaises(fixture.run_review.ReviewError) as caught:
                fixture.run_review.call_hook(persona_dir, "forced_verdict", [{}])
            self.assertIn("forced_verdict", str(caught.exception))


class RenderInputTest(unittest.TestCase):
    """The result renderer reports a malformed result.json and exits with 1."""

    def test_malformed_result_exits_cleanly(self):
        finding = {"file": ["a.py"], "line": 1}
        listed = {
            "persona": "p",
            "mode": "m",
            "verdict": "APPROVE",
            "chunks": 1,
            "head_sha": "a",
            "findings": [finding],
        }
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "result.json"
            for document in ([], "text", listed):
                source.write_text(json.dumps(document), encoding="utf-8")
                arguments = [str(source), "--fail-on-block", "true", "--out", str(Path(directory) / "out.json")]
                stderr = io.StringIO()
                with self.subTest(document=type(document).__name__), contextlib.redirect_stderr(stderr):
                    self.assertEqual(review_output.main(arguments), 1)
                self.assertIn("cannot render review output", stderr.getvalue())


class BundlePathTest(unittest.TestCase):
    """The bundle builder sorts any file name and refuses an absolute glob."""

    def test_superscript_digit_sorts(self):
        names = ["1\u00b22.md", "10.md", "2.md"]
        ordered = sorted((Path(name) for name in names), key=build_bundle._sort_key)
        self.assertEqual([path.name for path in ordered], ["1\u00b22.md", "2.md", "10.md"])

    def test_absolute_glob_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            pattern = Path(directory).resolve().as_posix() + "/*.md"
            with self.assertRaises(build_bundle.BundleError):
                build_bundle.resolve_sources(Path(directory), [pattern])


class PersonaReportTest(unittest.TestCase):
    """The persona report parsers state a problem and split lines as the engine does."""

    def test_unreadable_payload_states_problem(self):
        for module in (euler_report, time_report):
            for reply in _unreadable_replies():
                with self.subTest(module=module.__name__, size=len(reply)):
                    report = module.parse_report(reply)
                    self.assertTrue(report.payload is None or report.json_error is None)

    def test_line_separator_stays_inside(self):
        payload = '{"note": "a\u2028VERDICT_JSON: [", "verdict": "APPROVE"}'
        for module in (euler_report, time_report):
            with self.subTest(module=module.__name__):
                report = module.parse_report(f"VERDICT: APPROVE\nVERDICT_JSON: {payload}\n")
                self.assertEqual((report.json_error, report.token), (None, "APPROVE"))

    def test_blank_lines_stay_linear(self):
        started = time.process_time()
        self.assertFalse(euler_report.contains_process_narration("\n" * 40_000 + "x"))
        self.assertLess(time.process_time() - started, CPU_BUDGET_SECONDS)

    def test_opener_after_blank_found(self):
        self.assertTrue(euler_report.contains_process_narration("Scope: a\n\nwait, this fails"))

    def test_long_reply_values_cut(self):
        long_text = "x" * 5000
        context = time_reply.ReviewContext("PR", {"a.py"}, set(), [])
        item = {"check": long_text, "file": long_text, "line": 1}
        problems = time_reply.finding_problems(item, context, {})
        report = time_report.ParsedReport("VERDICT", "APPROVE", "APPROVE", 1, {}, None)
        problems += time_reply.payload_problems({"mode": long_text, "verdict": long_text}, report, context)
        problems += freeman_reply.finding_problems(1, {"check": long_text}, True, False)
        problems += freeman_reply.finding_problems(1, {"check": "T1.1a", "class": long_text}, True, False)
        self.assertGreater(len(problems), 5)
        self.assertLess(max(map(len, problems)), MAX_PROBLEM_CHARS)


class FreemanScanTest(unittest.TestCase):
    """The test scan walks a tree once, and a dotfile reaches no test."""

    def test_nested_tests_share_walk(self):
        lines = ["    " * depth + f"def test_{depth}():" for depth in range(NESTED_FUNCTIONS)]
        source = "\n".join([*lines, "    " * NESTED_FUNCTIONS + "assert value == 1"])
        tree = freeman.ast.parse(source)
        added = set(range(1, NESTED_FUNCTIONS + 2))
        with mock.patch.object(freeman.ast, "walk", wraps=freeman.ast.walk) as walk:
            self.assertEqual(freeman.scan_python_tests(tree, added), [])
        self.assertLessEqual(walk.call_count, MAX_TREE_WALKS)

    def test_nested_assertions_reach_outer(self):
        source = (
            "def test_outer():\n    def test_inner():\n        assert value\n\n"
            "def test_empty():\n    run()\n\n"
            "def test_mixed():\n    self.assertTrue(a)\n    def test_deep():\n        assert a == 1\n"
        )
        found = freeman.scan_python_tests(freeman.ast.parse(source), set(range(1, 12)))
        self.assertEqual(sorted((line, check) for line, check, _ in found), [(1, "T1.1a"), (2, "T1.1a"), (5, "T1.2")])

    def test_dotfile_reaches_no_test(self):
        tests = {"tests/a.test.js": "import x from '../../lib/';\nimport y from '../.hidden';\n"}
        self.assertEqual(freeman.index_source_file(".eslintrc.js", "", tests)[0]["tests"], [])


class EvalGraderTest(unittest.TestCase):
    """The eval graders fail a malformed reply or case and never raise."""

    def test_listed_mode_fails_shape(self):
        reply = 'VERDICT_JSON: {"mode": ["PR"], "verdict": "BLOCK", "findings": []}'
        self.assertFalse(foucault_eval._json_shape_grade(reply)[1])

    def test_malformed_classes_reported(self):
        for classes in ([["M1"]], [{"id": "M1"}], "M1", 5):
            with self.subTest(classes=classes):
                expected = {"expected_classes": classes, "expect_json": True, "notes": "n"}
                self.assertEqual(len(euler_eval.validate_expected("file", expected)), 1)

    def test_malformed_findings_fail_grade(self):
        case = {"expected": {"expected_checks": ["C9.1"]}}
        for findings in (5, "text", [{"check": []}], [7]):
            with self.subTest(findings=findings):
                reply = f"RISK: HIGH\nVERDICT_JSON: {json.dumps({'findings': findings})}\n"
                grades = generay_eval.grade_response(case, reply)
                self.assertEqual([passed for _label, passed, _detail in grades], [False])


class RegistryInputTest(unittest.TestCase):
    """validate_registry names an unusable schema or file and returns its status."""

    def run_main(self, schema: str, data: str) -> tuple[int, str]:
        """Return the exit status and the error output for one schema and registry text."""
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("schema.json", "data.json")]
            for path, text in zip(paths, (schema, data), strict=True):
                path.write_text(text, encoding="utf-8")
            argv = ["validate_registry.py", "--schema", str(paths[0]), "--registry", str(paths[1])]
            stderr = io.StringIO()
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr):
                return registry.main(), stderr.getvalue()

    def test_unusable_schema_returns_status(self):
        for schema in ({"type": "null"}, {"type": ["string"]}, {"$ref": 5}, {"$ref": "#/$defs/none"}):
            with self.subTest(schema=schema):
                status, text = self.run_main(json.dumps(schema), "{}")
                self.assertEqual(status, registry.EXIT_UNSUPPORTED_SCHEMA)
                self.assertIn("error:", text)

    def test_broken_file_returns_status(self):
        for schema, data in (("{", "{}"), ("{}", "{")):
            with self.subTest(schema=schema):
                status, text = self.run_main(schema, data)
                self.assertEqual(status, registry.EXIT_UNSUPPORTED_SCHEMA)
                self.assertIn("error:", text)


if __name__ == "__main__":
    unittest.main()
