from __future__ import annotations

import asyncio
import base64
import json
import os
from typing import Any

import httpx

from gateway.providers.transport import post_completion

from gateway.providers.base import Provider, ProviderError


class OpenAICompatibleProvider(Provider):
    """Forwards requests to an OpenAI-compatible chat completions endpoint."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_s: float = 25.0,
        fixed_model: str | None = None,
        provider_name: str = "openai_compatible",
    ):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key.strip()
        self._timeout_s = timeout_s
        self.fixed_model = fixed_model
        self.supports_model_routing = not fixed_model
        self.provider_name = provider_name

    async def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderError(
                "AI provider is not configured: UPSTREAM_API_KEY is missing."
            )

        if not self._base_url:
            raise ProviderError(
                "AI provider is not configured: UPSTREAM_BASE_URL is missing."
            )

        url = f"{self._base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self._api_key}"}

        if self.fixed_model:
            payload = {**payload, "model": self.fixed_model}
        response = await post_completion(url, headers, payload, self._timeout_s)

        try:
            result = response.json()
        except ValueError as exc:
            raise ProviderError("Upstream returned a non-JSON response.") from exc

        if not isinstance(result, dict):
            raise ProviderError("Upstream returned an invalid response format.")

        return result


class VercelGatewayProvider(OpenAICompatibleProvider):
    """Bind Vercel's short-lived invocation identity to one request."""

    def __init__(self, model: str, token: str = ""):
        super().__init__(
            base_url="https://ai-gateway.vercel.sh/v1",
            api_key=token,
            fixed_model=model,
            provider_name="vercel_ai_gateway",
        )

    def for_request(self, request):
        token = ""
        if os.getenv("VERCEL") == "1":
            token = request.headers.get("x-vercel-oidc-token", "")
        token = token or os.getenv("VERCEL_OIDC_TOKEN", "")
        return VercelGatewayProvider(self.fixed_model, token)

    async def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderError("Vercel runtime identity unavailable.", "provider_auth", 503)
        try:
            return await super().chat_completion(payload)
        except ProviderError as exc:
            if (exc.code == "provider_access" and os.getenv("VERCEL_ENV") == "preview"
                    and os.getenv("CONTROLPLANE_DIAGNOSE_GATEWAY") == "1"):
                exc.diagnostics.update(await self._access_diagnostics())
            raise

    async def _access_diagnostics(self) -> dict[str, object]:
        """Compare invocation claims for diagnostics only. AI Gateway authenticates the token."""
        result: dict[str, object] = {}
        try:
            segment = self._api_key.split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
            if isinstance(claims, dict):
                owner = claims.get("owner")
                if isinstance(owner, str):
                    result["default_team_audience"] = claims.get("aud") == f"https://vercel.com/{owner}"
                result["preview_claim"] = claims.get("environment") == "preview"
                for field, env in (("project_id", "VERCEL_PROJECT_ID"), ("owner_id", "VERCEL_TEAM_ID")):
                    if os.getenv(env):
                        result[f"{field}_matches"] = claims.get(field) == os.environ[env]
        except (ValueError, IndexError):
            pass
        # Read status only. This does not run inference or persist balance information.
        try:
            async with asyncio.timeout(2), httpx.AsyncClient(timeout=2) as client:
                async with client.stream("GET", self._base_url + "/credits",
                                         headers={"Authorization": f"Bearer {self._api_key}"}) as response:
                    result["credits_http_status"] = response.status_code
        except (TimeoutError, httpx.HTTPError):
            result["credits_probe_unavailable"] = True
        return result
