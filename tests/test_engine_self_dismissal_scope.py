"""Test the scope of the self-dismissal rule on "Why it matters:" lines.

A phrase such as "not a violation of the policy" names what the reviewed
code does to a rule. It describes the code and leaves the finding
standing. The validator accepts it. A bare "not a defect" or "not a
violation" still calls the finding itself no defect and fails the reply.
"""

import importlib.util
import json
import unittest
from pathlib import Path

VALIDATOR_PATH = Path(__file__).resolve().parent.parent / "engine" / "check_review_response.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("check_review_response", VALIDATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = _load_validator()

CODE_DESCRIPTIONS = (
    "The endpoint treats the request as not a violation of the tenant boundary, so a caller reads another invoice.",
    "The parser treats the header as not a violation of the policy, so a smuggled request reaches the backend.",
    "The session check counts a stale token as not a violation of the expiry rule, so the session stays open.",
)

DISMISSALS = (
    "This is a process conflict, not a security defect.",
    "This is not a violation.",
    "This is not a violation, so no change follows.",
    "The shard is test-only, so this is not a vulnerability in any deployed path.",
    "This is more a maintenance coupling than a defect.",
    "This is not a vulnerability of any kind.",
)


def _response(why: str) -> str:
    """Return a one-finding reply with the given impact line."""
    report = "\n".join([
        "[LOW] app.py:3 - Short title",
        "  What: one sentence.",
        f"  Why it matters: {why}",
        "  Fix: add the tenant filter.",
        "  Class: 2.4",
    ])
    finding = {"severity": "LOW", "class": "2.4", "file": "app.py", "line": 3, "title": "Short title"}
    payload = {"mode": "PR", "verdict": "APPROVE", "findings": [finding]}
    return "\n".join([report, "VERDICT: APPROVE", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


class SelfDismissalScopeTest(unittest.TestCase):
    """The rule rejects a dismissal of the finding and accepts a description of the code."""

    def test_code_description_accepted(self):
        for why in CODE_DESCRIPTIONS:
            with self.subTest(why=why):
                self.assertEqual(validator.validate_response(_response(why))[0], "APPROVE")

    def test_finding_dismissal_rejected(self):
        for why in DISMISSALS:
            with self.subTest(why=why):
                with self.assertRaisesRegex(validator.ResponseError, "not a defect"):
                    validator.validate_response(_response(why))


if __name__ == "__main__":
    unittest.main()
