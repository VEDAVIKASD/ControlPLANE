"""Bound a single billable POST. A read timeout leaves provider execution uncertain."""

from contextvars import ContextVar
from dataclasses import dataclass

import httpx

from gateway.providers.base import ProviderError


@dataclass
class Dispatch:
    sent: int = 0
    responses: int = 0
    max_output_tokens: int | None = None


# Context is copied into the cancellable provider task. Counters stay request-local.
dispatch: ContextVar[Dispatch | None] = ContextVar("dispatch", default=None)


async def post_completion(url, headers, payload, read_timeout):
    timeout = httpx.Timeout(read_timeout, connect=4, pool=2, write=5)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            counter = dispatch.get()
            if counter:
                counter.sent += 1
                # Record only the normalized outbound ceiling, never the provider envelope.
                config = payload.get("generation_config")
                limit = config.get("max_output_tokens") if isinstance(config, dict) else None
                if type(limit) is int and 1 <= limit <= 65536:
                    counter.max_output_tokens = limit
            response = await client.post(url, headers=headers, json=payload)
        if counter:
            counter.responses += 1
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        phase = {
            httpx.ConnectTimeout: "connect",
            httpx.ReadTimeout: "read",
            httpx.WriteTimeout: "write",
            httpx.PoolTimeout: "pool",
        }.get(type(exc), "transport")
        raise ProviderError(
            f"Provider {phase} timed out.", f"provider_{phase}_timeout", 504
        ) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        code = {
            401: "provider_auth",
            403: "provider_access",
            404: "provider_endpoint",
            429: "provider_throttled",
        }.get(status, "provider_http_error")
        failure = ProviderError(
            f"Provider returned HTTP {status}.", code, 503 if status == 429 else 502
        )
        failure.diagnostics["upstream_http_status"] = status
        try:
            body = exc.response.json()
        except ValueError:
            body = None
        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict):
            # Upstream messages and headers can contain request data or credentials.
            for field in ("type", "code"):
                value = error.get(field)
                if isinstance(value, str) and value.lower() in {
                    "access_denied",
                    "forbidden",
                    "authentication_error",
                    "invalid_api_key",
                    "insufficient_quota",
                    "model_not_found",
                    "provider_error",
                    "gateway_provider_error",
                    "gateway_authentication_error",
                }:
                    failure.diagnostics[field] = value.lower()
            message = error.get("message")
            if isinstance(message, str):
                for phrase, reason in (
                    ("payment method", "payment_method"),
                    ("credit card", "payment_method"),
                    ("model access", "model_access"),
                    ("invalid audience", "token_audience"),
                    ("token has expired", "token_expired"),
                    ("not enabled", "feature_not_enabled"),
                    ("country", "geographic_restriction"),
                ):
                    if phrase in message.lower():
                        failure.diagnostics["message_hint"] = reason
                        break
        raise failure from exc
    except httpx.HTTPError as exc:
        raise ProviderError("Provider transport failed.", "provider_transport") from exc
    return response
