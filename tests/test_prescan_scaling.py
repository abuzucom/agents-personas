"""Test that the persona prescans keep their work linear in the pull request size.

The tests count operations instead of seconds, so a slow runner changes no
result.
"""

import ast
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import engine_loader

REVIEWERS = Path(__file__).resolve().parent.parent / "reviewers"

with engine_loader.isolated_imports():
    freeman = engine_loader.load_module(
        "scaling_freeman_prescan", REVIEWERS / "freeman" / "scripts" / "freeman_prescan.py"
    )
    euler = engine_loader.load_module("scaling_euler_prescan", REVIEWERS / "euler" / "scripts" / "prescan.py")
    generay = engine_loader.load_module(
        "scaling_generay_prescan", REVIEWERS / "generay" / "scripts" / "time_prescan.py"
    )

SOURCE_COUNT = 5
BLOCK_COUNT = 300
# A linear scan reads each line a small fixed number of times.
MAX_READS_PER_LINE = 10
LONG_LINE_REPEATS = 2000
CLOCK_AND_CATCH = "import datetime\ntry:\n    now = datetime.datetime.now()\nexcept ValueError:\n    pass\n"


class CountingLines(list):
    """Count every line that a scan reads by index, slice, or iteration."""

    reads = 0

    def __getitem__(self, key):
        found = super().__getitem__(key)
        self.reads += len(found) if isinstance(key, slice) else 1
        return found

    def __iter__(self):
        for line in super().__iter__():
            self.reads += 1
            yield line


def _reference_block_end(lines: list[str], start: int) -> int:
    """Return the block end by a direct scan from the start line."""
    depth = 0
    opened = False
    for number in range(start, len(lines) + 1):
        line = lines[number - 1]
        opened = opened or "{" in line
        depth += line.count("{") - line.count("}")
        if opened and depth <= 0:
            return number
    return len(lines)


class FreemanIndexTest(unittest.TestCase):
    """The test index parses each test file once for all changed sources."""

    def test_each_test_parsed_once(self):
        body = "from pkg import m0, m3\n\ndef test_scaling_once():\n    assert m0.run() and m3.run()\n"
        sources = {f"pkg/m{index}.py": f"def run():\n    return {index}\n" for index in range(SOURCE_COUNT)}
        with tempfile.TemporaryDirectory() as directory:
            tests_dir = Path(directory) / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_m.py").write_text(body, encoding="utf-8")
            freeman._imported_python_names.cache_clear()
            with mock.patch.object(ast, "parse", wraps=ast.parse) as parse:
                items = freeman.index_sources(Path(directory), sources, [])
        parsed = [call for call in parse.call_args_list if call.args[0] == body]
        self.assertEqual(len(parsed), 1)
        reached = {item["file"] for item in items if item["tests"]}
        self.assertEqual(reached, {"pkg/m0.py", "pkg/m3.py"})


class FreemanBlockTest(unittest.TestCase):
    """The JS block scan reads each line a fixed number of times."""

    def test_unclosed_blocks_stay_linear(self):
        lines = CountingLines(["it('x', () => {"] * BLOCK_COUNT)
        found = freeman._scan_empty_js_blocks(lines, set(range(1, BLOCK_COUNT + 1)))
        self.assertEqual(len(found), BLOCK_COUNT)
        self.assertLessEqual(lines.reads, BLOCK_COUNT * MAX_READS_PER_LINE)

    def test_block_ends_match_reference(self):
        samples = (
            ["it('a', () => {", "  run();", "});", "it('b', () => {", "  expect(1);", "});"],
            ["it('a', () => {", "it('b', () => { run(); });", "  expect(2);", "});"],
            ["it('a',", "  () =>", "  {", "  }", ");", "expect(3)"],
            ["}", "it('a', () => {", "}} it(", "test('b', () => {", "{", "}"],
            ["it('a')", "}", "}", "it('b', () => {", "}", "{"],
            ["it('a')", "it('b')"],
        )
        for lines in samples:
            with self.subTest(lines=lines):
                starts = [number for number, line in enumerate(lines, 1) if freeman.JS_TEST_BLOCK.match(line)]
                ends = {start: _reference_block_end(lines, start) for start in starts}
                self.assertEqual(freeman._js_block_ends(lines), ends)
                expected = []
                for start, line in enumerate(lines, 1):
                    body = "\n".join(lines[start - 1 : _reference_block_end(lines, start)])
                    if freeman.JS_TEST_BLOCK.match(line) and "expect(" not in body:
                        expected.append(start)
                found = freeman._scan_empty_js_blocks(lines, set(range(1, len(lines) + 1)))
                self.assertEqual([item[0] for item in found], expected)

    def test_unchanged_block_skipped(self):
        lines = ["it('a', () => {", "});", "it('b', () => {", "});"]
        found = freeman._scan_empty_js_blocks(lines, {4})
        self.assertEqual([item[0] for item in found], [3])


