"""Test that the engine rejects a deeply nested VERDICT_JSON on every Python version.

A newer Python reads nesting that it cannot write again. The engine writes
each finding to compare it, so the limit must hold before that step.
"""

import unittest
from pathlib import Path

from tests import engine_loader

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"

with engine_loader.isolated_imports():
    validator = engine_loader.load_module("nesting_check_review_response", ENGINE_DIR / "check_review_response.py")


def _reply(value: str) -> str:
    """Return an approving reply whose payload holds one extra JSON value."""
    payload = '{"mode": "PR", "verdict": "APPROVE", "findings": [], "extra": ' + value + "}"
    return f"Mode: PR\nVERDICT: APPROVE\nVERDICT_JSON: {payload}\n"


def _nested(levels: int, opening: str = "[", closing: str = "]") -> str:
    return opening * levels + "0" + closing * levels


class ReplyNestingTest(unittest.TestCase):
    """The nesting limit decides before any later step reads the payload."""

    def test_deep_payload_rejected(self):
        limit = validator.MAX_JSON_NESTING
        for value in (_nested(limit), _nested(limit, '{"a": ', "}")):
            with self.subTest(value=value[:6]), self.assertRaises(validator.ResponseError):
                validator.validate_response(_reply(value), "PR")

    def test_payload_at_limit_passes(self):
        # The payload object is the first level.
        reply = _reply(_nested(validator.MAX_JSON_NESTING - 1))
        self.assertEqual(validator.validate_response(reply, "PR")[0], "APPROVE")

    def test_deep_payload_has_no_findings(self):
        reply = _reply(_nested(validator.MAX_JSON_NESTING))
        self.assertIsNone(validator.verdict_json_findings(reply.split("\n")))
        self.assertEqual(validator.remove_repeated_findings_counted(reply).response, reply)


if __name__ == "__main__":
    unittest.main()
