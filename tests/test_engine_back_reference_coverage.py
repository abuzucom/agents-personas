"""Test the back reference rule across modes, header shapes, and block layouts.

The rule reads the title of each finding header and the opener of each What,
Why it matters, and Fix field. It applies in every mode and for every
severity set. A header may separate its title with " - ", ":", "|", or a
space alone. A Class line, a continuation line, and text outside a block
state no finding and stay unread.
"""

import json
import re
import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    validator = engine_loader.load_module(
        "check_review_response", engine_loader.REPO_ROOT / "engine" / "check_review_response.py"
    )

SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
OWN_BLOCK = (
    "[HIGH] gate.py:10 - The guard skips the dollar sign\n"
    "  What: the guard skips the dollar sign.\n"
    "  Why it matters: a format value expands a variable.\n"
    "  Fix: add the dollar sign to the forbidden set."
)
REFERRING_WHAT = "  What: Same as above."


def _block(
    header: str = "[HIGH] gate.py:10 - The export skips the dollar sign", what: str = "the export skips it."
) -> str:
    """Return one finding block with the given header and What text."""
    return "\n".join([
        header,
        f"  What: {what}",
        "  Why it matters: an export value expands a variable.",
        "  Fix: add the dollar sign check to the export.",
    ])


def _response(blocks: list[str], mode: str = "PR", severity: str = "HIGH", prefix: str = "") -> str:
    """Return a NEEDS-HUMAN reply that holds blocks and one VERDICT_JSON finding per block."""
    finding = {"severity": severity, "file": "gate.py", "line": 10}
    payload = {"mode": mode, "verdict": "NEEDS-HUMAN", "findings": [finding] * len(blocks)}
    report = prefix + "\n\n".join(blocks)
    return "\n".join([report, "", "VERDICT: NEEDS-HUMAN - findings", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _line_numbers(reply: str, text: str) -> list[int]:
    """Return the 1-based numbers of every reply line equal to text."""
    return [index for index, line in enumerate(reply.split("\n"), 1) if line == text]


class BackReferenceModeTest(unittest.TestCase):
    """The rule fails a referring block in every mode."""

    def test_every_mode_rejects_reference(self):
        for mode in ("PR", "File", "Piece"):
            with self.subTest(mode=mode):
                reply = _response([OWN_BLOCK, _block(what="Same as above.")], mode)
                with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
                    validator.validate_response(reply, mode, SEVERITY_RULES)
                own = _response([OWN_BLOCK], mode)
                self.assertEqual(validator.validate_response(own, mode, SEVERITY_RULES)[0], "NEEDS-HUMAN")


class HeaderTitleTest(unittest.TestCase):
    """The rule reads the title after the location, with or without a separator."""

    def test_title_shapes_rejected(self):
        for header in (
            "[HIGH] gate.py:10 - Same as above",
            "[HIGH] gate.py:10: Same as above",
            "[HIGH] gate.py:10 | Same as above",
            "[HIGH] gate.py:10 Same as above",
            "[HIGH] `gate.py:10` - Same as above",
            "- [HIGH] gate.py:10 - Same as above",
        ):
            with self.subTest(header=header):
                reply = _response([OWN_BLOCK, _block(header)])
                self.assertEqual(
                    validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), _line_numbers(reply, header)
                )

    def test_title_naming_own_defect_accepted(self):
        for header in (
            "[HIGH] gate.py:10 - Same-origin check skips the export",
            "[HIGH] gate.py:10 Same as the previous check, the export skips the guard",
            "[HIGH] gate.py:1234 - See above the loop for the missing guard",
            "[HIGH] gate.py:10 - Same as above the guard in gate.py, the export skips it",
            "[HIGH] gate.py:10 - Same as above the guard in gate.py",
        ):
            with self.subTest(header=header):
                reply = _response([OWN_BLOCK, _block(header)])
                self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])

    def test_custom_severity_title_rejected(self):
        rules = {"severities": ["BLOCKER", "MAJOR"]}
        header = "[MAJOR] gate.py:10 - Ditto"
        reply = _response([_block(header)], severity="MAJOR")
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), rules), _line_numbers(reply, header))
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])
        with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
            validator.validate_response(reply, "PR", rules)

    def test_unknown_severity_not_a_block(self):
        header = "[NOTE] gate.py:10 - Same as above"
        reply = _response([OWN_BLOCK], prefix=header + "\n\n")
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])


