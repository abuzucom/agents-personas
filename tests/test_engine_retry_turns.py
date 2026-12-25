"""Test that the retry shows the model its rejected reply and the rejection.

A retry that repeats the first request cannot correct a reply the model
no longer holds. The engine writes the rejected reply and the rejection
note to two files and names them in REJECTED_REPLY_FILE and
REJECTION_NOTE_FILE. The provider adapter sends the reply as an assistant
turn and the note as the final user turn.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import test_engine_call_model as adapter_fixture
from tests import test_engine_run_review as fixture

run_review = fixture.run_review
call_model = adapter_fixture.call_model
# The adapter appends the content of both retry files of each call to retry.log.
RECORDING_ADAPTER = """import json, os, sys
from pathlib import Path
here = Path(__file__).resolve().parent
steps = json.loads((here / "steps.json").read_text())
count_file = here / "count.txt"
index = int(count_file.read_text()) if count_file.exists() else 0
count_file.write_text(str(index + 1))
names = ("REJECTED_REPLY_FILE", "REJECTION_NOTE_FILE")
record = {name: Path(os.environ[name]).read_text(encoding="utf-8") for name in names if os.environ.get(name)}
with open(here / "retry.log", "a", encoding="utf-8") as log:
    log.write(json.dumps(record) + "\\n")
sys.stdout.write(steps[index])
"""
INVALID_REPLY = "Mode: PR\nScope: one file.\nno verdict here\n"
REPLY = "first report"
NOTE = "Engine note: the previous response failed validation (problem)."


class RetryFilesTest(unittest.TestCase):
    """run_review hands the rejected reply and the rejection note to the retry call."""

    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options

    def setUp(self):
        fixture.RunReviewTest.setUp(self)
        (self.adapter_dir / "fake.py").write_text(RECORDING_ADAPTER, encoding="utf-8")

    def records(self) -> list[dict]:
        lines = (self.adapter_dir / "retry.log").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def test_first_call_has_no_rejection(self):
        self.script(fixture._reply("APPROVE"))
        run_review.run_mode(self.options())
        self.assertEqual(self.records(), [{}])

    def test_retry_receives_rejected_reply(self):
        self.script(INVALID_REPLY, fixture._reply("APPROVE"))
        run_review.run_mode(self.options())
        first, second = self.records()
        self.assertEqual(first, {})
        self.assertEqual(second["REJECTED_REPLY_FILE"], INVALID_REPLY)
        self.assertIn("no VERDICT line at column zero", second["REJECTION_NOTE_FILE"])

    def test_long_rejected_reply_cut(self):
        long_reply = "x" * (run_review.MAX_RETRY_REPLY_CHARS + 1)
        self.script(long_reply, fixture._reply("APPROVE"))
        run_review.run_mode(self.options())
        sent = self.records()[1]["REJECTED_REPLY_FILE"]
        expected = "x" * run_review.MAX_RETRY_REPLY_CHARS + run_review.RETRY_REPLY_CUT_MARKER
        self.assertEqual(sent, expected)


def _profile(protocol: str) -> dict:
    """Return one validated provider profile of the given protocol."""
    endpoint = call_model.ENDPOINTS_BY_PROTOCOL[protocol]
    return {"protocol": protocol, "endpoint": endpoint, "model": "review-model", "name": protocol}


def _turns(protocol: str, retry) -> list[tuple[str, str]]:
    """Return the role and text of each conversation turn one request sends, without the system prompt."""
    body = json.loads(call_model._build_request(_profile(protocol), "SYSTEM", "CASE", "k", retry).data)
    if protocol == "google":
        return [(item["role"], item["parts"][0]["text"]) for item in body["contents"]]
    return [(item["role"], item["content"]) for item in body["messages"] if item["role"] != "system"]


class RetryTurnTest(unittest.TestCase):
    """Each provider protocol sends the rejected reply and then the rejection note."""

    def test_retry_adds_two_turns(self):
        retry = call_model.RetryTurn(REPLY, NOTE)
        reminder = call_model.REPORT_REMINDER
        for protocol in sorted(call_model.ALLOWED_PROTOCOLS):
            assistant = "model" if protocol == "google" else "assistant"
            expected = [("user", "CASE" + reminder), (assistant, REPLY), ("user", NOTE + reminder)]
            with self.subTest(protocol=protocol):
                self.assertEqual(_turns(protocol, retry), expected)

    def test_first_request_stays_single_turn(self):
        for protocol in sorted(call_model.ALLOWED_PROTOCOLS):
            with self.subTest(protocol=protocol):
                self.assertEqual(_turns(protocol, None), [("user", "CASE" + call_model.REPORT_REMINDER)])

    def test_blank_reply_joins_user_turn(self):
        retry = call_model.RetryTurn("  \n", NOTE)
        expected = [("user", f"CASE\n\n{NOTE}{call_model.REPORT_REMINDER}")]
        for protocol in sorted(call_model.ALLOWED_PROTOCOLS):
            with self.subTest(protocol=protocol):
                self.assertEqual(_turns(protocol, retry), expected)

    def test_main_reads_retry_files(self):
        sent: list[dict] = []

        def fake_open_https(request, timeout):
            del timeout
            sent.append(json.loads(request.data.decode("utf-8")))
            return adapter_fixture._FakeResponse("reply")

        with tempfile.TemporaryDirectory() as folder:
            paths = {name: Path(folder) / name for name in ("prompt", "case", "reply", "note")}
            for name, text in (("prompt", "p"), ("case", "c"), ("reply", REPLY), ("note", NOTE)):
                paths[name].write_text(text, encoding="utf-8")
            environment = {
                "MODEL_API_KEY": "synthetic",
                "AUDIT_PROMPT_FILE": str(paths["prompt"]),
                "CASE_TEXT_FILE": str(paths["case"]),
                "REJECTED_REPLY_FILE": str(paths["reply"]),
                "REJECTION_NOTE_FILE": str(paths["note"]),
            }
            with (
                patch.dict(os.environ, environment, clear=False),
                patch.object(call_model, "_load_config", return_value=adapter_fixture._config()),
                patch.object(call_model, "open_https", fake_open_https),
                patch("builtins.print"),
            ):
                self.assertEqual(call_model.main(), 0)
        roles = [item["role"] for item in sent[0]["messages"]]
        self.assertEqual(roles, ["system", "user", "assistant", "user"])
        self.assertEqual(sent[0]["messages"][2]["content"], REPLY)


if __name__ == "__main__":
    unittest.main()
