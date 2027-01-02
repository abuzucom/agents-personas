"""Test that one crafted pull request file cannot stop a persona prescan.

A hook timeout or crash ends the review without a verdict. Each sample
holds a file that an author can commit. Pattern tests use a CPU time budget
because a regular expression search exposes no operation count. The other
tests count operations.
"""

import ast
import contextlib
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import engine_loader

REVIEWERS = Path(__file__).resolve().parent.parent / "reviewers"

with engine_loader.isolated_imports():
    freeman = engine_loader.load_module(
        "hostile_freeman_prescan", REVIEWERS / "freeman" / "scripts" / "freeman_prescan.py"
    )
    euler = engine_loader.load_module("hostile_euler_prescan", REVIEWERS / "euler" / "scripts" / "prescan.py")
    generay = engine_loader.load_module(
        "hostile_generay_prescan", REVIEWERS / "generay" / "scripts" / "time_prescan.py"
    )

quality = euler.quality_checks
times = generay.time_checks

# A linear scan needs milliseconds. A quadratic scan of the same line needs
# several seconds.
CPU_BUDGET_SECONDS = 1.0
LONG_RUN = 60_000
# Python refuses to convert integer text above 4300 digits.
OVERSIZED_DIGITS = "9" * 5000
CHAIN_DEPTH = 1000
CALL_COUNT = 50
MAX_TREE_WALKS = 10
MAX_LITERAL_SCANS = 100
MAX_MESSAGE_CHARS = 300


