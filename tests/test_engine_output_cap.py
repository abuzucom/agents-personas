"""Test the output token cap of the shipped ollama-large profile.

Reasoning tokens and report tokens share one output cap. A reply cut
during reasoning holds no report text. The ollama-large profile gets
32768 output tokens, and the request carries that cap to the provider.
"""

import json
import unittest
from unittest.mock import patch

from tests import test_engine_call_model as fixture

call_model = fixture.call_model
LARGE_PROFILE = "ollama-large"
EXPECTED_OUTPUT_TOKENS = 32768


class OutputCapTest(unittest.TestCase):
    """The shipped provider table sets the cap that each request sends."""

    def sent_body(self) -> dict:
        """Return the request body that one call sends with the shipped provider table."""
        bodies: list[dict] = []

        def fake_open_https(request, timeout):
            del timeout
            bodies.append(json.loads(request.data.decode("utf-8")))
            return fixture._FakeResponse("reply")

        environment = {"MODEL_API_KEY": "synthetic", "MODEL_PROVIDER": LARGE_PROFILE}
        with (
            patch.dict("os.environ", environment, clear=False),
            patch.object(call_model, "open_https", fake_open_https),
        ):
            call_model.call_model_with_usage("p", "PR", "c")
        return bodies[0]

    def test_large_profile_cap(self):
        profile = call_model._load_config()["providers"][LARGE_PROFILE]
        self.assertEqual(profile["max_output_tokens"], EXPECTED_OUTPUT_TOKENS)

    def test_request_carries_cap(self):
        self.assertEqual(self.sent_body()["options"]["num_predict"], EXPECTED_OUTPUT_TOKENS)


if __name__ == "__main__":
    unittest.main()
