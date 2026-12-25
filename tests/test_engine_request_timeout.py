"""Test the provider request timeout in engine/call_model.py.

A review request to a reasoning model can run for minutes. Each provider
request gets 360 seconds. The adapter process gets 1800 seconds for one
model call. The worst case is two requests to the active profile and two
to the large-input profile, each with one retry delay.
"""

import unittest
from unittest.mock import patch

from tests import test_engine_call_model as fixture

call_model = fixture.call_model
EXPECTED_TIMEOUT_SECONDS = 360
ADAPTER_TIMEOUT_SECONDS = 1800
WORST_CASE_REQUESTS = 4
WORST_CASE_RETRY_DELAYS = 2


class RequestTimeoutTest(unittest.TestCase):
    """Every provider request carries the configured timeout."""

    def sent_timeouts(self) -> list[float]:
        """Return the timeout of each request that one successful call sends."""
        timeouts: list[float] = []

        def fake_open_https(request, timeout):
            del request
            timeouts.append(timeout)
            return fixture._FakeResponse("reply")

        with (
            patch.dict("os.environ", {"MODEL_API_KEY": "synthetic"}, clear=False),
            patch.object(call_model, "_load_config", return_value=fixture._config()),
            patch.object(call_model, "open_https", fake_open_https),
        ):
            call_model.call_model_with_usage("p", "PR", "c")
        return timeouts

    def test_request_waits_360_seconds(self):
        self.assertEqual(self.sent_timeouts(), [EXPECTED_TIMEOUT_SECONDS])

    def test_worst_case_fits_adapter_limit(self):
        worst_case = (
            WORST_CASE_REQUESTS * call_model.REQUEST_TIMEOUT_SECONDS
            + WORST_CASE_RETRY_DELAYS * call_model.MAX_RETRY_DELAY_SECONDS
        )
        self.assertLess(worst_case, ADAPTER_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
