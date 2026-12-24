#!/usr/bin/env python3
"""Call the configured provider for one persona review.

Ported from `abuzucom/foucault` `ci/call_model.py`. The engine version
reports token usage and accepts a provider name from MODEL_PROVIDER.
"""

from __future__ import annotations

import base64
import http.client
import io
import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, NamedTuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import getproxies, proxy_bypass

CONFIG_PATH = Path(__file__).with_name("model_providers.json")
# Usage field names per protocol: (container key, input key, output key).
# An empty container key reads the fields from the top-level response.
USAGE_FIELDS = {
    "ollama": ("", "prompt_eval_count", "eval_count"),
    "openai-compatible": ("usage", "prompt_tokens", "completion_tokens"),
    "anthropic": ("usage", "input_tokens", "output_tokens"),
    "google": ("usageMetadata", "promptTokenCount", "candidatesTokenCount"),
}
MAX_INPUT_CHARS = 4_000_000
MAX_RESPONSE_BYTES = 1_000_000
REQUEST_TIMEOUT_SECONDS = 360
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
RETRY_DELAY_SECONDS = 2
RETRY_DELAY_JITTER_SECONDS = 2
MAX_RETRY_DELAY_SECONDS = 30
# Code and JSON-escaped text average more than three characters per token
# in common tokenizers. This estimate therefore overcounts.
CHARS_PER_TOKEN_ESTIMATE = 3
# 413 always reports an oversized request. Providers also use 400 for
# context overflow, but 400 covers every malformed request too. A 400 counts
# as overflow only when its body names the context or token limit.
PAYLOAD_TOO_LARGE_STATUS_CODE = 413
BAD_REQUEST_STATUS_CODE = 400
MAX_ERROR_BODY_BYTES = 4096
# Phrases from the OpenAI, Anthropic, Google, and Ollama overflow errors.
# Each phrase names a context or prompt limit. A bare field name such as
# "token count" also appears in malformed-parameter errors and would send
# the diff to the large model for an unrelated rejection.
CONTEXT_OVERFLOW_MARKERS = (
    "context length",
    "context_length",
    "context window",
    "context size",
    "available context size",
    "maximum context",
    "prompt is too long",
    "prompt too long",
    "too many tokens",
    "input length exceeds",
)
# The workflow reads this exit code as "no configured model can hold the
# review input" and records a NEEDS-HUMAN verdict instead of failing.
CAPACITY_EXIT_CODE = 3
# The stop reason each protocol reports for a reply cut at the output token limit.
TRUNCATION_STOP_REASONS = {
    "ollama": "length",
    "openai-compatible": "length",
    "anthropic": "max_tokens",
    "google": "MAX_TOKENS",
}
# The response list and the field that hold the Google stop reason.
STOP_FIELDS_GOOGLE = ("candidates", "finishReason")
ALLOWED_PROTOCOLS = {"ollama", "openai-compatible", "anthropic", "google"}
# Temperature 0 still lets a provider sample differently between runs. Ollama,
# OpenAI-compatible, and Google requests carry this fixed seed. The Anthropic
# Messages API takes no seed parameter.
REVIEW_SEED = 20261121
ALLOWED_ENDPOINTS = {
    "https://ollama.com/api",
    "https://api.openai.com/v1",
    "https://api.anthropic.com/v1",
    "https://generativelanguage.googleapis.com/v1beta",
}
ENDPOINTS_BY_PROTOCOL = {
    "ollama": "https://ollama.com/api",
    "openai-compatible": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "google": "https://generativelanguage.googleapis.com/v1beta",
}
# Every review response must satisfy the report contract in sections 1, 6,
# and 9 of the loaded policy. Ten consecutive review runs before this
# constant failed the response validator on first-person openers, so the
# policy wording alone did not hold. The suffix repeats the binding parts
# unchanged in the trusted system channel.
REPORT_FORMAT_SUFFIX = (
    "\n\nReport format contract:\n"
    "- Open the report body with the **Mode:** line. Never open the report "
    "with a first-person sentence, a plan statement, or a review "
    "announcement.\n"
    "- Omit process narration from every part of the report. First-person "
    "openers, walkthrough steps, and self-directed questions are process "
    "narration.\n"
    "- State coverage on two lines directly after the **Mode:** line. The "
    "first line starts `Scope:` and lists the reviewed material as nouns. "
    "The second line starts `Unseen:` and lists the material outside the "
    "review as nouns. Write no coverage sentence anywhere else. Open the "
    "report with these three lines:\n"
    "  **Mode:** <mode>\n"
    "  Scope: <noun list>\n"
    "  Unseen: <noun list>\n"
    "- Between the coverage lines and the VERDICT line, write only finding "
    "blocks and the sections the loaded policy requires for the mode.\n"
    "- A finding block reports one defect in the code that the author must "
    "change. Its Fix: line states that required change.\n"
    "- Finding blocks are not a place for notes, observations, reasoning, "
    "confirmations that code is correct, or remarks that need no change. "
    "Leave every such thought out of the report. Never turn a thought into "
    "a finding block to keep it.\n"
    "- When no defect needs a change, write no finding block and send an "
    "empty findings array. A clean report is a valid report.\n"
    "- End the report with exactly two consecutive lines at column zero. "
    "The first line starts `VERDICT:`. The second line starts "
    "`VERDICT_JSON:` and ends after the JSON object. Write no blank line, "
    "no code fence, and no other character between the two lines, and no "
    "line after the JSON object.\n"
)


