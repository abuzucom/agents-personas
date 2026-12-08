"""Test the self-contained finding rule. No finding block points back at another block.

A review model can split one defect into many blocks and fill each later
block with "Same as above". Each block then states nothing on its own and the
comment repeats one finding under many titles. The shared validator fails a
reply when any finding block field refers back to another block. The engine
retry asks the model to state the defect or to merge the blocks. No persona
opts in or out.
"""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ENGINE_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


from tests import engine_loader

with engine_loader.isolated_imports():
    validator = _load("check_review_response")

SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
FIRST_BLOCK = (
    "[HIGH] gate.py:10 - The format value keeps the backtick closed\n"
    "  What: the backtick stays in the forbidden set for a format value.\n"
    "  Why it matters: a format value can open a command substitution.\n"
    "  Fix: add a case that asserts the backtick verdict."
)
BACK_REFERENCES = (
    "Same as above.",
    "same as above",
    "See above.",
    "As above.",
    "Ditto.",
    "Same as the previous finding.",
    "Same issue as the first block.",
    "Identical to the finding above.",
)


def _second_block(field: str, text: str) -> str:
    """Return a second block whose named field holds text."""
    fields = {
        "What:": "the dollar sign stays in the forbidden set for a format value.",
        "Why it matters:": "a format value can expand a variable.",
        "Fix:": "add a case that asserts the dollar sign verdict.",
    }
    fields[field] = text
    lines = ["[HIGH] gate.py:10 - The format value keeps the dollar sign closed"]
    lines += [f"  {label} {value}" for label, value in fields.items()]
    return "\n".join(lines)


def _response(blocks: list[str]) -> str:
    """Return a NEEDS-HUMAN reply that holds blocks and one VERDICT_JSON finding per block."""
    finding = {"severity": "HIGH", "file": "gate.py", "line": 10}
    payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [finding] * len(blocks)}
    report = "\n\n".join(blocks)
    return "\n".join([report, "", "VERDICT: NEEDS-HUMAN - findings", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


class BackReferenceTest(unittest.TestCase):
    """A field that points at another block fails the reply."""

    def test_back_reference_fails_reply(self):
        for field in ("What:", "Why it matters:", "Fix:"):
            for text in BACK_REFERENCES:
                with self.subTest(field=field, text=text):
                    reply = _response([FIRST_BLOCK, _second_block(field, text)])
                    with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
                        validator.validate_response(reply, "PR", SEVERITY_RULES)

    def test_back_reference_survives_narration_allowance(self):
        reply = _response([FIRST_BLOCK, _second_block("What:", "Same as above.")])
        with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
            validator.validate_response(reply, "PR", SEVERITY_RULES, allow_narration=True)

    def test_back_reference_names_report_line(self):
        reply = _response([FIRST_BLOCK, _second_block("What:", "Same as above.")])
        with self.assertRaisesRegex(validator.ResponseError, r"report line\(s\) 7\b"):
            validator.validate_response(reply, "PR", SEVERITY_RULES)

    def test_standalone_blocks_pass(self):
        reply = _response([FIRST_BLOCK, _second_block("What:", "the dollar sign stays in the forbidden set.")])
        verdict, _payload = validator.validate_response(reply, "PR", SEVERITY_RULES)
        self.assertEqual(verdict, "NEEDS-HUMAN")

    def test_code_position_words_pass(self):
        for text in (
            "the guard on line 8 above the loop skips the dollar sign.",
            "the same check as the parser runs is absent here.",
            "the value matches the one in the case above the table.",
        ):
            with self.subTest(text=text):
                reply = _response([FIRST_BLOCK, _second_block("What:", text)])
                verdict, _payload = validator.validate_response(reply, "PR", SEVERITY_RULES)
                self.assertEqual(verdict, "NEEDS-HUMAN")

    def test_prose_outside_blocks_passes(self):
        reply = "Summary: same as above for the remaining paths.\n\n" + _response([FIRST_BLOCK])
        verdict, _payload = validator.validate_response(reply, "PR", SEVERITY_RULES)
        self.assertEqual(verdict, "NEEDS-HUMAN")


if __name__ == "__main__":
    unittest.main()