class EulerRegexTest(unittest.TestCase):
    """The JS regex scan bounds each literal and keeps the line numbers."""

    def test_long_line_scanned(self):
        regex_scan = euler.quality_checks.regex_scan
        padding = "/*" + "x" * regex_scan.MAX_LITERAL_CHARS + "*/"
        self.assertEqual(regex_scan.js_patterns(f"{padding} const a = /(a+)+/;\n"), [(1, "(a+)+")])

    def test_literal_at_limit_scanned(self):
        regex_scan = euler.quality_checks.regex_scan
        body = "a" * regex_scan.MAX_LITERAL_CHARS
        self.assertEqual(regex_scan.js_patterns(f"x = /{body}/;\n"), [(1, body)])

    def test_literal_past_limit_reported(self):
        regex_scan = euler.quality_checks.regex_scan
        text = "x = /" + "a" * (regex_scan.MAX_LITERAL_CHARS + 1) + "/;\n"
        self.assertEqual(regex_scan.js_patterns(text), [(1, None)])
        findings = regex_scan.check_regex(Path("a.js"), "a.js", text)
        self.assertEqual([(item.line, item.class_id) for item in findings], [(1, "Q3")])
        self.assertIn("unscanned", findings[0].message)

    def test_overlong_line_reported_once(self):
        regex_scan = euler.quality_checks.regex_scan
        text = "=/[" * LONG_LINE_REPEATS + "\n"
        self.assertEqual(regex_scan.js_patterns(text), [(1, None)])

    def test_unterminated_literal_ignored(self):
        regex_scan = euler.quality_checks.regex_scan
        for text in ("x = /abc", "x = /abc\n", "x = /[/\n"):
            with self.subTest(text=text):
                self.assertEqual(regex_scan.js_patterns(text), [])

    def test_line_index_without_newline(self):
        index = euler.quality_checks.common.LineIndex("a\nbc")
        self.assertEqual([index.line_of(offset) for offset in range(5)], [1, 1, 2, 2, 2])

    def test_pattern_lines_kept(self):
        regex_scan = euler.quality_checks.regex_scan
        text = "const a = /(a+)+/;\n\nconst b = new RegExp(\n  '(b+)+');\n"
        self.assertEqual(regex_scan.js_patterns(text), [(1, "(a+)+"), (4, "(b+)+")])


class FindingFilterTest(unittest.TestCase):
    """The finding filter tests membership in sets that each run builds once."""

    def test_filter_uses_shared_sets(self):
        patch = "@@ -0,0 +1,5 @@\n" + "".join(f"+{line}\n" for line in CLOCK_AND_CATCH.splitlines())
        for module in (euler, generay):
            with self.subTest(module=module.__name__), tempfile.TemporaryDirectory() as directory:
                paths = ["a.py", "b.py"]
                for path in paths:
                    (Path(directory) / path).write_text(CLOCK_AND_CATCH, encoding="utf-8")
                with (
                    mock.patch.object(module, "keep_finding", wraps=module.keep_finding) as keep,
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    items, _unparsed = module.build_prescan(
                        Path(directory).resolve(), paths, dict.fromkeys(paths, patch), []
                    )
                self.assertEqual({item["file"] for item in items}, set(paths))
                self.assertEqual(len({id(call.args[1]) for call in keep.call_args_list}), 1)
                added = keep.call_args_list[0].args[2]
                self.assertTrue(all(isinstance(lines, (set, frozenset)) for lines in added.values()))


if __name__ == "__main__":
    unittest.main()
