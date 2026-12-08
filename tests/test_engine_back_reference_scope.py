"""Test where the back reference rule looks inside a finding block.

The rule reads the header title and the text of each What, Why it matters,
and Fix field from its start. A block opens with a back reference such as
"Same as above" when it states nothing of its own. Text that only places
code, such as "see above the loop" in the middle of a field, describes the
reviewed code and stays allowed. A false match fails the whole review, so
the rule reads only where a block states its own finding.
"""

import json
import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    validator = engine_loader.load_module(
        "check_review_response", engine_loader.REPO_ROOT / "engine" / "check_review_response.py"
    )

SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
FIELDS = {
    "What:": "the dollar sign stays in the forbidden set.",
    "Why it matters:": "a format value can expand a variable.",
    "Fix:": "add a case that asserts the dollar sign verdict.",
}


def _block(title: str = "The format value keeps the dollar sign closed", severity: str = "HIGH", **fields) -> str:
    """Return one finding block with the given title and field overrides."""
    values = {**FIELDS, **{f"{key.replace('_', ' ').capitalize()}:": text for key, text in fields.items()}}
    lines = [f"[{severity}] gate.py:10 - {title}"]
    lines += [f"  {label} {text}" for label, text in values.items()]
    return "\n".join(lines)


def _response(blocks: list[str], severity: str = "HIGH") -> str:
    """Return a NEEDS-HUMAN reply that holds blocks and one VERDICT_JSON finding per block."""
    finding = {"severity": severity, "file": "gate.py", "line": 10}
    payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [finding] * len(blocks)}
    report = "\n\n".join(blocks)
    return "\n".join([report, "", "VERDICT: NEEDS-HUMAN - findings", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


class BackReferenceScopeTest(unittest.TestCase):
    """The rule reads a block title and field text from its start."""

    def assert_rejected(self, reply: str, rules: dict = SEVERITY_RULES) -> None:
        with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
            validator.validate_response(reply, "PR", rules)

    def assert_accepted(self, reply: str) -> None:
        self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])
        verdict, _payload = validator.validate_response(reply, "PR", SEVERITY_RULES)
        self.assertEqual(verdict, "NEEDS-HUMAN")

    def test_header_title_reference_rejected(self):
        self.assert_rejected(_response([_block(), _block(title="Same as above")]))

    def test_first_block_reference_rejected(self):
        self.assert_rejected(_response([_block(what="Same as above.")]))

    def test_near_miss_phrases_rejected(self):
        for text in ("Same as the block above.", "Identical to the previous one.", "Same as before."):
            with self.subTest(text=text):
                self.assert_rejected(_response([_block(), _block(what=text)]))

    def test_custom_severity_reference_rejected(self):
        rules = {"severities": ["BLOCKER", "MAJOR"]}
        self.assert_rejected(_response([_block(severity="MAJOR", what="Same as above.")], "MAJOR"), rules)

    def test_mid_field_position_words_accepted(self):
        for text in (
            "the guard, see above the loop, skips the dollar sign.",
            "the banner renders as above-the-fold content without the check.",
            "the export repeats the defect described as above the threshold.",
            "as above the threshold, the export repeats the defect.",
            "see above the loop for the guard that skips the dollar sign.",
        ):
            with self.subTest(text=text):
                self.assert_accepted(_response([_block(what=text)]))
                self.assert_rejected(_response([_block(what="See above.")]))

    def test_continuation_line_accepted(self):
        continuation = "same as above for the export path, which also skips the check."
        block = _block() + f"\n    {continuation}"
        reply = _response([block])
        self.assert_accepted(reply)
        _verdict, payload = validator.validate_response(reply, "PR", SEVERITY_RULES)
        self.assertEqual(len(payload["findings"]), 1)
        self.assertEqual(validator.finding_block_count(reply.split("\n"), SEVERITY_RULES), 1)
        self.assert_rejected(_response([_block(what=continuation)]))


if __name__ == "__main__":
    unittest.main()