class ScanCase(unittest.TestCase):
    """Base case that writes one file and scans it with one persona checker."""

    def setUp(self) -> None:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name).resolve()
        self.failures: list[str] = []

    def scan(self, checker, names: list[str], name: str, text: str) -> list:
        """Return the findings of the named checks for one file."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            return checker.run_checks(names, [path], self.root, parse_failures=self.failures)

    def assert_fast(self, checker, names: list[str], name: str, text: str) -> None:
        """Assert that one scan stays inside the CPU budget."""
        started = time.process_time()
        self.scan(checker, names, name, text)
        self.assertLess(time.process_time() - started, CPU_BUDGET_SECONDS)


class SlowPatternTest(ScanCase):
    """Each line pattern stays linear on a crafted line."""

    def test_workflow_spaces_stay_linear(self) -> None:
        self.assert_fast(quality, ["unpinned"], ".github/workflows/a.yml", " " * LONG_RUN + "x\n")

    def test_debugger_spaces_stay_linear(self) -> None:
        self.assert_fast(quality, ["debug-leftovers"], "a.js", "debugger" + " " * LONG_RUN + "x\n")

    def test_daemon_line_stays_linear(self) -> None:
        self.assert_fast(times, ["infrastructure"], "a.yml", "ntpd " * LONG_RUN + "\n")

    def test_ceil_line_stays_linear(self) -> None:
        line = "ceil" * 167 + "(" + "day" * 440 + "\n"
        self.assert_fast(times, ["code-patterns"], "a.go", line * 5)


class PatternMatchTest(ScanCase):
    """The linear patterns keep the matches of the patterns they replace."""

    def test_uses_line_forms_match(self) -> None:
        for line in ("uses: a/b@v1", "  - uses: a/b@v1", "-uses: 'a/b@v1'", ' -  uses:  "a/b@v1"'):
            with self.subTest(line=line):
                found = self.scan(quality, ["unpinned"], ".github/workflows/a.yml", line + "\n")
                self.assertEqual([item.message for item in found], ["'a/b@v1' is not pinned to a full SHA"])

    def test_debugger_forms_match(self) -> None:
        samples = {"debugger": 1, "  debugger ; ": 1, "debugger;": 1, "debugger; run();": 0, "debugger x": 0}
        for line, count in samples.items():
            with self.subTest(line=line):
                self.assertEqual(len(self.scan(quality, ["debug-leftovers"], "a.js", line + "\n")), count)

    def test_daemon_flag_forms_match(self) -> None:
        samples = {
            "command: ntpd -4": 1,
            "command: chronyd -n -4 -d": 1,
            "run: ntpd; ntpd -4": 1,
            "command: -4 ntpd": 0,
            "command: ntpd -46": 0,
            "command: xntpd -4": 0,
        }
        for line, count in samples.items():
            with self.subTest(line=line):
                found = self.scan(times, ["infrastructure"], "a.conf", line + "\n")
                self.assertEqual([item.class_id for item in found], ["C27.13"] * count)

    def test_ceil_forms_match(self) -> None:
        samples = {
            "w := math.Ceil(day / 7)": 0,
            "w = math.ceil(day / 7)": 1,
            "w = ceiling( first_day_index/7)": 1,
            "w = ceil(month / 7)": 0,
            "w = ceil(day * 7)": 0,
        }
        for line, count in samples.items():
            with self.subTest(line=line):
                found = self.scan(times, ["code-patterns"], "a.go", line + "\n")
                self.assertEqual([item.class_id for item in found], ["C3.4"] * count)


class RepeatedWorkTest(ScanCase):
    """Each check visits the syntax tree or the line a bounded number of times."""

    def test_resource_calls_share_walk(self) -> None:
        source = "a.acquire()\n" * CALL_COUNT
        with mock.patch.object(ast, "walk", wraps=ast.walk) as walk:
            found = quality.python_ast.check_resource_leaks("a.py", ast.parse(source))
        self.assertEqual(len(found), CALL_COUNT)
        self.assertLessEqual(walk.call_count, MAX_TREE_WALKS)

    def test_release_names_stay_scoped(self) -> None:
        source = (
            "def f():\n    a.acquire()\n    try:\n        run()\n    finally:\n        a.release()\n"
            "def g():\n    a.acquire()\n"
            "def h():\n    locks[0].acquire()\n    try:\n        run()\n    finally:\n        locks[0].release()\n"
        )
        found = self.scan(quality, ["resource-leak"], "a.py", source)
        self.assertEqual([item.line for item in found], [8])

    def test_deferred_release_stays_leak(self) -> None:
        # A finally block that only defines a function or lambda never runs its release call.
        for deferred in ("def late():\n            a.release()", "late = lambda: a.release()"):
            with self.subTest(deferred=deferred):
                source = f"def f():\n    a.acquire()\n    try:\n        run()\n    finally:\n        {deferred}\n"
                found = self.scan(quality, ["resource-leak"], "a.py", source)
                self.assertEqual([(item.line, item.class_id) for item in found], [(2, "Q11")])

    def test_nested_function_release_ignored(self) -> None:
        source = (
            "def f():\n    a.acquire()\n"
            "    def g():\n        try:\n            run()\n        finally:\n            a.release()\n"
        )
        found = self.scan(quality, ["resource-leak"], "a.py", source)
        self.assertEqual([(item.line, item.class_id) for item in found], [(2, "Q11")])

    def test_literal_reaches_statement_directly(self) -> None:
        source = "x = " + "+".join(["2"] * CALL_COUNT) + "\n"
        module = quality.python_ast
        with mock.patch.object(module, "is_constant_assignment", wraps=module.is_constant_assignment) as check:
            module.check_magic_numbers("a.py", ast.parse(source))
        self.assertEqual(check.call_count, CALL_COUNT)
        for call in check.call_args_list:
            node, owners = call.args
            self.assertIsInstance(owners.get(node), ast.stmt)

    def test_literal_starts_share_budget(self) -> None:
        scanner = quality.regex_scan
        with mock.patch.object(scanner, "scan_js_literal", wraps=scanner.scan_js_literal) as scan:
            found = scanner.js_patterns("=/[" * 20_000 + "\n")
        self.assertEqual(found, [(1, None)])
        self.assertLess(scan.call_count, MAX_LITERAL_SCANS)

    def test_next_line_gets_budget(self) -> None:
        text = "=/[" * 20_000 + "\nconst a = /(a+)+/;\n"
        self.assertEqual(quality.regex_scan.js_patterns(text), [(1, None), (2, "(a+)+")])

    def test_inner_finally_counts(self) -> None:
        source = (
            "def f():\n    a.acquire()\n    try:\n        run()\n    finally:\n"
            "        try:\n            log()\n        finally:\n            a.release()\n"
        )
        self.assertEqual(self.scan(quality, ["resource-leak"], "a.py", source), [])

    def test_escaped_newline_ends_literal(self) -> None:
        self.assertEqual(quality.regex_scan.js_patterns("x = /[\\\na/;\n"), [])

    def test_symbols_share_text_scan(self) -> None:
        source = "".join(f"def f{index}():\n    pass\n" for index in range(CALL_COUNT))
        tests = {"tests/test_a.py": "import pkg.a\nassert pkg.a.f3() is None\nassert pkg.a.f30x\n"}
        with mock.patch.object(freeman.re, "search", wraps=freeman.re.search) as search:
            items = freeman.index_source_file("pkg/a.py", source, tests)
        self.assertEqual([item["symbol"] for item in items if item["tests"]], ["f3"])
        self.assertLess(search.call_count, CALL_COUNT)


class CrashInputTest(ScanCase):
    """A crafted value yields a finding or a warning, never an exception."""

    def test_deep_owner_chain_reported(self) -> None:
        chain = "a" + ".b" * CHAIN_DEPTH
        found = self.scan(quality, ["resource-leak"], "a.py", f"{chain}.acquire()\n")
        self.assertEqual([item.class_id for item in found], ["Q11"])
        self.assertIn(quality.python_ast.UNREADABLE_EXPRESSION, found[0].message)
        self.assertEqual(self.failures, [])

    def test_deep_base_and_raise_scanned(self) -> None:
        chain = "a" + ".b" * CHAIN_DEPTH
        source = f"class C({chain}):\n    def f(self):\n        pass\n\ndef g():\n    raise {chain}()\n"
        found = self.scan(quality, ["incomplete-work"], "a.py", source)
        self.assertEqual([(item.line, item.class_id) for item in found], [(2, "M12")])
        self.assertEqual(self.failures, [])

    def test_protocol_forms_stay_exempt(self) -> None:
        for base in ("Protocol", "typing.Protocol", "Protocol[T]"):
            with self.subTest(base=base):
                source = f"class C({base}):\n    def f(self): ...\n"
                self.assertEqual(self.scan(quality, ["incomplete-work"], "a.py", source), [])

    def test_oversized_repeat_scanned(self) -> None:
        source = f'import re\nre.compile("(a{{{OVERSIZED_DIGITS}}})+")\n'
        found = self.scan(quality, ["regex"], "a.py", source)
        self.assertEqual([item.class_id for item in found], ["Q3"])
        self.assertEqual(self.failures, [])

    def test_repeat_bounds_keep_meaning(self) -> None:
        samples = {"{0}": False, "{1}": False, "{01}": False, "{0,1}": False, "{2}": True, "{0,002}": True}
        for text, repeats in samples.items():
            with self.subTest(text=text):
                self.assertEqual(quality.regex_scan.parse_repeat(text, 0), (repeats, False, len(text)))

    def test_oversized_integer_reported(self) -> None:
        found = self.scan(quality, ["magic-number"], "a.py", "f(0x" + "f" * 4000 + ")\n")
        self.assertEqual([item.class_id for item in found], ["M11"])
        self.assertEqual(self.failures, [])

    def test_oversized_json_integer_skipped(self) -> None:
        found = self.scan(quality, ["unpinned"], "package.json", '{"x": ' + OVERSIZED_DIGITS + "}")
        self.assertEqual((found, self.failures), ([], []))

    def test_oversized_toml_integer_isolated(self) -> None:
        big = self.root / "big.toml"
        big.write_text(f"x = {OVERSIZED_DIGITS}\n", encoding="utf-8")
        good = self.root / "good.py"
        good.write_text("A = 1\n", encoding="utf-8")
        for checker in (quality, times):
            with self.subTest(checker=checker.__name__):
                self.assertNotIn(good, checker.find_parser_limit_files([big, good]))
                self.assertIn(big, checker.find_parser_limit_files([big, good]))


class ManifestScreenTest(ScanCase):
    """A package.json that Python cannot read goes unreviewed, never clean."""

    def prescan(self, text: str) -> tuple[set[str], list[str]]:
        """Return the finding classes and the unreviewed files of one changed manifest."""
        (self.root / "package.json").write_text(text, encoding="utf-8")
        patch = f"@@ -0,0 +1 @@\n+{text}\n"
        with contextlib.redirect_stderr(io.StringIO()):
            items, unreviewed = euler.build_prescan(self.root, ["package.json"], {"package.json": patch}, [])
        return {item["class"] for item in items}, unreviewed

    def test_oversized_manifest_goes_unreviewed(self) -> None:
        text = '{"dependencies": {"left-pad": "^1.3.0"}, "x": ' + OVERSIZED_DIGITS + "}"
        self.assertEqual(self.prescan(text)[1], ["package.json"])

    def test_deep_manifest_never_clean(self) -> None:
        nested = "[" * 100_000 + "]" * 100_000
        classes, unreviewed = self.prescan('{"dependencies": {"left-pad": "^1.3.0"}, "x": ' + nested + "}")
        # A parser with enough stack reads the file and reports the unpinned package.
        self.assertTrue(unreviewed == ["package.json"] or "D1" in classes)

    def test_broken_manifest_keeps_warning(self) -> None:
        # npm refuses broken JSON too, so the file hides no dependency.
        self.assertEqual(self.prescan('{"dependencies": ')[1], [])


class FileIsolationTest(ScanCase):
    """A failing check marks its file unreviewed and keeps every other finding."""

    def test_failing_check_lists_file(self) -> None:
        samples = (
            (quality, "dead-code", ("Q5", False), "mutable-default", "def f(a=[]):\n    return a\n"),
            (times, "python-calls", (), "code-patterns", "DAY = 86400\n"),
        )
        for checker, broken, fields, working, source in samples:
            for error in (RecursionError("deep"), ValueError("digits")):
                with self.subTest(checker=checker.__name__, error=type(error).__name__):
                    self.failures.clear()
                    check = checker.Check(*fields, ast_checks=(mock.Mock(side_effect=error),))
                    with mock.patch.dict(checker.CHECKS, {broken: check}):
                        found = self.scan(checker, [broken, working], "a.py", source)
                    self.assertEqual(len(found), 1)
                    self.assertEqual(found[0].class_id, "Q13" if checker is quality else "C1.2")
                    self.assertEqual(self.failures, ["a.py"])


class MessageLengthTest(ScanCase):
    """A finding message quotes a bounded part of the pull request text."""

    def test_long_quotes_get_cut(self) -> None:
        name = "n" * 5000
        samples = {
            "a.py": f'import re\nre.compile("({name}+)+")\n',
            "b.py": f"def {name}():\n    {name}()\n",
            "package.json": '{"dependencies": {"a": "' + name + '"}}',
            "requirements.txt": f"{name}>=1\n",
            ".github/workflows/a.yml": f"uses: {name}\n",
        }
        for path, text in samples.items():
            with self.subTest(path=path):
                found = self.scan(quality, ["regex", "recursion", "unpinned"], path, text)
                self.assertEqual(len(found), 1)
                self.assertLess(len(found[0].message), MAX_MESSAGE_CHARS)
                self.assertIn("[cut]", found[0].message)

    def test_short_quote_stays_whole(self) -> None:
        found = self.scan(quality, ["regex"], "a.py", 'import re\nre.compile("(a+)+")\n')
        self.assertEqual([item.message for item in found], ["regex nested quantifier: (a+)+"])


if __name__ == "__main__":
    unittest.main()
