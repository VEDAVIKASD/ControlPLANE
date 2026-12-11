import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.providers.base import ProviderError
from gateway.providers.gemini import MODEL, GeminiProvider, completion
from ledger.audit import verify_chain
from tests.integration.test_gateway_roundtrip import _fetch_audit_events, _sqlite_engine


def native(*steps):
    return {
        "model": MODEL,
        "status": "completed",
        "steps": list(steps),
        "usage": {
            "total_input_tokens": 11,
            "total_output_tokens": 2,
            "total_thought_tokens": 3,
            "total_tokens": 16,
        },
    }


def test_native_request_and_signature_replay(monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "medium")
    provider = GeminiProvider()
    call = {
        "type": "function_call",
        "id": "call-a",
        "name": "issue_refund",
        "arguments": {"amount": 4},
    }
    msg = completion(
        native({"type": "thought", "signature": "opaque", "summary": "private"}, call),
        {"issue_refund"},
    )["choices"][0]["message"]
    body = provider.request_body(
        {
            "messages": [
                {"role": "user", "content": "Example"},
                msg,
                {"role": "tool", "tool_call_id": "call-a", "content": "ok"},
            ],
            "tools": [{"type": "function", "function": {"name": "issue_refund"}}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"schema": {"type": "object"}},
            },
            "temperature": 1,
            "top_p": 0.5,
            "cached_content": "ignored",
            "max_tokens": 9999,
        }
    )
    assert body["input"][1:3] == [{"type": "thought", "signature": "opaque"}, call]
    assert body["input"][3]["call_id"] == "call-a"
    assert body["response_format"]["schema"] == {"type": "object"}
    assert body["generation_config"] == {"thinking_level": "medium", "max_output_tokens": 1024}
    assert body["model"] == MODEL and body["store"] is False
    for field in ("temperature", "cached_content", "top_p", "private"):
        assert field not in json.dumps(body)


@pytest.mark.parametrize("tool_name", ["issue_refund", "unregistered_tool"])
def test_governed_gemini_roundtrip(tmp_path, monkeypatch, tool_name):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    outbound = []

    async def post(url, headers, body, timeout):
        assert url == "https://generativelanguage.googleapis.com/v1beta/interactions"
        outbound.append(body)
        return httpx.Response(
            200,
            json=native(
                {"type": "thought", "signature": "opaque", "summary": "private trace"},
                {"type": "model_output", "content": [{"type": "text", "text": "Ready."}]},
                {"type": "function_call", "id": "call-b", "name": tool_name, "arguments": {}},
            ),
        )

    monkeypatch.setattr("gateway.providers.gemini.post_completion", post)
    path = tmp_path / "ledger.db"
    app = create_app(provider=GeminiProvider(), engine=_sqlite_engine(path), run_migrations=True)
    with TestClient(app) as client:
        res = client.post(
            "/v1/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Example"}],
                "tools": [{"type": "function", "function": {"name": tool_name}}],
            },
        )
    assert res.status_code == 200
    result = res.json()
    assert result["usage"] == {
        "prompt_tokens": 11,
        "completion_tokens": 2,
        "thinking_tokens": 3,
        "total_tokens": 16,
    }
    assert ("tool_calls" in result["choices"][0]["message"]) == (tool_name == "issue_refund")
    assert "private trace" not in res.text
    events = asyncio.run(_fetch_audit_events(path))
    assert verify_chain(events) and len(outbound) == 1
    assert (
        events[0].action["model_used"] == MODEL and events[0].action["provider"] == "google_gemini"
    )
    assert events[0].action["usage"] == result["usage"]
    assert events[0].action["upstream_diagnostics"] == result["controlplane"]["provider_metadata"]
    assert events[0].action["upstream_diagnostics"]["interaction_status"] == "completed"
    assert events[-1].kind == "tool_call"
    assert "opaque" not in str([event.action for event in events])


