"""The customer release boundary. Never forward an arbitrary provider envelope on a hold."""

from gateway.providers.base import ProviderError


def approved_completion(response, *, gemini):
    """Keep the approved assistant surface, never opaque extensions or traces."""
    choice = response["choices"][0]
    message = choice["message"]
    approved = {"role": "assistant", "content": message.get("content")}
    if message.get("tool_calls"):
        approved["tool_calls"] = [
            {
                "type": "function",
                "id": call.get("id"),
                "function": {k: call["function"][k] for k in ("name", "arguments")},
            }
            for call in message["tool_calls"]
        ]
    if gemini and "gemini_steps" in message:
        # The native adapter reconstructs reference slots without thought text.
        approved["gemini_steps"] = [
            {k: slot[k] for k in ("type", "id", "length", "signature") if k in slot}
            for slot in message["gemini_steps"]
        ]
    finish = choice.get("finish_reason")
    if finish not in ("stop", "length", "tool_calls", "content_filter"):
        finish = "tool_calls" if "tool_calls" in approved else "stop"
    result = {k: response[k] for k in ("id", "model", "created", "object") if k in response}
    result["choices"] = [{"index": 0, "finish_reason": finish, "message": approved}]
    if gemini and "provider_metadata" in response:
        result["provider_metadata"] = response["provider_metadata"]
    return result


def release(response, decision):
    if decision not in ("ALLOW", "MODIFY", "BLOCK", "ESCALATE"):
        return {"error": {"message": "Response unavailable."}}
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
            r"provider_(?:access|auth|endpoint|error|http_error|incomplete|malformed|throttled|transport|truncated|unsupported|(?:connect|read|write|pool|transport)_timeout)"
            r"|gateway_deadline|client_disconnected|invalid_request|invalid_provider_request|request_too_large|credential_unavailable",
            exc.code,
        )
        else "provider_error"
    )
    failure = ProviderError("Inference unavailable. Inspect the request ID.", code, exc.status)
    failure.usage = exc.usage
    return failure


def stages(engine, report, resolved_ms, held, error, seconds, enforcement_ms):
    """Store stable states with the event. Persistence is observable only on committed rows."""
    from ledger.receipt import verification_key

    try:
        available = bool(verification_key())
    except (TypeError, ValueError):
        available = False
    items = []

    def stage(name, state, ms=None):
        items.append({"name": name, "state": state, "ms": ms})

    def semantic(side):
        remote = [
            f
            for f in engine.findings
            if f.stage == side and f.evaluator.startswith(("remote-", "google_gemini/"))
        ]
        attempted = [f for f in remote if f.status != "skipped"]
        duration = round(sum(f.ms for f in attempted), 3) if any(f.ms for f in attempted) else None
        status = (
            "disabled"
            if engine.mode == "local" or any(f.reason == "not authorized" for f in remote)
            else "skipped"
        )
        if attempted:
            status = "completed"
        if any(f.status == "failed" for f in attempted):
            status = "failed" if duration is not None else "unavailable"
        return status, duration

    si, mi = semantic("input")
    so, mo = semantic("output")
    stage("Authentication and policy", "completed", resolved_ms)

    def local_state(side):
        return (
            "failed"
            if any(
                f.stage == side and f.status == "failed" and f.evaluator.startswith("local")
                for f in engine.findings
            )
            else "completed"
        )

    stage("Local input", local_state("input"), round(max(0, report["input_ms"] - (mi or 0)), 3))
    stage("Semantic input", si, mi)
    stage(
        "Inference",
        "prevented" if held else "failed" if error else "completed",
        None if held else round(seconds * 1000, 3),
    )
    stage(
        "Evidence retrieval",
        "failed"
        if any(f.reason == "retrieval unavailable" for f in engine.findings)
        else "completed"
        if engine.lookups
        else "skipped",
        engine.retrieval_ms if engine.lookups else None,
    )
    stage(
        "Local output",
        "skipped" if held or error else local_state("output"),
        None
        if held or error
        else round(max(0, report["output_ms"] + report["deterministic_ms"] - (mo or 0)), 3),
    )
    stage("Semantic output", so, mo)
    stage("Final enforcement", "completed", enforcement_ms)
    stage("Audit persistence", "completed")
    stage("Receipt availability", "available" if available else "unavailable")
    return items


def uncommitted(report, request_id, code, status, usage):
    """An unsuccessful commit cannot promise a ledger record or a receipt."""
    from fastapi.responses import JSONResponse

    report = {**report, "decision": "ERROR", "review_requested": False}
    report["stages"] = [
        {**s, "state": "failed"}
        if s["name"] == "Audit persistence"
        else {**s, "state": "unavailable"}
        if s["name"] == "Receipt availability"
        else s
        for s in report["stages"]
    ]
    return JSONResponse(
        status_code=status,
        headers={"X-Request-ID": request_id, "X-ControlPlane-Error": code},
        content={
            "detail": "Audit confirmation unavailable.",
            "usage": usage,
            "controlplane": {
                "decision": "ERROR",
                "request_id": request_id,
                "error_code": code,
                "provider_calls": report["generation"]["dispatches"],
                "governance": report,
            },
        },
    )
