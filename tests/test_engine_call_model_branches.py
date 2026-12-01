"""Test the provider branches and transport bounds in engine/call_model.py.

The OpenAI-compatible and Google reply shapes, the response size and JSON
bounds, the transport fault cleanup, and the Retry-After delay cap run the
real adapter code. The tests replace only the socket layer and the provider
table.
"""

import http.client
import importlib.util
import inspect
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
OPENAI_ENDPOINT = "https://api.openai.com/v1"
GOOGLE_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta"
SERVICE_UNAVAILABLE = 503
LARGE_RETRY_AFTER = "1000"
SMALL_RETRY_AFTER = "5"
OPENAI_INPUT_TOKENS = 13
OPENAI_OUTPUT_TOKENS = 5
GOOGLE_INPUT_TOKENS = 21
GOOGLE_OUTPUT_TOKENS = 8


def _load():
    spec = importlib.util.spec_from_file_location("call_model_branches", ENGINE_DIR / "call_model.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


call_model = _load()


def _config() -> dict:
    """Return a provider table with one OpenAI-compatible and one Google profile."""
    return {
        "active_provider": "openai",
        "providers": {
            "openai": {"protocol": "openai-compatible", "endpoint": OPENAI_ENDPOINT, "model": "gpt-model"},
            "google": {"protocol": "google", "endpoint": GOOGLE_ENDPOINT, "model": "gemini-model"},
        },
    }


class _BoundedResponse:
    """Open response whose read honors the byte limit like HTTPSResponse.read."""

    def __init__(self, raw: bytes, headers: dict | None = None):
        self.headers = headers if headers is not None else {}
        self._raw = raw
        self.limits: list[int] = []

    def read(self, limit: int = -1) -> bytes:
        self.limits.append(limit)
        return self._raw if limit < 0 else self._raw[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def _json_response(document: dict) -> _BoundedResponse:
    return _BoundedResponse(json.dumps(document).encode("utf-8"))


def _openai_reply(text: str) -> dict:
    return {
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": OPENAI_INPUT_TOKENS, "completion_tokens": OPENAI_OUTPUT_TOKENS},
    }


def _google_reply(parts: list) -> dict:
    return {
        "candidates": [{"content": {"role": "model", "parts": parts}}],
        "usageMetadata": {"promptTokenCount": GOOGLE_INPUT_TOKENS, "candidatesTokenCount": GOOGLE_OUTPUT_TOKENS},
    }


def _call(responses: list, provider: str = "openai", sent: list | None = None, sleeps: list | None = None):
    """Run call_model_with_usage against scripted open_https results."""
    requests = sent if sent is not None else []
    delays = sleeps if sleeps is not None else []

    def fake_open_https(request, timeout):
        del timeout
        requests.append(request)
        result = responses.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result

    environment = {"MODEL_API_KEY": "synthetic", "MODEL_PROVIDER": provider}
    with (
        patch.dict("os.environ", environment, clear=False),
        patch.object(call_model, "_load_config", return_value=_config()),
        patch.object(call_model, "open_https", fake_open_https),
        patch.object(call_model.time, "sleep", delays.append),
    ):
        return call_model.call_model_with_usage("p", "PR", "c")


class OpenAICompatibleTest(unittest.TestCase):
    """An OpenAI-compatible reply yields the first choice text and its usage."""

    def test_openai_reply_text_usage(self):
        sent = []
        text, usage = _call([_json_response(_openai_reply("openai reply"))], sent=sent)
        self.assertEqual(text, "openai reply")
        self.assertEqual(
            usage,
            {
                "provider": "openai",
                "model": "gpt-model",
                "input_tokens": OPENAI_INPUT_TOKENS,
                "output_tokens": OPENAI_OUTPUT_TOKENS,
            },
        )
        self.assertEqual(sent[0].url, f"{OPENAI_ENDPOINT}/chat/completions")

    def test_openai_empty_choices_fail(self):
        with self.assertRaisesRegex(call_model.ProviderError, "no text content"):
            _call([_json_response({"choices": []})])

    def test_openai_missing_message_fails(self):
        with self.assertRaisesRegex(call_model.ProviderError, "no text content"):
            _call([_json_response({"choices": [{"text": "legacy completion"}]})])


class GoogleTest(unittest.TestCase):
    """A Google reply joins the text parts and drops every thought part."""

    def test_google_reply_text_usage(self):
        sent = []
        parts = [{"text": "first "}, {"text": "second"}]
        text, usage = _call([_json_response(_google_reply(parts))], provider="google", sent=sent)
        self.assertEqual(text, "first second")
        self.assertEqual(
            usage,
            {
                "provider": "google",
                "model": "gemini-model",
                "input_tokens": GOOGLE_INPUT_TOKENS,
                "output_tokens": GOOGLE_OUTPUT_TOKENS,
            },
        )
        self.assertEqual(sent[0].url, f"{GOOGLE_ENDPOINT}/models/gemini-model:generateContent")

    def test_google_thought_parts_dropped(self):
        parts = [{"text": "hidden plan", "thought": True}, {"text": "VERDICT: APPROVE"}]
        text, _usage = _call([_json_response(_google_reply(parts))], provider="google")
        self.assertEqual(text, "VERDICT: APPROVE")
        self.assertNotIn("hidden plan", text)

    def test_google_only_thoughts_fail(self):
        parts = [{"text": "hidden plan", "thought": True}]
        with self.assertRaisesRegex(call_model.ProviderError, "no text content"):
            _call([_json_response(_google_reply(parts))], provider="google")

    def test_google_missing_candidates_fail(self):
        with self.assertRaisesRegex(call_model.ProviderError, "no text content"):
            _call([_json_response({"promptFeedback": {"blockReason": "SAFETY"}})], provider="google")


class ReadResponseTest(unittest.TestCase):
    """_read_response bounds the body size and rejects malformed bodies."""

    def test_oversized_body_is_rejected(self):
        response = _BoundedResponse(b"x" * (call_model.MAX_RESPONSE_BYTES + 1))
        with self.assertRaisesRegex(call_model.ProviderError, "exceeds the configured limit"):
            call_model._read_response(response)
        self.assertEqual(response.limits, [call_model.MAX_RESPONSE_BYTES + 1])

    def test_limit_sized_body_is_accepted(self):
        prefix, suffix = b'{"a":"', b'"}'
        padding = b"x" * (call_model.MAX_RESPONSE_BYTES - len(prefix) - len(suffix))
        response = _BoundedResponse(prefix + padding + suffix)
        self.assertEqual(len(call_model._read_response(response)["a"]), len(padding))

    def test_declared_oversize_is_rejected(self):
        response = _BoundedResponse(b"{}", {"Content-Length": str(call_model.MAX_RESPONSE_BYTES + 1)})
        with self.assertRaisesRegex(call_model.ProviderError, "exceeds the configured limit"):
            call_model._read_response(response)
        self.assertEqual(response.limits, [])

    def test_negative_length_is_rejected(self):
        response = _BoundedResponse(b"{}", {"Content-Length": "-1"})
        with self.assertRaisesRegex(call_model.ProviderError, "exceeds the configured limit"):
            call_model._read_response(response)

    def test_non_numeric_length_is_rejected(self):
        response = _BoundedResponse(b"{}", {"Content-Length": "abc"})
        with self.assertRaisesRegex(call_model.ProviderError, "invalid length"):
            call_model._read_response(response)

    def test_malformed_json_is_rejected(self):
        for raw in (b"{not json", b"\xff\xfe"):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(call_model.ProviderError, "not valid JSON"):
                    call_model._read_response(_BoundedResponse(raw))

    def test_non_object_json_is_rejected(self):
        with self.assertRaisesRegex(call_model.ProviderError, "not an object"):
            call_model._read_response(_BoundedResponse(b"[1, 2]"))


class _FaultingConnection:
    """HTTPSConnection stand-in that fails at one transport stage."""

    created: list = []

    def __init__(self, host, port=None, timeout=None):
        del host, port, timeout
        self.closed = False
        self.fault: BaseException | None = None
        self.fault_stage = ""
        _FaultingConnection.created.append(self)

    def set_tunnel(self, host, port=None, headers=None):
        del host, port, headers

    def request(self, method, target, body=None, headers=None):
        del method, target, body, headers
        if self.fault_stage == "request":
            raise self.fault

    def getresponse(self):
        raise self.fault

    def close(self):
        self.closed = True


class TransportFaultTest(unittest.TestCase):
    """open_https closes the connection and raises URLError on a transport fault."""

    def setUp(self):
        _FaultingConnection.created = []
        patcher = patch.object(call_model.http.client, "HTTPSConnection", self.connection_factory)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fault: BaseException = OSError("reset")
        self.stage = "request"

    def connection_factory(self, host, port=None, timeout=None):
        connection = _FaultingConnection(host, port, timeout)
        connection.fault = self.fault
        connection.fault_stage = self.stage
        return connection

    def open(self):
        request = call_model.ProviderRequest(f"{OPENAI_ENDPOINT}/chat/completions", b"{}", {}, "POST")
        with patch.dict("os.environ", {}, clear=True):
            return call_model.open_https(request, timeout=5)

    def test_request_oserror_closes_connection(self):
        with self.assertRaises(URLError):
            self.open()
        self.assertTrue(_FaultingConnection.created[0].closed)

    def test_response_http_exception_closes(self):
        self.fault = http.client.RemoteDisconnected("closed")
        self.stage = "response"
        with self.assertRaises(URLError):
            self.open()
        self.assertTrue(_FaultingConnection.created[0].closed)

    def test_transport_fault_is_provider_error(self):
        with self.assertRaisesRegex(call_model.ProviderError, "network request failed"):
            _call([URLError(OSError("reset"))])


class RetryDelayTest(unittest.TestCase):
    """_retry_delay_seconds honors Retry-After up to MAX_RETRY_DELAY_SECONDS."""

    def test_numeric_retry_after_is_used(self):
        self.assertEqual(call_model._retry_delay_seconds(SMALL_RETRY_AFTER), float(SMALL_RETRY_AFTER))

    def test_large_retry_after_is_capped(self):
        self.assertEqual(call_model._retry_delay_seconds(LARGE_RETRY_AFTER), call_model.MAX_RETRY_DELAY_SECONDS)

    def test_unusable_header_uses_jitter(self):
        with patch.object(call_model.random, "uniform", return_value=call_model.RETRY_DELAY_JITTER_SECONDS):
            for header in (None, "-1", "Wed, 21 Oct 2026 07:28:00 GMT"):
                with self.subTest(header=header):
                    self.assertEqual(
                        call_model._retry_delay_seconds(header),
                        call_model.RETRY_DELAY_SECONDS + call_model.RETRY_DELAY_JITTER_SECONDS,
                    )

    def test_retry_sleeps_capped_header_delay(self):
        busy = HTTPError(OPENAI_ENDPOINT, SERVICE_UNAVAILABLE, "busy", {"Retry-After": LARGE_RETRY_AFTER}, None)
        sleeps = []
        text, _usage = _call([busy, _json_response(_openai_reply("after retry"))], sleeps=sleeps)
        self.assertEqual(text, "after retry")
        self.assertEqual(sleeps, [call_model.MAX_RETRY_DELAY_SECONDS])


class CallModelEntryTest(unittest.TestCase):
    """call_model is the run_eval --model-call target and returns the reply text."""

    def test_call_model_matches_eval_call(self):
        parameters = list(inspect.signature(call_model.call_model).parameters)
        self.assertEqual(parameters, ["system_prompt", "mode", "case_text"])
        sent = []
        responses = [_json_response(_openai_reply("entry reply"))]

        def fake_open_https(request, timeout):
            del timeout
            sent.append(request)
            return responses.pop(0)

        with (
            patch.dict("os.environ", {"MODEL_API_KEY": "synthetic", "MODEL_PROVIDER": "openai"}, clear=False),
            patch.object(call_model, "_load_config", return_value=_config()),
            patch.object(call_model, "open_https", fake_open_https),
        ):
            # run_eval.run_live passes the three arguments positionally.
            reply = call_model.call_model("system policy", "PR", "case text")
        self.assertEqual(reply, "entry reply")
        body = json.loads(sent[0].data.decode("utf-8"))
        self.assertTrue(body["messages"][0]["content"].startswith("system policy"))
        self.assertTrue(body["messages"][1]["content"].startswith("case text"))


if __name__ == "__main__":
    unittest.main()