# Models weight the last instruction they read. This trusted note follows the
# review envelope in the user message, outside REVIEW_TARGET.
REPORT_REMINDER = (
    "\n\nEngine reminder, outside REVIEW_TARGET: open the report with the "
    "**Mode:**, Scope:, and Unseen: lines. End it with the VERDICT line and "
    "the VERDICT_JSON line.\n"
)
# A provider profile can carry a format_note for one model. The note joins
# the trusted system prompt of that profile only.
MAX_FORMAT_NOTE_CHARS = 1000


class ProviderError(RuntimeError):
    """Report a provider failure without exposing request or response data."""


class InputTooLargeError(ProviderError):
    """Report review input that exceeds every configured model budget."""


class ContextOverflowError(ProviderError):
    """Report a provider rejection that a larger context window can avoid."""


HTTPS_DEFAULT_PORT = 443
# Statuses from this value up fail the request. A 3xx redirect fails too.
# The transport sends each request to the configured URL only.
HTTP_ERROR_STATUS = 300


class ProviderRequest(NamedTuple):
    """Hold the HTTPS URL, JSON body, headers, and method of one provider call."""

    url: str
    data: bytes
    headers: dict[str, str]
    method: str = "POST"


class RetryTurn(NamedTuple):
    """Hold the rejected reply of the previous attempt and the note that names its rejection.

    A retry that repeats the first request cannot correct a reply the model
    no longer holds. The reply returns as the model's own turn, and the
    note follows it as the final user turn.
    """

    reply: str
    note: str


class HTTPSResponse:
    """Expose one provider response and close its connection on exit."""

    def __init__(self, response: http.client.HTTPResponse, connection: http.client.HTTPSConnection):
        self.headers = response.headers
        self._response = response
        self._connection = connection

    def read(self, limit: int = -1) -> bytes:
        """Return at most limit body bytes."""
        return self._response.read(limit)

    def __enter__(self) -> HTTPSResponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        self._connection.close()


def _proxy_tunnel(host: str, url_port: int | None) -> tuple[str, int | None, dict[str, str]] | None:
    """Return the HTTPS_PROXY host, port, and CONNECT headers, or None for a direct call.

    urllib honored HTTPS_PROXY and NO_PROXY. This transport keeps both. A
    URL that names a port checks NO_PROXY with host:port, as urllib did. A
    proxy URL with a user and a password adds a Basic proxy authorization
    header.
    """
    proxy = getproxies().get("https")
    bypass_host = host if url_port is None else f"{host}:{url_port}"
    if not proxy or proxy_bypass(bypass_host):
        return None
    parts = urlsplit(proxy if "://" in proxy else f"http://{proxy}")
    if not parts.hostname:
        raise ProviderError("HTTPS_PROXY names no host. Set it to http://<host>:<port>.")
    headers = {}
    if parts.username and parts.password:
        credentials = f"{unquote(parts.username)}:{unquote(parts.password)}"
        headers["Proxy-Authorization"] = "Basic " + base64.b64encode(credentials.encode()).decode("ascii")
    return parts.hostname, parts.port, headers


