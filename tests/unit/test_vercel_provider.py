from types import SimpleNamespace

import pytest

from gateway.providers.base import ProviderError
from gateway.providers.openai_compatible import VercelGatewayProvider


@pytest.mark.asyncio
async def test_invocation_identity_is_request_scoped(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("VERCEL_OIDC_TOKEN", raising=False)
    provider = VercelGatewayProvider("example/model")
    headers = []

    async def post(url, auth, payload, timeout):
        assert url == "https://ai-gateway.vercel.sh/v1/chat/completions"
        assert payload["model"] == "example/model"
        headers.append(auth["Authorization"])
        return SimpleNamespace(json=lambda: {"choices": []})

    monkeypatch.setattr("gateway.providers.openai_compatible.post_completion", post)
    for token in ("test-first", "test-rotated"):
        request = SimpleNamespace(headers={"x-vercel-oidc-token": token})
        await provider.for_request(request).chat_completion({})
    assert headers == ["Bearer test-first", "Bearer test-rotated"]
    monkeypatch.delenv("VERCEL")
    with pytest.raises(ProviderError, match="identity unavailable"):
        await provider.for_request(request).chat_completion({})
