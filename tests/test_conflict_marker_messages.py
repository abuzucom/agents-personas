"""Test the exact violation messages of check_conflict_markers.check_content.

Each case pins the full violation list, so a checker that reports the wrong
category or line range fails. The marker strings are built from repeated
characters. A literal marker in this file would trip the repository's own
conflict-marker scan.
"""

import importlib.util
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "check_conflict_markers.py"
MARKER_WIDTH = 7
WIDE_MARKER_WIDTH = 9
NARROW_MARKER_WIDTH = 2


def _load():
    """Load the checker without registering it in sys.modules or sys.path."""
    spec = importlib.util.spec_from_file_location("check_conflict_markers_messages", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load()


def _block(width: int = MARKER_WIDTH) -> str:
    """Return one balanced two-way conflict block of the given marker width."""
    return f"{'<' * width} HEAD\nours\n{'=' * width}\ntheirs\n{'>' * width} branch\n"


class ExactMessageTest(unittest.TestCase):
    """check_content reports each marker shape with its category and lines."""

    def test_balanced_block_message(self):
        violations = checker.check_content(f"start\n{_block()}", "app.py")
        self.assertEqual(violations, ["app.py:2-6: unresolved conflict block"])

    def test_diff3_block_message(self):
        width = MARKER_WIDTH
        text = f"{'<' * width} HEAD\nours\n{'|' * width} base\nold\n{'=' * width}\ntheirs\n{'>' * width} branch\n"
        self.assertEqual(checker.check_content(text, "app.py"), ["app.py:1-7: unresolved conflict block"])

    def test_orphan_separator_message(self):
        separator = "=" * MARKER_WIDTH
        violations = checker.check_content(f"\n{separator}\n", "app.py")
        self.assertEqual(violations, [f"app.py:2: orphan conflict marker separator '{separator}'"])

    def test_orphan_closer_message(self):
        closer = ">" * MARKER_WIDTH + " branch"
        violations = checker.check_content(f"value = 1\n{closer}\n", "app.py")
        self.assertEqual(violations, [f"app.py:2: orphan conflict marker closer '{closer}'"])

    def test_wide_block_message(self):
        violations = checker.check_content(_block(WIDE_MARKER_WIDTH), "app.py", WIDE_MARKER_WIDTH)
        self.assertEqual(violations, ["app.py:1-5: unresolved conflict block"])

    def test_configured_narrow_width_reported(self):
        separator = "=" * NARROW_MARKER_WIDTH
        text = f"\n{separator}\n"
        self.assertEqual(checker.check_content(text, "app.py"), [])
        self.assertEqual(
            checker.check_content(text, "app.py", NARROW_MARKER_WIDTH),
            [f"app.py:2: orphan conflict marker separator '{separator}'"],
        )


if __name__ == "__main__":
    unittest.main()