def _connect(host: str, url_port: int | None, timeout: float) -> http.client.HTTPSConnection:
    """Return a TLS connection to host, through the HTTPS proxy when one applies.

    The CONNECT request travels in plain text to the proxy. TLS to host
    starts inside the tunnel.
    """
    port = url_port or HTTPS_DEFAULT_PORT
    tunnel = _proxy_tunnel(host, url_port)
    if tunnel is None:
        return http.client.HTTPSConnection(host, port, timeout=timeout)
    proxy_host, proxy_port, proxy_headers = tunnel
    connection = http.client.HTTPSConnection(proxy_host, proxy_port, timeout=timeout)
    connection.set_tunnel(host, port, headers=proxy_headers or None)
    return connection


def open_https(request: ProviderRequest, timeout: float) -> HTTPSResponse:
    """Send one request over HTTPS and return the open response.

    Any scheme but HTTPS fails before a connection opens. A network failure
    raises URLError. A 3xx, 4xx, or 5xx status raises HTTPError with a
    bounded copy of the body.
    """
    parts = urlsplit(request.url)
    host = parts.hostname
    if parts.scheme != "https" or not host:
        raise ProviderError("provider requests use HTTPS only")
    connection = _connect(host, parts.port, timeout)
    target = parts.path or "/"
    if parts.query:
        target = f"{target}?{parts.query}"
    try:
        connection.request(request.method, target, body=request.data, headers=request.headers)
        response = connection.getresponse()
    except (OSError, http.client.HTTPException) as error:
        connection.close()
        raise URLError(error) from error
    if response.status < HTTP_ERROR_STATUS:
        return HTTPSResponse(response, connection)
    try:
        body = response.read(MAX_ERROR_BODY_BYTES)
    finally:
        connection.close()
    raise HTTPError(request.url, response.status, response.reason, response.headers, io.BytesIO(body))


def _read_text_from_env(name: str) -> str:
    path_text = os.environ.get(name)
    if not path_text:
        raise ProviderError(f"missing {name}")
    path = Path(path_text)
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ProviderError(f"cannot read {name}") from error


def _load_config() -> dict[str, Any]:
    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ProviderError("provider configuration is unreadable") from error
    if not isinstance(config, dict):
        raise ProviderError("provider configuration is not an object")
    return config


def _validate_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise ProviderError("provider endpoint must use HTTPS without credentials")
    if parsed.query or parsed.fragment or not parsed.netloc:
        raise ProviderError("provider endpoint contains unsupported URL fields")
    normalized = endpoint.rstrip("/")
    if normalized not in ALLOWED_ENDPOINTS:
        raise ProviderError("provider endpoint is not allowlisted")
    return normalized


def _load_profile(provider_name: str | None = None) -> dict[str, Any]:
    config = _load_config()
    if provider_name is None:
        provider_name = config.get("active_provider")
    providers = config.get("providers")
    if not isinstance(provider_name, str) or not isinstance(providers, dict):
        raise ProviderError("provider configuration has an invalid registry")
    profile = providers.get(provider_name)
    if not isinstance(profile, dict):
        raise ProviderError("active provider is not configured")
    protocol = profile.get("protocol")
    endpoint = profile.get("endpoint")
    model = profile.get("model")
    if protocol not in ALLOWED_PROTOCOLS:
        raise ProviderError("provider protocol is not allowlisted")
    if not isinstance(endpoint, str) or not isinstance(model, str) or not model:
        raise ProviderError("provider profile is incomplete")
    if len(model) > 200 or any(ord(character) < 32 for character in model):
        raise ProviderError("provider model is invalid")
    profile = dict(profile)
    normalized_endpoint = _validate_endpoint(endpoint)
    if normalized_endpoint != ENDPOINTS_BY_PROTOCOL[protocol]:
        raise ProviderError("provider endpoint does not match its protocol")
    profile["endpoint"] = normalized_endpoint
    profile["name"] = provider_name
    return profile


