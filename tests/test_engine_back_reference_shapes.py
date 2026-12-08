"""Test the back reference rule on each rest shape after a pointer.

Nothing after the pointer, a scope word with no new clause, and a scope word
with only a relative clause count as a back reference. A new clause after a
comma, semicolon, colon, question mark, or exclamation mark, and text that
names code, do not. A new clause after a scope word with no punctuation is a
known limit of the rule and still counts.
"""

import json
import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    validator = engine_loader.load_module(
        "check_review_response", engine_loader.REPO_ROOT / "engine" / "check_review_response.py"
    )

SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
FIELDS = ("What:", "Why it matters:", "Fix:")
OWN_BLOCK = (
    "[HIGH] gate.py:3 - The guard skips the dollar sign\n"
    "  What: the guard skips the dollar sign.\n"
    "  Why it matters: a format value expands a variable.\n"
    "  Fix: add the dollar sign to the forbidden set."
)
SELF_CONTAINED = (
    "Same as above in the export path, the parser drops the empty part.",
    "Same as above, the guard is missing here.",
    "Same as above; the guard is missing here.",
    "Same as above: the guard is missing here.",
    "Same as above? the guard is missing here.",
    "Same as above! the guard is missing here.",
    "See above the guard in the export path.",
)
REFERRING = (
    "Same as above for the export path, which also skips the check.",
    "Same as above for the export path.",
    "Ditto.",
)
KNOWN_LIMIT = "Same as above in the export path the guard is missing."


def _reply(label: str, text: str) -> str:
    """Return a reply whose second block holds text in the field label."""
    fields = {
        "What:": "the export reads every tenant.",
        "Why it matters:": "a tenant reads another.",
        "Fix:": "filter.",
    }
    fields[label] = text
    second = "\n".join([
        "[HIGH] gate.py:9 - The export skips the filter",
        *(f"  {key} {value}" for key, value in fields.items()),
    ])
    findings = [{"severity": "HIGH", "file": "gate.py", "line": line} for line in (3, 9)]
    payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": findings}
    return f"{OWN_BLOCK}\n\n{second}\n\nVERDICT: NEEDS-HUMAN - findings\nVERDICT_JSON: {json.dumps(payload)}\n"


class RestShapeTest(unittest.TestCase):
    """Each rest shape gives one outcome in every field and in the title."""

    def assert_accepted(self, text: str) -> None:
        self.assertFalse(validator.is_back_reference(text))
        for label in FIELDS:
            reply = _reply(label, text)
            self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [])
            self.assertEqual(validator.validate_response(reply, "PR", SEVERITY_RULES)[0], "NEEDS-HUMAN")

    def assert_rejected(self, text: str) -> None:
        self.assertTrue(validator.is_back_reference(text))
        for label in FIELDS:
            reply = _reply(label, text)
            line = reply.split("\n").index(f"  {label} {text}") + 1
            self.assertEqual(validator.back_reference_lines(reply.split("\n"), SEVERITY_RULES), [line])
            with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
                validator.validate_response(reply, "PR", SEVERITY_RULES)

    def test_new_clause_accepted(self):
        for text in SELF_CONTAINED:
            with self.subTest(text=text):
                self.assert_accepted(text)

    def test_scope_only_rejected(self):
        for text in REFERRING:
            with self.subTest(text=text):
                self.assert_rejected(text)

    def test_unpunctuated_clause_known_limit(self):
        self.assert_rejected(KNOWN_LIMIT)


if __name__ == "__main__":
    unittest.main()
