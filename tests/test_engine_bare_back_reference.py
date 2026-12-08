"""Test the bare back reference phrases "See above", "As above", and "Ditto".

A block title or field that is nothing but "See above." states no finding.
The same holds when only a scope follows the phrase, as in "See above, but
for the export path". The same words can also open a self-contained
statement, such as "As above, the parser drops the empty part". A false
match fails the whole review, so such a statement stays allowed.
"""

import json
import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    validator = engine_loader.load_module(
        "check_review_response", engine_loader.REPO_ROOT / "engine" / "check_review_response.py"
    )

SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
DEFAULT_TITLE = "The parser drops the empty part"
FIELDS = {
    "What:": "the parser drops the empty part.",
    "Why it matters:": "a list with an empty part runs as two commands.",
    "Fix:": "reject the empty part.",
}
BARE_PHRASES = ("See above.", "see above", "As above.", "Ditto.", "ditto", "See above;")
SCOPE_ONLY_STATEMENTS = (
    "See above, but for the export path.",
    "As above in the export path.",
    "Ditto for the export path.",
    "Same as above, but for the export path.",
)
SELF_CONTAINED_STATEMENTS = (
    "As above, the parser drops the empty part.",
    "See above the guard for the shared helper.",
    "Ditto marks in the fixture hide the empty part.",
    "Same as the previous check, the guard is missing here.",
)


def _response(title: str = DEFAULT_TITLE, **overrides: str) -> str:
    """Return a NEEDS-HUMAN reply with one finding block and the named field overrides."""
    fields = {**FIELDS, **overrides}
    lines = [f"[HIGH] gate.py:10 - {title}"] + [f"  {label} {text}" for label, text in fields.items()]
    finding = {"severity": "HIGH", "file": "gate.py", "line": 10}
    payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [finding]}
    return "\n".join([*lines, "", "VERDICT: NEEDS-HUMAN - findings", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _referring(reply: str) -> list[int]:
    return validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES)


def _line_number(reply: str, prefix: str) -> int:
    """Return the 1-based number of the first reply line that starts with prefix."""
    return next(index for index, line in enumerate(reply.split("\n"), 1) if line.startswith(prefix))


class BareBackReferenceTest(unittest.TestCase):
    """A bare phrase fails alone or with a scope only. It passes as the opener of a new clause."""

    def assert_rejected_everywhere(self, text: str) -> None:
        for label in FIELDS:
            reply = _response(**{label: text})
            self.assertEqual(_referring(reply), [_line_number(reply, f"  {label} ")])
            with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
                validator.validate_response(reply, "PR", SEVERITY_RULES)
        titled = _response(title=text)
        self.assertEqual(_referring(titled), [_line_number(titled, "[HIGH]")])

    def test_bare_phrase_alone_rejected(self):
        for text in BARE_PHRASES:
            with self.subTest(text=text):
                self.assert_rejected_everywhere(text)

    def test_scope_only_rest_rejected(self):
        for text in SCOPE_ONLY_STATEMENTS:
            with self.subTest(text=text):
                self.assert_rejected_everywhere(text)

    def test_bare_phrase_opening_statement_accepted(self):
        for text in SELF_CONTAINED_STATEMENTS:
            for label in FIELDS:
                with self.subTest(text=text, label=label):
                    reply = _response(**{label: text})
                    self.assertEqual(_referring(reply), [])
                    verdict, _payload = validator.validate_response(reply, "PR", SEVERITY_RULES)
                    self.assertEqual(verdict, "NEEDS-HUMAN")
            with self.subTest(text=text, label="title"):
                self.assertEqual(_referring(_response(title=text)), [])

    def test_is_back_reference_on_text(self):
        for text in (*BARE_PHRASES, *SCOPE_ONLY_STATEMENTS):
            with self.subTest(text=text):
                self.assertTrue(validator.is_back_reference(text))
        for text in (*SELF_CONTAINED_STATEMENTS, "", "The guard is absent."):
            with self.subTest(text=text):
                self.assertFalse(validator.is_back_reference(text))


if __name__ == "__main__":
    unittest.main()
