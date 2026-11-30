"""Provider adapters. Plain HTTP so every provider has the same shape and keys only travel in headers."""

import time
from dataclasses import dataclass, field

import httpx

from app.arena.crypto import redact

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2026-10-21"
OPENAI_URL = "https://api.openai.com/v1/responses"
GOOGLE_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Thinking counts against the cap on current models; only generated tokens are billed.
MAX_OUTPUT_TOKENS = 16000
RETRY_STATUSES = {429, 500, 502, 503, 504}
RETRY_DELAY = 1.0

# The decision an agent returns. Bounds (percent 1-100, at most 5 actions) are checked in code,
# because providers' JSON schema support does not cover numeric or array limits uniformly.
DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "side": {"type": "string", "enum": ["buy", "sell"]},
                    "percent": {"type": "number"},
                },
                "required": ["symbol", "side", "percent"],
                "additionalProperties": False,
            },
        },
        "rationale": {"type": "string"},
        "lesson": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    },
    "required": ["actions", "rationale", "lesson"],
    "additionalProperties": False,
}


class LlmError(Exception):
    """A failed call. The message never contains the API key."""


@dataclass(frozen=True)
class LlmReply:
    text: str
    prompt_tokens: int | None
    completion_tokens: int | None
    raw: dict = field(repr=False)


def _anthropic(model, key, system, user, schema):
    body = {"model": model, "max_tokens": MAX_OUTPUT_TOKENS, "system": system,
            "messages": [{"role": "user", "content": user}], "output_config": {"effort": "low"}}
    if schema is not None:
        body["output_config"]["format"] = {"type": "json_schema", "schema": schema}
    headers = {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
    return ANTHROPIC_URL, headers, body


def _anthropic_reply(data):
    if data.get("stop_reason") == "refusal":
        raise LlmError("refusal")
    if data.get("stop_reason") == "max_tokens":
        raise LlmError("truncated")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    usage = data.get("usage", {})
    return text, usage.get("input_tokens"), usage.get("output_tokens")


def _openai(model, key, system, user, schema):
    body = {"model": model, "instructions": system, "input": user, "max_output_tokens": MAX_OUTPUT_TOKENS,
            "text": {"format": {"type": "json_object"}}}
    return OPENAI_URL, {"Authorization": f"Bearer {key}"}, body


def _openai_reply(data):
    if data.get("status") == "incomplete":
        raise LlmError("truncated")
    text = "".join(c.get("text", "") for item in data.get("output", []) if item.get("type") == "message"
                   for c in item.get("content", []) if c.get("type") == "output_text")
    usage = data.get("usage", {})
    return text, usage.get("input_tokens"), usage.get("output_tokens")


def _google(model, key, system, user, schema):
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": MAX_OUTPUT_TOKENS}}
    return GOOGLE_URL.format(model=model), {"x-goog-api-key": key}, body


def _google_reply(data):
    candidates = data.get("candidates") or [{}]
    parts = candidates[0].get("content", {}).get("parts", [])
    usage = data.get("usageMetadata", {})
    return "".join(p.get("text", "") for p in parts), usage.get("promptTokenCount"), usage.get("candidatesTokenCount")


PROVIDERS = {
    "Anthropic": (_anthropic, _anthropic_reply),
    "OpenAI": (_openai, _openai_reply),
    "Google": (_google, _google_reply),
}


def complete(provider: str, model_code: str, api_key: str, system: str, user: str, *,
             schema: dict | None = None, client: httpx.Client | None = None, timeout: float = 60) -> LlmReply:
    if provider not in PROVIDERS:
        raise LlmError("unsupported_provider")
    build, parse = PROVIDERS[provider]
    url, headers, body = build(model_code, api_key, system, user, schema)
    own_client = client is None
    http = client or httpx.Client(timeout=timeout)
    try:
        response = _post(http, url, headers, body, api_key)
    finally:
        if own_client:
            http.close()
    data = response.json()
    text, prompt_tokens, completion_tokens = parse(data)
    if not text.strip():
        raise LlmError("empty_reply")
    return LlmReply(text, prompt_tokens, completion_tokens, data)


def _post(http: httpx.Client, url: str, headers: dict, body: dict, api_key: str) -> httpx.Response:
    for attempt in range(2):
        try:
            response = http.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise LlmError("timeout") from exc
        except httpx.HTTPError as exc:
            raise LlmError(redact(f"connection_error: {type(exc).__name__}", api_key)) from exc
        if response.status_code in RETRY_STATUSES and attempt == 0:
            time.sleep(RETRY_DELAY)
            continue
        if response.status_code >= 400:
            raise LlmError(redact(f"http_{response.status_code}: {_error_message(response)}", api_key))
        return response
    raise AssertionError("unreachable")


def _error_message(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
        message = error.get("message", "") if isinstance(error, dict) else str(error)
    except ValueError:
        message = ""
    return message[:300]