def format_note(profile: dict[str, Any]) -> str:
    """Return the profile's validated format note, or an empty string when unset."""
    note = profile.get("format_note")
    if note is None:
        return ""
    if not isinstance(note, str) or not note or len(note) > MAX_FORMAT_NOTE_CHARS:
        raise ProviderError(f"provider format_note must hold 1 to {MAX_FORMAT_NOTE_CHARS} characters")
    if any(not (character == "\n" or " " <= character <= "~") for character in note):
        raise ProviderError("provider format_note must be printable ASCII")
    return note


def reasoning_enabled(profile: dict[str, Any]) -> bool:
    """Return whether the profile asks the provider for a separate reasoning channel.

    The report contract forbids deliberation in the report. A model
    without a reasoning channel can store its notes in finding blocks
    instead. The provider returns the reasoning apart from the reply, and
    the adapter reads the reply alone. Reasoning tokens count against
    max_output_tokens. Only the Ollama request carries the setting.
    """
    if "reasoning" not in profile:
        return False
    enabled = profile["reasoning"]
    if not isinstance(enabled, bool):
        raise ProviderError("provider reasoning must be true or false")
    if enabled and profile["protocol"] != "ollama":
        raise ProviderError("provider reasoning is supported for the ollama protocol only")
    return enabled


def _input_budget(profile: dict[str, Any]) -> int | None:
    """Return the profile's input token budget, or None when unset."""
    budget = profile.get("max_input_tokens")
    if budget is None:
        return None
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 1:
        raise ProviderError("provider max_input_tokens is invalid")
    return budget


def _fits(profile: dict[str, Any], estimated_tokens: int) -> bool:
    budget = _input_budget(profile)
    return budget is None or estimated_tokens <= budget


def _large_profile() -> dict[str, Any] | None:
    """Return the configured large-input profile, or None when absent."""
    name = _load_config().get("large_input_provider")
    if name is None:
        return None
    if not isinstance(name, str) or not name:
        raise ProviderError("large_input_provider is invalid")
    return _load_profile(name)


