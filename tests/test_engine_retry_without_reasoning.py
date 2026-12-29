"""Test that a retry after a blank reply turns the reasoning channel off.

Reasoning tokens and report tokens share one output cap. A reply with no
report text means that reasoning spent the whole cap. A retry with the same
settings can spend the cap the same way. The adapter sends that retry
without reasoning. The report then gets the whole cap.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import test_engine_call_model as fixture

call_model = fixture.call_model
LARGE_PROFILE = "ollama-large"
NOTE = "Engine note: the reply stopped at the output token limit."


def _think(retry) -> bool:
    """Return the think value of one request to the shipped large profile."""
    profile = call_model._load_profile(LARGE_PROFILE)
    return json.loads(call_model._build_request(profile, "SYSTEM", "CASE", "k", retry).data)["think"]


class RetryReasoningTest(unittest.TestCase):
    """Only a blank rejected reply turns reasoning off."""

    def test_blank_reply_disables_reasoning(self):
        for reply in ("", "  \n"):
            with self.subTest(reply=reply):
                self.assertIs(_think(call_model.RetryTurn(reply, NOTE)), False)

    def test_written_reply_keeps_reasoning(self):
        self.assertIs(_think(call_model.RetryTurn("first report", NOTE)), True)

    def test_first_request_keeps_reasoning(self):
        self.assertIs(_think(None), True)

    def test_invalid_setting_still_fails(self):
        profile = {**call_model._load_profile(LARGE_PROFILE), "reasoning": "true"}
        with self.assertRaisesRegex(call_model.ProviderError, "true or false"):
            call_model._build_request(profile, "SYSTEM", "CASE", "k", call_model.RetryTurn("", NOTE))


class BlankRetryCommandTest(unittest.TestCase):
    """The adapter command reads a blank reply file and still returns the report."""

    def test_command_retries_without_reasoning(self):
        sent: list[dict] = []

        def fake_open_https(request, timeout):
            del timeout
            sent.append(json.loads(request.data.decode("utf-8")))
            return fixture._FakeResponse("report")

        texts = {
            "AUDIT_PROMPT_FILE": "p",
            "CASE_TEXT_FILE": "c",
            "REJECTED_REPLY_FILE": "",
            "REJECTION_NOTE_FILE": NOTE,
        }
        with tempfile.TemporaryDirectory() as folder:
            environment = {"MODEL_API_KEY": "synthetic", "MODEL_PROVIDER": LARGE_PROFILE}
            for name, text in texts.items():
                path = Path(folder) / name
                path.write_text(text, encoding="utf-8")
                environment[name] = str(path)
            with (
                patch.dict(os.environ, environment, clear=False),
                patch.object(call_model, "open_https", fake_open_https),
                patch("builtins.print") as printed,
            ):
                self.assertEqual(call_model.main(), 0)
        self.assertIs(sent[0]["think"], False)
        printed.assert_called_once_with("report", end="")


if __name__ == "__main__":
    unittest.main()