class BlockLayoutTest(unittest.TestCase):
    """The rule finds a referring field under any block layout and skips other lines."""

    def test_every_field_rejected(self):
        for label in ("What:", "Why it matters:", "Fix:"):
            with self.subTest(label=label):
                lines = _block().split("\n")
                lines = [f"  {label} Same as above." if line.startswith(f"  {label}") else line for line in lines]
                reply = _response([OWN_BLOCK, "\n".join(lines)])
                self.assertEqual(
                    validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES),
                    _line_numbers(reply, f"  {label} Same as above."),
                )

    def test_bulleted_and_indented_fields_rejected(self):
        for line in ("- What: Same as above.", "      What: Same as above.", "* What: Ditto."):
            with self.subTest(line=line):
                block = _block().replace("  What: the export skips it.", line)
                reply = _response([OWN_BLOCK, block])
                self.assertEqual(
                    validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), _line_numbers(reply, line)
                )

    def test_block_after_markdown_heading_rejected(self):
        reply = _response([OWN_BLOCK, _block(what="Same as above.")], prefix="## Findings\n\n")
        self.assertEqual(
            validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), _line_numbers(reply, REFERRING_WHAT)
        )

    def test_block_after_report_prose_rejected(self):
        reply = _response([OWN_BLOCK, _block(what="Same as above.")], prefix="Scope: gate.py\nUnseen: none\n\n")
        self.assertEqual(
            validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), _line_numbers(reply, REFERRING_WHAT)
        )

    def test_class_and_extra_lines_unread(self):
        block = _block() + "\n  Class: same as above\n  Note: ditto"
        reply = _response([OWN_BLOCK, block])
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])

    def test_wrapped_field_reference_rejected(self):
        block = _block().replace("  What: the export skips it.", "  What:\n    Same as above.")
        reply = _response([OWN_BLOCK, block])
        self.assertEqual(
            validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES),
            _line_numbers(reply, "    Same as above."),
        )
        with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
            validator.validate_response(reply, "PR", SEVERITY_RULES)

    def test_empty_field_text_accepted(self):
        block = _block().replace("  What: the export skips it.", "  What:")
        reply = _response([OWN_BLOCK, block])
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])
        self.assertEqual(validator.block_field_problems(reply.split("\n"), SEVERITY_RULES), [])
        self.assertEqual(validator.validate_response(reply, "PR", SEVERITY_RULES)[0], "NEEDS-HUMAN")

    def test_reply_without_block(self):
        reply = _response([], prefix="Same as above.\nDitto.\n")
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])
        self.assertEqual(validator.restated_block_lines(reply.split("\n"), SEVERITY_RULES), [])
        self.assertEqual(validator.finding_block_count(reply.split("\n"), SEVERITY_RULES), 0)


class ReportedLineLimitTest(unittest.TestCase):
    """The problem names at most MAX_REPORTED_LINES referring lines."""

    def test_problem_caps_line_numbers(self):
        blocks = [OWN_BLOCK] + [
            _block(f"[HIGH] gate.py:{line} - Title {line}", "Same as above.") for line in range(11, 18)
        ]
        reply = _response(blocks)
        referring = _line_numbers(reply, REFERRING_WHAT)
        self.assertEqual(len(referring), 7)
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), referring)
        with self.assertRaises(validator.ResponseError) as raised:
            validator.validate_response(reply, "PR", SEVERITY_RULES)
        listed = re.search(r"report line\(s\) ([\d, ]+) refers", str(raised.exception)).group(1)
        self.assertEqual([int(number) for number in listed.split(", ")], referring[: validator.MAX_REPORTED_LINES])


if __name__ == "__main__":
    unittest.main()
