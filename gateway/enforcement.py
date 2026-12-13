"""The customer release boundary. Never forward an arbitrary provider envelope on a hold."""

from gateway.providers.base import ProviderError


def release(response, decision):
    if decision in ("BLOCK", "ESCALATE"):
        return {
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "content_filter",
                    "message": {
                        "role": "assistant",
                        "content": "Response withheld by policy."
                        if decision == "ESCALATE"
                        else "Request blocked by policy.",
                    },
                }
            ]
        }
    if decision == "MODIFY":
        # Modifying text invalidates provider replay offsets. Drop extensions and tool arguments.
        return {
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": response["choices"][0]["message"].get("content") or "",
                    },
                }
            ]
        }
    return response


def safe_failure(exc):
    # Only stable codes and numeric counts survive provider exceptions.
    import re

    code = (
        exc.code
        if re.fullmatch(
            r"provider_[a-z_]{1,40}|gateway_deadline|client_disconnected|invalid_request|request_too_large|credential_unavailable",
            exc.code,
        )
        else "provider_error"
    )
    failure = ProviderError("Inference unavailable. Inspect the request ID.", code, exc.status)
    failure.usage = exc.usage
    return failure
