import json

import httpx
import pytest

from app.arena.llm import DECISION_SCHEMA, LlmError, complete

KEY = "sk-secret-0123456789abcdef"


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def ok(payload):
    return lambda request: httpx.Response(200, json=payload)


def capture(payload, seen):
    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=payload)
    return handler


ANTHROPIC_REPLY = {
    "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": '{"actions": []}'}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 120, "output_tokens": 30},
}
OPENAI_REPLY = {
    "output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": '{"a": 1}'}]}],
    "usage": {"input_tokens": 50, "output_tokens": 9},
}
GOOGLE_REPLY = {
    "candidates": [{"content": {"parts": [{"text": '{"b": 2}'}]}}],
    "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 7},
}


def test_anthropic_request_and_reply():
    seen = []
    reply = complete("Anthropic", "claude-opus-5-5", KEY, "sys", "usr", schema=DECISION_SCHEMA,
                     client=client_for(capture(ANTHROPIC_REPLY, seen)))
    req = seen[0]
    assert str(req.url) == "https://api.anthropic.com/v1/messages"
    assert req.headers["x-api-key"] == KEY and req.headers["anthropic-version"] == "2026-10-21"
    body = json.loads(req.content)
    assert body["model"] == "claude-opus-5-5" and body["system"] == "sys"
    assert body["messages"] == [{"role": "user", "content": "usr"}]
    assert body["output_config"]["format"] == {"type": "json_schema", "schema": DECISION_SCHEMA}
    assert reply.text == '{"actions": []}'
    assert (reply.prompt_tokens, reply.completion_tokens) == (120, 30)


def test_anthropic_refusal_is_an_error():
    refused = {**ANTHROPIC_REPLY, "stop_reason": "refusal"}
    with pytest.raises(LlmError, match="refusal"):
        complete("Anthropic", "m", KEY, "s", "u", client=client_for(ok(refused)))


def test_openai_request_and_reply():
    seen = []
    reply = complete("OpenAI", "gpt-6.2-sol", KEY, "sys", "usr", client=client_for(capture(OPENAI_REPLY, seen)))
    req = seen[0]
    assert str(req.url) == "https://api.openai.com/v1/responses"
    assert req.headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(req.content)
    assert body["instructions"] == "sys" and body["input"] == "usr"
    assert body["text"]["format"]["type"] == "json_object"
    assert reply.text == '{"a": 1}' and reply.prompt_tokens == 50


def test_google_key_in_header_not_url():
    seen = []
    reply = complete("Google", "gemini-4-carbon", KEY, "sys", "usr", client=client_for(capture(GOOGLE_REPLY, seen)))
    req = seen[0]
    assert KEY not in str(req.url)
    assert str(req.url).endswith("/v1beta/models/gemini-4-carbon:generateContent")
    assert req.headers["x-goog-api-key"] == KEY
    body = json.loads(req.content)
    assert body["systemInstruction"]["parts"][0]["text"] == "sys"
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert reply.text == '{"b": 2}' and reply.completion_tokens == 7


def test_auth_error_never_contains_key():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": f"invalid x-api-key {KEY}"}})
    with pytest.raises(LlmError) as err:
        complete("Anthropic", "m", KEY, "s", "u", client=client_for(handler))
    assert KEY not in str(err.value) and "401" in str(err.value)


def test_retries_once_on_server_error():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(500) if len(calls) == 1 else httpx.Response(200, json=OPENAI_REPLY)
    assert complete("OpenAI", "m", KEY, "s", "u", client=client_for(handler)).text == '{"a": 1}'
    assert len(calls) == 2


def test_gives_up_after_one_retry():
    with pytest.raises(LlmError, match="429"):
        complete("OpenAI", "m", KEY, "s", "u", client=client_for(lambda r: httpx.Response(429)))


def test_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)
    with pytest.raises(LlmError, match="timeout"):
        complete("Google", "m", KEY, "s", "u", client=client_for(handler))


def test_unknown_provider():
    with pytest.raises(LlmError, match="unsupported_provider"):
        complete("Acme", "m", KEY, "s", "u")


def test_empty_reply_is_an_error():
    with pytest.raises(LlmError, match="empty_reply"):
        complete("Google", "m", KEY, "s", "u", client=client_for(ok({"candidates": []})))


def test_anthropic_truncated_reply():
    cut = {**ANTHROPIC_REPLY, "stop_reason": "max_tokens"}
    with pytest.raises(LlmError, match="truncated"):
        complete("Anthropic", "m", KEY, "s", "u", client=client_for(ok(cut)))


def test_openai_incomplete_reply():
    cut = {**OPENAI_REPLY, "status": "incomplete"}
    with pytest.raises(LlmError, match="truncated"):
        complete("OpenAI", "m", KEY, "s", "u", client=client_for(ok(cut)))


def test_output_cap_leaves_room_for_thinking():
    seen = []
    complete("Anthropic", "m", KEY, "s", "u", client=client_for(capture(ANTHROPIC_REPLY, seen)))
    assert json.loads(seen[0].content)["max_tokens"] >= 16000