@pytest.mark.parametrize(
    "extra",
    [
        {"tools": [{"type": "google_search"}]},
        {"messages": [{"role": "user", "content": "Contact person@example.com"}]},
        {"max_tokens": 0},
    ],
)
def test_unsupported_or_sensitive_input_is_rejected(extra):
    with pytest.raises(ProviderError):
        GeminiProvider().request_body(
            {"messages": [{"role": "user", "content": "Example"}], **extra}
        )


@pytest.mark.asyncio
async def test_throttle_is_sanitized_and_never_retried(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    calls = []

    def throttle(request):
        calls.append(request.url)
        return httpx.Response(429, json={"error": {"message": "private payload"}})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(throttle), **kw)
    )
    with pytest.raises(ProviderError) as exc:
        await GeminiProvider().chat_completion({"messages": [{"role": "user", "content": "Hello"}]})
    assert len(calls) == 1 and exc.value.status == 429 and exc.value.code == "provider_throttled"
    assert exc.value.diagnostics == {"upstream_http_status": 429}


@pytest.mark.asyncio
async def test_cancel_closes_native_request(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    started, stopped = asyncio.Event(), asyncio.Event()

    async def pending(*args):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr("gateway.providers.gemini.post_completion", pending)
    task = asyncio.create_task(
        GeminiProvider().chat_completion({"messages": [{"role": "user", "content": "Hello"}]})
    )
    await asyncio.wait_for(started.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert stopped.is_set()


def test_incomplete_generation_preserves_reported_usage(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")

    async def incomplete(*args):
        return httpx.Response(200, json={**native(), "status": "incomplete"})

    monkeypatch.setattr("gateway.providers.gemini.post_completion", incomplete)
    path = tmp_path / "partial.db"
    with TestClient(
        create_app(provider=GeminiProvider(), engine=_sqlite_engine(path), run_migrations=True)
    ) as client:
        response = client.post(
            "/v1/chat/completions", json={"messages": [{"role": "user", "content": "Example"}]}
        )
    assert response.status_code == 502
    events = asyncio.run(_fetch_audit_events(path))
    assert events[0].decision == "ERROR" and events[0].action["usage"]["total_tokens"] == 16
    assert events[0].action["usage"]["thinking_tokens"] == 3 and verify_chain(events)


def test_configured_hydrogen_and_invalid_version(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("GEMINI_API_VERSION", "v1")
    provider = GeminiProvider()
    assert provider.fixed_model == "gemini-4-hydrogen"
    assert provider.endpoint == "https://generativelanguage.googleapis.com/v1/interactions"
    monkeypatch.setenv("GEMINI_API_VERSION", "invalid")
    with pytest.raises(ValueError, match="GEMINI_API_VERSION"):
        GeminiProvider()

@pytest.mark.asyncio
@pytest.mark.parametrize(("data", "code"), [
    ({**native(), "status": "incomplete"}, "provider_incomplete"),
    ({**native(), "status": "incomplete", "errors": [{"code": "MAX_TOKENS", "message": "private"}]}, "provider_truncated"),
    ({**native(), "incomplete_details": {"reason": "max_output_tokens"}}, "provider_truncated"),
    (native({"type": "model_output", "content": [{"type": "image"}]}), "provider_unsupported"),
    ({"status": "completed", "model": MODEL, "steps": None}, "provider_malformed"),
    (["private"], "provider_malformed"),
    ({**native(), "status": "requires_action"}, "provider_malformed"),
])
async def test_sanitized_gemini_failures(monkeypatch, data, code):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    async def post(url, headers, body, timeout):
        assert body["generation_config"] == {"thinking_level": "minimal", "max_output_tokens": 1024}
        assert body["store"] is False
        return httpx.Response(200, json=data, headers={"x-goog-request-id": "google-test"})
    monkeypatch.setattr("gateway.providers.gemini.post_completion", post)
    with pytest.raises(ProviderError) as caught:
        await GeminiProvider().chat_completion({"messages": [{"role": "user", "content": "Hello"}]})
    assert caught.value.code == code
    assert caught.value.diagnostics["google_request_id"] == "google-test"
    assert "private" not in str(caught.value.diagnostics)
