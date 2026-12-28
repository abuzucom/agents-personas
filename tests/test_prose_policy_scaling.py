#!/usr/bin/env python3
"""Test that the prose policy reports many findings without rescanning the text."""
import itertools
import unittest

from scripts import prose_policy

LINE_COUNT = 200
SPAN_LIMIT = 7
OCCUPIED = [(1, 2), (3, 5), (6, 7)]
SEARCH_METHODS = frozenset({
    "count", "find", "index", "partition", "rfind", "rindex", "rpartition", "rsplit", "split"})


class CountingText(str):
    """Count every newline lookup one text receives."""

    calls = 0

    def __getattribute__(self, name):
        """Count the lookup when the name belongs to a search method."""
        if name in SEARCH_METHODS:
            self.calls += 1
        return super().__getattribute__(name)


class ProseScalingTest(unittest.TestCase):
    """Finding positions come from one line index and one sorted span list."""

    def test_positions_need_no_rescan(self):
        text = CountingText("Plain start\n" + "  see my text\n" * LINE_COUNT)
        found = prose_policy.find_violations(text, "a.md", entries=[])
        self.assertEqual(len(found), LINE_COUNT)
        self.assertTrue(found[0].startswith("warning: a.md:2:7: personal pronoun"), found[0])
        self.assertTrue(found[-1].startswith(f"warning: a.md:{LINE_COUNT + 1}:7:"), found[-1])
        self.assertEqual(text.calls, 0)

    def test_first_line_column(self):
        found = prose_policy.find_violations("my text", "a.md", entries=[])
        self.assertTrue(found[0].startswith("warning: a.md:1:1:"), found)

    def test_overlap_matches_full_scan(self):
        for start, end in itertools.combinations(range(SPAN_LIMIT + 2), 2):
            with self.subTest(start=start, end=end):
                finding = prose_policy.Finding(start, end, "c", "d")
                expected = any(start < right and end > left for left, right in OCCUPIED)
                self.assertEqual(prose_policy._overlaps(finding, OCCUPIED), expected)

    def test_spans_stay_sorted(self):
        occupied = []
        findings = []
        for word in ("three", "one", "two one"):
            pattern = prose_policy.re.compile(word)
            prose_policy._collect_pattern("one two one three", pattern, "c", "d", findings, occupied)
        self.assertEqual(occupied, sorted(occupied))
        self.assertEqual(len(findings), 3)


if __name__ == "__main__":
    unittest.main()