def estimate_tokens(system_prompt: str, case_text: str) -> int:
    """Return a conservative token estimate for one review request."""
    characters = len(system_prompt) + len(case_text)
    return -(-characters // CHARS_PER_TOKEN_ESTIMATE)


def _requested_provider() -> str | None:
    """Return the MODEL_PROVIDER name, or None to use the active provider."""
    return os.environ.get("MODEL_PROVIDER") or None


def select_profile(estimated_tokens: int) -> dict[str, Any]:
    """Return the requested profile when the input fits, else the large one.

    MODEL_PROVIDER names the requested profile. Without it the table's
    active_provider applies. A profile without max_input_tokens has no
    pre-check.
    """
    active = _load_profile(_requested_provider())
    if _fits(active, estimated_tokens):
        return active
    large = _large_profile()
    if large is not None and _fits(large, estimated_tokens):
        return large
    raise InputTooLargeError(f"review input of about {estimated_tokens} tokens exceeds every configured model budget")


def _headers(protocol: str, api_key: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if protocol in {"ollama", "openai-compatible"}:
        headers["Authorization"] = f"Bearer {api_key}"
    elif protocol == "anthropic":
        headers["x-api-key"] = api_key
        headers["anthropic-version"] = "2023-06-01"
    else:
        headers["x-goog-api-key"] = api_key
    return headers


def _conversation(case_text: str, retry: RetryTurn | None) -> list[dict[str, str]]:
    """Return the turns after the system prompt.

    The first request holds the review case alone. A retry adds the
    rejected reply as the assistant turn and the rejection note as the last
    user turn. Each user turn ends with the engine reminder, so the last
    text the model reads names the report contract. A reply cut before any
    report text is blank, and providers reject a blank assistant turn. The
    note then joins the single user turn.
    """
    if retry is not None and not retry.reply.strip():
        return [{"role": "user", "content": f"{case_text}\n\n{retry.note}{REPORT_REMINDER}"}]
    turns = [{"role": "user", "content": case_text + REPORT_REMINDER}]
    if retry is not None:
        turns.append({"role": "assistant", "content": retry.reply})
        turns.append({"role": "user", "content": retry.note + REPORT_REMINDER})
    return turns


def _message_payload(system_prompt: str, turns: list[dict[str, str]]) -> list[dict[str, str]]:
    return [{"role": "system", "content": system_prompt}, *turns]


def _google_contents(turns: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Return the turns in the Google content form, which names the assistant role model."""
    return [
        {"role": "model" if turn["role"] == "assistant" else "user", "parts": [{"text": turn["content"]}]}
        for turn in turns
    ]


def _build_request(
    profile: dict[str, Any], system_prompt: str, case_text: str, api_key: str, retry: RetryTurn | None = None
) -> ProviderRequest:
    protocol = profile["protocol"]
    model = profile["model"]
    max_tokens = profile.get("max_output_tokens", 8192)
    note = format_note(profile)
    if note:
        system_prompt = f"{system_prompt}\n{note}"
    reasoning = reasoning_enabled(profile)
    turns = _conversation(case_text, retry)
    messages = _message_payload(system_prompt, turns)
    if protocol == "ollama":
        url = f"{profile['endpoint']}/chat"
        body = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": reasoning,
            "options": {"temperature": 0, "seed": REVIEW_SEED, "num_predict": max_tokens},
        }
    elif protocol == "openai-compatible":
        url = f"{profile['endpoint']}/chat/completions"
        body = {
            "model": model,
            "messages": messages,
            "stream": False,
            "temperature": 0,
            "seed": REVIEW_SEED,
            "max_tokens": max_tokens,
        }
    elif protocol == "anthropic":
        url = f"{profile['endpoint']}/messages"
        body = {
            "model": model,
            "system": system_prompt,
            "messages": turns,
            "max_tokens": max_tokens,
            "temperature": 0,
        }
    else:
        encoded_model = quote(model, safe="")
        url = f"{profile['endpoint']}/models/{encoded_model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": _google_contents(turns),
            "generationConfig": {
                "temperature": 0,
                "seed": REVIEW_SEED,
                "maxOutputTokens": max_tokens,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
    serialized = json.dumps(body, ensure_ascii=True, separators=(",", ":"))
    return ProviderRequest(url, serialized.encode("utf-8"), _headers(protocol, api_key), "POST")


def _read_response(response: Any) -> dict[str, Any]:
    content_length = response.headers.get("Content-Length")
    if content_length:
        try:
            declared_length = int(content_length)
        except (TypeError, ValueError) as error:
            raise ProviderError("provider response has an invalid length") from error
        if declared_length < 0 or declared_length > MAX_RESPONSE_BYTES:
            raise ProviderError("provider response exceeds the configured limit")
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("provider response exceeds the configured limit")
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ProviderError("provider response is not valid JSON") from error
    if not isinstance(result, dict):
        raise ProviderError("provider response is not an object")
    return result


def _extract_text(protocol: str, result: dict[str, Any]) -> str:
    if protocol == "ollama":
        message = result.get("message")
        text = message.get("content") if isinstance(message, dict) else None
    elif protocol == "openai-compatible":
        choices = result.get("choices")
        first = choices[0] if isinstance(choices, list) and choices else None
        message = first.get("message") if isinstance(first, dict) else None
        text = message.get("content") if isinstance(message, dict) else None
    elif protocol == "anthropic":
        blocks = result.get("content")
        first = blocks[0] if isinstance(blocks, list) and blocks else None
        text = first.get("text") if isinstance(first, dict) else None
    else:
        candidates = result.get("candidates")
        first = candidates[0] if isinstance(candidates, list) and candidates else None
        content = first.get("content") if isinstance(first, dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            parts = []
        text_parts = [
            part["text"]
            for part in parts
            if isinstance(part, dict) and not part.get("thought") and isinstance(part.get("text"), str)
        ]
        text = "".join(text_parts) if text_parts else None
    if not isinstance(text, str) or not text.strip():
        raise ProviderError("provider response has no text content")
    return text


def _stop_reason(protocol: str, result: dict[str, Any]) -> object:
    """Return the provider's reason for ending the reply, or None when absent."""
    if protocol == "ollama":
        return result.get("done_reason")
    if protocol == "anthropic":
        return result.get("stop_reason")
    list_key, reason_key = ("choices", "finish_reason") if protocol == "openai-compatible" else STOP_FIELDS_GOOGLE
    items = result.get(list_key)
    first = items[0] if isinstance(items, list) and items else None
    return first.get(reason_key) if isinstance(first, dict) else None


def is_truncated(protocol: str, result: dict[str, Any]) -> bool:
    """Return whether the provider cut the reply at the output token limit."""
    return _stop_reason(protocol, result) == TRUNCATION_STOP_REASONS[protocol]


def _truncated_text(protocol: str, result: dict[str, Any]) -> str:
    """Return the text of a truncated reply, or an empty string when the cut left none.

    A reasoning model can spend the whole output cap before any report
    text. The engine then rejects the empty reply as truncated and retries,
    so the cut is no provider failure.
    """
    try:
        return _extract_text(protocol, result)
    except ProviderError:
        return ""


def _retry_delay_seconds(retry_after: str | None) -> float:
    """Return a bounded delay before the single retry.

    Honors a provider Retry-After header when present. Retry-After can also
    carry an HTTP date; float() rejects that form and falls back to the
    jittered default instead of parsing a date string.
    """
    if retry_after is not None:
        try:
            parsed = float(retry_after)
        except ValueError:
            parsed = None
        if parsed is not None and parsed >= 0:
            return min(parsed, MAX_RETRY_DELAY_SECONDS)
    return min(
        RETRY_DELAY_SECONDS + random.uniform(0, RETRY_DELAY_JITTER_SECONDS),
        MAX_RETRY_DELAY_SECONDS,
    )


def _is_context_overflow(error: HTTPError) -> bool:
    """Return whether a provider rejection reports context overflow.

    The body is read once with a byte bound and never logged or echoed.
    """
    if error.code == PAYLOAD_TOO_LARGE_STATUS_CODE:
        return True
    if error.code != BAD_REQUEST_STATUS_CODE:
        return False
    try:
        raw_body = error.read(MAX_ERROR_BODY_BYTES)
    except (OSError, ValueError):
        return False
    body = raw_body.decode("utf-8", errors="replace").casefold()
    return any(marker in body for marker in CONTEXT_OVERFLOW_MARKERS)


def _request_once(request: ProviderRequest) -> tuple[dict[str, Any], int | None, str | None]:
    try:
        with open_https(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return _read_response(response), None, None
    except HTTPError as error:
        if error.code in RETRYABLE_STATUS_CODES:
            retry_after = error.headers.get("Retry-After") if error.headers else None
            return {}, error.code, retry_after
        message = f"provider request failed with HTTP {error.code}"
        if _is_context_overflow(error):
            raise ContextOverflowError(message) from error
        raise ProviderError(message) from error
    except URLError as error:
        raise ProviderError("provider network request failed") from error
    except (OSError, ValueError) as error:
        raise ProviderError("provider response could not be read") from error


def _usage_count(container: dict[str, Any], key: str) -> int | None:
    """Return one non-negative integer usage count, or None."""
    value = container.get(key)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def extract_usage(profile: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Return the provider, model, and token counts of one response."""
    container_key, input_key, output_key = USAGE_FIELDS[profile["protocol"]]
    container = result.get(container_key) if container_key else result
    if not isinstance(container, dict):
        container = {}
    return {
        "provider": profile["name"],
        "model": profile["model"],
        "input_tokens": _usage_count(container, input_key),
        "output_tokens": _usage_count(container, output_key),
    }


def _send(
    profile: dict[str, Any], system_prompt: str, case_text: str, api_key: str, retry: RetryTurn | None = None
) -> tuple[str, dict[str, Any]]:
    """Return one profile's text and usage, retrying once on a transient status."""
    request = _build_request(profile, system_prompt, case_text, api_key, retry)
    for attempt in range(2):
        result, retry_status, retry_after = _request_once(request)
        if retry_status is None:
            protocol = profile["protocol"]
            usage = extract_usage(profile, result)
            if is_truncated(protocol, result):
                # The usage file carries the mark to the engine, which rejects the reply.
                return _truncated_text(protocol, result), {**usage, "truncated": True}
            return _extract_text(protocol, result), usage
        if attempt == 0:
            time.sleep(_retry_delay_seconds(retry_after))
    raise ProviderError("provider request failed after one retry")


def _send_large(
    profile: dict[str, Any], system_prompt: str, case_text: str, api_key: str, retry: RetryTurn | None = None
) -> tuple[str, dict[str, Any]]:
    """Return the large profile's response or report a capacity failure.

    No larger model exists. A context rejection here means the review
    exceeds every configured model and needs a recorded NEEDS-HUMAN.
    """
    try:
        return _send(profile, system_prompt, case_text, api_key, retry)
    except ContextOverflowError as error:
        raise InputTooLargeError("review input exceeds the large-input model context") from error


def call_model(system_prompt: str, mode: str, case_text: str) -> str:
    """Return the configured provider response for one review request."""
    text, _usage = call_model_with_usage(system_prompt, mode, case_text)
    return text


def call_model_with_usage(
    system_prompt: str, mode: str, case_text: str, retry: RetryTurn | None = None
) -> tuple[str, dict[str, Any]]:
    """Return the provider response and its token usage for one request.

    retry holds the rejected reply and the rejection note of the previous
    attempt. The request then carries both after the review case.
    """
    del mode
    policy_prompt = system_prompt
    system_prompt = system_prompt + REPORT_FORMAT_SUFFIX
    retry_chars = len(retry.reply) + len(retry.note) if retry is not None else 0
    if len(system_prompt) + len(case_text) + retry_chars > MAX_INPUT_CHARS:
        raise InputTooLargeError("review input exceeds the configured limit")
    api_key = os.environ.get("MODEL_API_KEY")
    if not api_key:
        raise ProviderError("MODEL_API_KEY is not configured")
    # Routing budgets measure the policy and the review case. The suffix is
    # a fixed contract note, and every profile's safety margin already
    # covers it.
    estimated_tokens = estimate_tokens(policy_prompt, case_text)
    profile = select_profile(estimated_tokens)
    large = _large_profile()
    if large is not None and large["name"] == profile["name"]:
        return _send_large(profile, system_prompt, case_text, api_key, retry)
    try:
        return _send(profile, system_prompt, case_text, api_key, retry)
    except ContextOverflowError as error:
        # The character estimate can undercount a dense tokenizer. A context
        # rejection gets one attempt on the large-input model. Without one,
        # the review exceeds every configured model.
        if large is None or not _fits(large, estimated_tokens):
            raise InputTooLargeError("review input exceeds every configured model context") from error
    return _send_large(large, system_prompt, case_text, api_key, retry)


def _retry_from_env() -> RetryTurn | None:
    """Return the retry turn that REJECTED_REPLY_FILE and REJECTION_NOTE_FILE name, or None.

    The engine sets both variables on a retry and neither on a first
    request. One variable without the other is a caller defect.
    """
    reply_set = bool(os.environ.get("REJECTED_REPLY_FILE"))
    note_set = bool(os.environ.get("REJECTION_NOTE_FILE"))
    if not reply_set and not note_set:
        return None
    if reply_set != note_set:
        raise ProviderError("REJECTED_REPLY_FILE and REJECTION_NOTE_FILE must both be set")
    return RetryTurn(_read_text_from_env("REJECTED_REPLY_FILE"), _read_text_from_env("REJECTION_NOTE_FILE"))


def _write_usage(usage: dict[str, Any]) -> None:
    """Write usage JSON to USAGE_FILE when the workflow sets it."""
    usage_path = os.environ.get("USAGE_FILE")
    if not usage_path:
        return
    try:
        Path(usage_path).write_text(json.dumps(usage, sort_keys=True), encoding="utf-8")
    except OSError as error:
        raise ProviderError("cannot write USAGE_FILE") from error


def main() -> int:
    """Run the adapter command used by the workflow."""
    try:
        response, usage = call_model_with_usage(
            _read_text_from_env("AUDIT_PROMPT_FILE"),
            "PR",
            _read_text_from_env("CASE_TEXT_FILE"),
            _retry_from_env(),
        )
        _write_usage(usage)
    except InputTooLargeError as error:
        print(f"model call skipped: {error}", file=sys.stderr)
        return CAPACITY_EXIT_CODE
    except ProviderError as error:
        print(f"model call failed: {error}. Check the provider table and MODEL_API_KEY.", file=sys.stderr)
        return 1
    print(response, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
