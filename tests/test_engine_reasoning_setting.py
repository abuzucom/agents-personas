"""Test the reasoning setting of a provider profile.

The report contract forbids deliberation in the report. A model without
a reasoning channel then stores its notes in finding blocks. A profile
can set "reasoning": true. The adapter then asks the provider for a
separate reasoning channel and keeps the reasoning text out of the reply.
Only the Ollama protocol carries the setting.
"""

import json
import unittest
from unittest.mock import patch

from tests import test_engine_call_model as fixture

call_model = fixture.call_model
LARGE_PROFILE = "ollama-large"
SMALL_PROFILE = "ollama"


def _profile(protocol: str = "ollama", **extra) -> dict:
    """Return one validated provider profile with extra keys."""
    endpoint = call_model.ENDPOINTS_BY_PROTOCOL[protocol]
    return {"protocol": protocol, "endpoint": endpoint, "model": "review-model", "name": protocol, **extra}


def _body(profile: dict) -> dict:
    """Return the request body the adapter builds for one profile."""
    return json.loads(call_model._build_request(profile, "SYSTEM", "CASE", "k").data)


class ReasoningRequestTest(unittest.TestCase):
    """The request asks for a reasoning channel only when the profile sets it."""

    def test_default_request_disables_reasoning(self):
        self.assertIs(_body(_profile())["think"], False)

    def test_false_setting_disables_reasoning(self):
        self.assertIs(_body(_profile(reasoning=False))["think"], False)

    def test_setting_enables_reasoning(self):
        self.assertIs(_body(_profile(reasoning=True))["think"], True)

    def test_setting_must_be_boolean(self):
        for value in ("true", 1, None):
            with self.subTest(value=value), self.assertRaisesRegex(call_model.ProviderError, "true or false"):
                _body(_profile(reasoning=value))

    def test_other_protocols_reject_setting(self):
        for protocol in sorted(call_model.ALLOWED_PROTOCOLS - {"ollama"}):
            with self.subTest(protocol=protocol), self.assertRaisesRegex(call_model.ProviderError, "ollama"):
                _body(_profile(protocol, reasoning=True))


class ReasoningReplyTest(unittest.TestCase):
    """The reasoning text never joins the reply."""

    def test_reply_omits_reasoning_text(self):
        document = {"message": {"thinking": "private notes", "content": "report"}, "done_reason": "stop"}
        response = fixture._FakeResponse("", document)
        with patch.object(call_model, "open_https", lambda request, timeout: response):
            text, _usage = call_model._send(_profile(reasoning=True), "SYSTEM", "CASE", "k")
        self.assertEqual(text, "report")


class ShippedReasoningTest(unittest.TestCase):
    """The shipped provider table turns reasoning on for the large profile only."""

    def test_large_profile_reasons(self):
        self.assertIs(_body(call_model._load_profile(LARGE_PROFILE))["think"], True)

    def test_small_profile_stays_off(self):
        self.assertIs(_body(call_model._load_profile(SMALL_PROFILE))["think"], False)


if __name__ == "__main__":
    unittest.main()
