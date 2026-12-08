"""Test the bare back reference phrases. "See above", "As above", and "Ditto" fail only as a whole statement.

A block title or field that is nothing but "See above." states no finding.
The same words can open a self-contained statement, such as "As above, the
parser drops the empty part". A false match fails the whole review, so a
bare phrase counts only when it makes up the whole title or field.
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
FIELDS = {
    "What:": "the parser drops the empty part.",
    "Why it matters:": "a list with an empty part runs as two commands.",
    "Fix:": "reject the empty part.",
}


def _response(title: str = "The parser drops the empty part", **overrides: str) -> str:
    """Return a NEEDS-HUMAN reply with one finding block and the named field overrides."""
    fields = {**FIELDS, **overrides}
    lines = [f"[HIGH] gate.py:10 - {title}"] + [f"  {label} {text}" for label, text in fields.items()]
    finding = {"severity": "HIGH", "file": "gate.py", "line": 10}
    payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [finding]}
    return "\n".join([*lines, "", "VERDICT: NEEDS-HUMAN - findings", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _referring(reply: str) -> list[int]:
    return validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES)


class BareBackReferenceTest(unittest.TestCase):
    """A bare phrase fails only as the whole statement."""

    def test_bare_phrase_alone_rejected(self):
        for text in ("See above.", "see above", "As above.", "Ditto.", "ditto", "See above;"):
            with self.subTest(text=text):
                self.assertEqual(_referring(_response(**{"What:": text})), [2])
                self.assertEqual(_referring(_response(title=text)), [1])

    def test_bare_phrase_opening_statement_accepted(self):
        statements = (
            "As above, the parser drops the empty part.",
            "See above the guard for the shared helper.",
            "Ditto marks in the fixture hide the empty part.",
        )
        for text in statements:
            with self.subTest(text=text):
                self.assertEqual(_referring(_response(**{"What:": text})), [])
                self.assertEqual(_referring(_response(title=text)), [])
                self.assertEqual(_referring(_response(**{"Fix:": text})), [])

    def test_same_as_opening_still_rejected(self):
        self.assertEqual(_referring(_response(**{"What:": "Same as above, but for the export path."})), [2])


if __name__ == "__main__":
    unittest.main()
