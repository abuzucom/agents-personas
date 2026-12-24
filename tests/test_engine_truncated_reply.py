"""Test that a reply cut at the output token limit is named as truncated.

A provider stops a reply at the output cap and reports that stop reason.
The adapter records it in the usage file. The engine rejects the reply
with a problem that names the limit, so the retry asks for a shorter
report. A reply cut before any report text is an invalid reply and no
longer a provider failure.
"""

import json
import unittest
from unittest.mock import patch

from tests import test_engine_call_model as adapter_fixture
from tests import test_engine_run_review as fixture

run_review = fixture.run_review
call_model = adapter_fixture.call_model
# Each protocol reports a reply cut at the output cap in its own field.
TRUNCATED_DOCUMENTS = {
    "ollama": {"message": {"content": "cut report"}, "done_reason": "length"},
    "openai-compatible": {"choices": [{"message": {"content": "cut report"}, "finish_reason": "length"}]},
    "anthropic": {"content": [{"text": "cut report"}], "stop_reason": "max_tokens"},
    "google": {"candidates": [{"content": {"parts": [{"text": "cut report"}]}, "finishReason": "MAX_TOKENS"}]},
}
COMPLETE_DOCUMENTS = {
    "ollama": {"message": {"content": "report"}, "done_reason": "stop"},
    "openai-compatible": {"choices": [{"message": {"content": "report"}, "finish_reason": "stop"}]},
    "anthropic": {"content": [{"text": "report"}], "stop_reason": "end_turn"},
    "google": {"candidates": [{"content": {"parts": [{"text": "report"}]}, "finishReason": "STOP"}]},
}
# The adapter pops one step per call. A step holds the reply and whether the provider cut it.
TRUNCATING_ADAPTER = """import json, os, sys
from pathlib import Path
here = Path(__file__).resolve().parent
steps = json.loads((here / "steps.json").read_text())
count_file = here / "count.txt"
index = int(count_file.read_text()) if count_file.exists() else 0
count_file.write_text(str(index + 1))
with open(here / "prompts.log", "a") as log:
    log.write(Path(os.environ["AUDIT_PROMPT_FILE"]).read_text() + "\\n=====\\n")
step = steps[index]
usage = {"input_tokens": 100, "output_tokens": 20}
if step["truncated"]:
    usage["truncated"] = True
Path(os.environ["USAGE_FILE"]).write_text(json.dumps(usage))
sys.stdout.write(step["reply"])
"""


def _send(protocol: str, document: dict) -> tuple[str, dict]:
    """Return the text and usage that the adapter reads from one provider document."""
    endpoint = call_model.ENDPOINTS_BY_PROTOCOL[protocol]
    profile = {"protocol": protocol, "endpoint": endpoint, "model": "review-model", "name": protocol}
    response = adapter_fixture._FakeResponse("", document)
    with patch.object(call_model, "open_https", lambda request, timeout: response):
        return call_model._send(profile, "SYSTEM", "CASE", "k")


class StopReasonTest(unittest.TestCase):
    """The adapter reads the stop reason of every protocol."""

    def test_cut_reply_marked_truncated(self):
        for protocol, document in TRUNCATED_DOCUMENTS.items():
            with self.subTest(protocol=protocol):
                text, usage = _send(protocol, document)
                self.assertEqual((text, usage.get("truncated")), ("cut report", True))

    def test_complete_reply_unmarked(self):
        for protocol, document in COMPLETE_DOCUMENTS.items():
            with self.subTest(protocol=protocol):
                text, usage = _send(protocol, document)
                self.assertEqual(text, "report")
                self.assertNotIn("truncated", usage)

    def test_cut_before_text_returns_empty(self):
        text, usage = _send("ollama", {"message": {"content": ""}, "done_reason": "length"})
        self.assertEqual((text, usage.get("truncated")), ("", True))

    def test_empty_complete_reply_fails(self):
        with self.assertRaisesRegex(call_model.ProviderError, "no text content"):
            _send("ollama", {"message": {"content": ""}, "done_reason": "stop"})


class TruncatedRunTest(unittest.TestCase):
    """The engine rejects a truncated reply and names the limit in the retry."""

    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def setUp(self):
        fixture.RunReviewTest.setUp(self)
        (self.adapter_dir / "fake.py").write_text(TRUNCATING_ADAPTER, encoding="utf-8")

    def test_truncated_reply_retried(self):
        # The cut reply would pass every other check. Only the stop reason rejects it.
        self.script(
            {"reply": fixture._reply("APPROVE"), "truncated": True},
            {"reply": fixture._reply("APPROVE"), "truncated": False},
        )
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "APPROVE")
        self.assertEqual(len(self.prompts()), 2)
        self.assertIn("output token limit", self.prompts()[1])

    def test_two_truncated_replies_need_human(self):
        cut = {"reply": "", "truncated": True}
        self.script(cut, cut)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))
        self.assertIn("output token limit", result["chunk_results"][0]["report"])

    def test_truncated_reply_gets_no_repair(self):
        # Without the stop reason this reply would pass, so a repair could accept a cut report.
        cut = {"reply": fixture._reply("APPROVE"), "truncated": True}
        self.script(cut, cut)
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "NEEDS-HUMAN")
        self.assertEqual(result["reasons"], [run_review.INVALID_REPLY_REASON])


if __name__ == "__main__":
    unittest.main()
