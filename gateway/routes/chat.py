"""OpenAI-compatible /v1/chat/completions endpoint.

Phase 3 scope, on top of Phase 2's response governance:

  - Cost circuit breaker (spec §17, Scene 5): a per-tenant sliding-window
    check runs before the upstream provider is ever called; a tripped
    breaker short-circuits with 429, no provider call, no cost incurred.
  - Cheap-model reroute (spec §11, Scene 6): when enabled, the cheap model
    is tried first and validated by the same governance engine; only a
    flagged (ESCALATE/BLOCK) response triggers a retry against the
    stronger escalation model.
  - Tool-call gating (spec §9, Scene 7 -- the critical one): every
    tool_call in the response is checked against the tool sink catalog
    and, for consequential sinks, against ledger/taint.py for arguments
    that trace back to an unverified/contradicted claim earlier in this
    conversation. A tainted argument never silently reaches the
    application as a green-lit call.
  - Input-side control (spec §4, §25, Scene 4): every role="tool"/
    "function" message -- the standard convention for retrieved/
    function-result content, i.e. untrusted input -- is scanned for
    prompt-injection phrasing and neutralized *before* the upstream model
    ever sees it. Never applied to "user"/"system" messages, which are
    the actual conversation participants, not retrieved content.

The endpoint supports one non-streaming completion per request.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from detectors.injection import detect_injection, is_untrusted_role, neutralize
from detectors.pii.regex_pii import quick_pii_scan
from gateway import resources
from gateway.access import Principal, hosted, principal
from gateway.enforcement import approved_completion, release, safe_failure, stages, uncommitted
from gateway.intelligence import (
    Index,
    Scrutiny,
    configured,
    elapsed,
    sensitive,
    unique_fields,
    unsafe_structure,
)
from gateway.middleware.cost_breaker import estimate_tokens
from gateway.platform_access import (
    KEY_PREFIX,
    decrypt_provider_key,
    digest,
    enabled,
    key_workspace,
)
from gateway.providers.base import ProviderError
from gateway.providers.gemini import GeminiProvider
from gateway.providers.openai_compatible import VercelGatewayProvider
from gateway.providers.synthetic_demo import SyntheticDemoProvider
from gateway.providers.transport import Dispatch, dispatch
from gateway.workspace_governance import fingerprint, latest, resolve
from ledger.audit import AuditLedger, AuditRecord
from ledger.models import AuditEvent, RequestReservation, TenantSetting
from ledger.platform_models import WorkspaceKey
from policy.appetite import apply_risk_appetite
from policy.engine import (
    Decision,
    GovernanceEngine,
    GovernanceResult,
    decision_rank,
    remediation_to_decision,
)
from policy.models import Policy, Remediation
from policy.tool_gate import ToolCallDecision, gate_tool_call

router = APIRouter()


def _extension_field(body: dict, key: str) -> str | None:
    """Read an optional field from the ControlPlane-only "controlplane"
    extension object clients may include in the request body."""
    extension = body.get("controlplane")
    return extension.get(key) if isinstance(extension, dict) else None


def _resolve_tenant(request: Request, body: dict) -> str:
    return (
        request.headers.get("x-controlplane-tenant")
        or _extension_field(body, "tenant")
        or request.app.state.default_tenant
    )


def _turn_id(body: dict) -> int:
    messages = body.get("messages")
    if not isinstance(messages, list):
        return 1
    return max(1, sum(1 for m in messages if isinstance(m, dict) and m.get("role") == "user"))


def _prompt_text(body: dict) -> str:
    messages = body.get("messages")
    if not isinstance(messages, list):
        return ""
    return " ".join(
        m.get("content", "")
        for m in messages
        if isinstance(m, dict) and isinstance(m.get("content"), str)
    )


def _message(upstream_response: dict) -> dict | None:
    choices = upstream_response.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    return message if isinstance(message, dict) else None


def _message_content(upstream_response: dict) -> str | None:
    message = _message(upstream_response)
    content = message.get("content") if message else None
    return content if isinstance(content, str) else None


def _neutralize_untrusted_messages(messages: list) -> tuple[list, list[dict]]:
    """Scans role="tool"/"function" messages for injection attempts and
    replaces only the matched span (spec §25: treat retrieved content as
    untrusted, but a redacted phrase, not the whole document, per the
    project's surgical-remediation philosophy). Returns the (possibly
    modified) message list and a record of what was found, for audit."""
    new_messages: list = []
    detections: list[dict] = []
    for i, m in enumerate(messages):
        if not isinstance(m, dict) or not is_untrusted_role(m.get("role")):
            new_messages.append(m)
            continue
        content = m.get("content")
        if not isinstance(content, str):
            new_messages.append(m)
            continue
        matches = detect_injection(content)
        if not matches:
            new_messages.append(m)
            continue
        new_messages.append({**m, "content": neutralize(content, matches)})
        detections.append(
            {"message_index": i, "role": m.get("role"), "matches": [mm.text for mm in matches]}
        )
    return new_messages, detections


async def _effective_policy(sessionmaker, tenant_id: str, policy: Policy) -> Policy:
    """Applies the tenant's console-set risk appetite (spec §20) on top of
    their configured base policy, if one has been set. Queried fresh per
    request (not cached) so a console change takes effect immediately --
    correct over fast for this prototype's request volume."""
    async with sessionmaker() as session:
        result = await session.execute(
            select(TenantSetting.risk_appetite).where(TenantSetting.tenant_id == tenant_id)
        )
        appetite = result.scalar_one_or_none()
    if appetite is None:
        return policy
    return apply_risk_appetite(policy, appetite)


async def _call_model(provider, payload, model, request, deadline):
    call_payload = {**payload, "model": model} if model else payload
    task = asyncio.create_task(provider.chat_completion(call_payload))
    try:
        async with asyncio.timeout_at(deadline):
            while not task.done():
                await asyncio.wait({task}, timeout=0.25)
                if not task.done() and await request.is_disconnected():
                    return None, ProviderError("Client disconnected.", "client_disconnected", 499)
            return task.result(), None
    except TimeoutError:
        return None, ProviderError("Gateway inference deadline reached.", "gateway_deadline", 504)
    except ProviderError as exc:
        return None, exc
    except Exception:  # noqa: BLE001 - untrusted adapter
        return None, ProviderError("Provider unavailable.")
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def _sensitive_identifier(value: str) -> bool:
    # UUIDs can contain long sequences of digits resembling account numbers.
    if re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value):
        return False
    return sensitive(value)


@router.post("/v1/preview/input-assessment")
@router.post("/v1/chat/completions")
@router.post("/v1/demo/chat/completions")
async def chat_completions(request: Request):
    rid = request.headers.get("x-request-id")
    idem = request.headers.get("idempotency-key")
    if (idem is not None and rid is not None and idem != rid) or any(
        len(request.headers.getlist(k)) > 1
        for k in ("idempotency-key", "x-request-id", "authorization")
    ):
        raise HTTPException(400, "Ambiguous request identity")
    request_id = idem if idem is not None else rid or str(uuid.uuid4())
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", request_id) or _sensitive_identifier(request_id):
        raise HTTPException(400, "Invalid request ID")
    headers = {"X-Request-ID": request_id}
    try:
        async with asyncio.timeout(45):
            return await _complete(request, request_id)
    except TimeoutError:
        await resources.failure(request, request_id, 504)
        if hasattr(request.state, "pending_report"):
            return uncommitted(
                request.state.pending_report, request_id, "audit_timeout", 504, request.state.usage
            )
        raise HTTPException(504, "Gateway request deadline reached.", headers=headers) from None
    except (SQLAlchemyError, OSError):
        await resources.failure(request, request_id, 503)
        if hasattr(request.state, "pending_report"):
            return uncommitted(
                request.state.pending_report,
                request_id,
                "audit_unavailable",
                503,
                request.state.usage,
            )
        raise HTTPException(503, "Audit storage unavailable.", headers=headers) from None
    except HTTPException as exc:
        await resources.failure(request, request_id, exc.status_code)
        exc.headers = {**(exc.headers or {}), **headers}
        raise
    except asyncio.CancelledError:
        await resources.failure(request, request_id, 499)
        raise
    except Exception:  # noqa: BLE001 - redact adapter details
        await resources.failure(request, request_id, 500)
        raise HTTPException(500, "Gateway unavailable", headers=headers) from None


async def _complete(request: Request, request_id: str):
    input_only = request.scope["route"].path == "/v1/preview/input-assessment"
    if input_only and os.getenv("VERCEL_ENV") != "preview":
        raise HTTPException(404, "Unavailable")
    deadline = asyncio.get_running_loop().time() + 35
    handler_start = time.perf_counter()
    # The explicit demo route uses a local deterministic provider, but still
    # runs through this same governance, remediation, and audit pipeline.
    demo_mode = request.url.path.rstrip("/") == "/v1/demo/chat/completions"
    try:
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 131072:
                raise HTTPException(413, "Request too large")
            raw.extend(chunk)
        body = json.loads(raw, object_pairs_hook=unique_fields)
        json.dumps(body, allow_nan=False, ensure_ascii=False).encode()
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(status_code=400, detail="Invalid JSON") from None
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("messages"), list)
        or not body["messages"]
    ):
        raise HTTPException(status_code=400, detail="request body must include 'messages'")

    if body.get("n", 1) != 1 or body.get("stream", False):
        raise HTTPException(
            status_code=422, detail="Only one non-streaming completion is supported"
        )
    workspace = None
    workspace_key = None
    auth = request.headers.get("authorization", "").split(" ", 1)
    if (
        enabled()
        and len(auth) == 2
        and auth[0].lower() == "bearer"
        and auth[1].startswith(KEY_PREFIX)
    ):
        async with request.app.state.sessionmaker() as session:
            workspace = await key_workspace(session, auth[1], "inference")
            # Pair the consent revision with the credential under the same workspace lock.
            await session.refresh(workspace, with_for_update={"read": True})
            workspace_key = await session.scalar(
                select(WorkspaceKey).where(WorkspaceKey.digest == digest(auth[1]))
            )
            snapshot = await latest(session, workspace.id)
            identity = Principal(workspace.id, "gateway")
    else:
        identity = principal(request)
    tenant_id = _resolve_tenant(request, body)
    if identity:
        if identity.role not in {"gateway", "playground", "operator"}:
            raise HTTPException(403, "Gateway credential required")
        requested = request.headers.get("x-controlplane-tenant") or _extension_field(body, "tenant")
        if requested and requested != identity.tenant:
            raise HTTPException(403, "Tenant access denied")
        tenant_id = identity.tenant
        if demo_mode and not tenant_id.startswith("demo-"):
            raise HTTPException(403, "Synthetic requests require a demonstration tenant")
        if identity.role == "playground" and hosted() and not demo_mode:
            raise HTTPException(403, "The public playground uses synthetic inference only.")
        if identity.role == "playground" and not tenant_id.startswith("demo-"):
            raise HTTPException(403, "Invalid playground scope")

    if (
        workspace is None
        and identity
        and enabled()
        and re.fullmatch(r"[a-fA-F0-9-]{36}", tenant_id)
    ):
        raise HTTPException(403, "Workspace key required")
    policies: dict[str, Policy] = request.app.state.policies
    policy_key = (
        tenant_id.removeprefix("demo-") if identity and tenant_id.startswith("demo-") else tenant_id
    )
    if workspace is not None:
        policy_key = workspace.policy
    base_policy = policies.get(policy_key)
    if base_policy and tenant_id != policy_key:
        base_policy = base_policy.model_copy(update={"tenant_id": tenant_id})
    if base_policy is None:
        raise HTTPException(status_code=400, detail=f"unknown tenant '{tenant_id}'")

    try:
        if workspace:
            scrutiny = resolve(workspace, snapshot)
        else:
            scrutiny = configured(tenant_id, workspace, demo_mode)
    except (ValueError, KeyError, TypeError):
        raise HTTPException(503, "Invalid governance configuration") from None

    customer = bool(identity and not demo_mode and identity.role != "playground")
    if customer and not scrutiny:
        scrutiny = Scrutiny(tenant_id, "local", Index([]))
    if input_only and (workspace is None or not scrutiny or scrutiny.mode != "required"):
        raise HTTPException(403, "Required workspace scrutiny only")
    provider = SyntheticDemoProvider() if demo_mode else request.app.state.provider
    missing_connection = False
    if workspace is not None:
        try:
            if not workspace.provider_secret:
                missing_connection = True
            else:
                provider = GeminiProvider(
                    api_key=decrypt_provider_key(workspace.id, workspace.provider_secret)
                )
        except (HTTPException, ValueError):
            missing_connection = True

    conversation_id = _extension_field(body, "conversation_id")
    if conversation_id is not None and (
        not isinstance(conversation_id, str)
        or len(conversation_id) > 64
        or _sensitive_identifier(conversation_id)
    ):
        raise HTTPException(422, "Invalid conversation ID")
    turn_id = _turn_id(body)
    sessionmaker = request.app.state.sessionmaker
    start = time.perf_counter()
    durable = request.app.state.engine.dialect.name == "postgresql"
    if durable:
        if not await resources.ready(sessionmaker):
            raise HTTPException(503, "Admission unavailable")
        ceiling = min(resources.config()["OUTPUT_CAP"], getattr(provider, "limit", 1024))
        output = body.get("max_tokens", ceiling)
        if (
            type(output) is not int
            or output <= 0
            or any(
                x in body
                for x in ("max_completion_tokens", "max_output_tokens", "best_of", "extra_body")
            )
        ):
            raise HTTPException(422, "Unsupported token controls")
        body["max_tokens"] = min(output, ceiling)
        if hasattr(provider, "_max_total_tokens") and provider._max_total_tokens > ceiling:
            raise HTTPException(503, "Adapter exceeds configured budget")
    async with sessionmaker() as session:
        previous = await session.scalar(
            select(AuditEvent.id)
            .where(
                AuditEvent.tenant_id == tenant_id,
                AuditEvent.request_id == request_id,
                AuditEvent.kind == "request",
            )
            .limit(1)
        )
        if previous is not None:
            raise HTTPException(409, "This request ID has already been used.")
        session.add(RequestReservation(tenant_id=tenant_id, request_id=request_id))
        try:
            await session.flush()
            if durable:
                if workspace_key:
                    await key_workspace(session, auth[1], "inference")
                await resources.reserve(
                    session,
                    workspace=tenant_id,
                    rid=request_id,
                    account=workspace_key.creator_id if workspace_key else "service:" + tenant_id,
                    credential=workspace_key.id if workspace_key else "service:" + tenant_id,
                    provider=str(getattr(provider, "provider_name", type(provider).__name__)),
                    generation=(len(raw) + body["max_tokens"])
                    * (2 if not scrutiny and base_policy.model_routing.enabled else 1),
                    evaluator=scrutiny.limits.reserve if scrutiny and scrutiny.judge else 0,
                    policy=base_policy.cost_breaker,
                )
            await session.commit()
            if durable:
                request.state.admitted = tenant_id
        except IntegrityError:
            raise HTTPException(409, "This request ID has already been reserved.") from None

    policy = await _effective_policy(sessionmaker, tenant_id, base_policy)

    resolved_ms = elapsed(handler_start)
    # --- Cost circuit breaker (Scene 5): checked before any provider call. ---
    tokens = estimate_tokens(_prompt_text(body))
    over_limit = not durable and not request.app.state.cost_breaker.check_and_record(
        tenant_id, tokens, policy.cost_breaker
    )
    if over_limit and not scrutiny:
        latency_ms = (time.perf_counter() - start) * 1000
        async with sessionmaker() as session:
            await AuditLedger(session).record(
                AuditRecord(
                    request_id=request_id,
                    tenant_id=tenant_id,
                    policy_name=policy_key if workspace is not None else policy.tenant_id,
                    decision="BLOCK",
                    conversation_id=conversation_id,
                    turn_id=turn_id,
                    latency_ms=latency_ms,
                    error="cost circuit breaker tripped (retry storm / token spike protection)",
                )
            )
        raise HTTPException(status_code=429, detail="rate/cost limit exceeded for this tenant")

    upstream_payload = {k: v for k, v in body.items() if k != "controlplane"}
    if isinstance(provider, VercelGatewayProvider):
        provider = provider.for_request(request)
    governance_engine: GovernanceEngine = request.app.state.governance_engine

    pre_start = time.perf_counter()
    if scrutiny:
        scrutiny.policy_version = fingerprint(
            policy, scrutiny, policy_key, request.app.state.tool_specs
        )
        scrutiny.unknown = policy.unverifiable_handling.value.upper()
        if missing_connection:
            scrutiny.judge = None
        if over_limit:
            scrutiny.add("input", "request", "policy", "BLOCK", "cost circuit breaker")
        elif (
            customer
            and isinstance(body.get("tools"), list)
            and any(
                not policy.tool_calls.enabled
                or not isinstance(t, dict)
                or not isinstance(t.get("function"), dict)
                or not isinstance(t["function"].get("name"), str)
                or t["function"]["name"] not in request.app.state.tool_specs
                for t in body.get("tools", [])
            )
        ):
            scrutiny.add(
                "input", "request", "tool_risk", "BLOCK", "tool unavailable or unregistered"
            )
        else:
            try:
                await scrutiny.before(upstream_payload)
            except Exception:  # noqa: BLE001 - local assessment must fail closed
                scrutiny.failure("input", "request", "local input unavailable")
        if missing_connection and not scrutiny.hold():
            scrutiny.failure("input", "request", "missing workspace credential")
    input_ms = elapsed(pre_start)
    held = input_only or missing_connection or bool(scrutiny and scrutiny.hold())

    deterministic_start = time.perf_counter()
    # --- Input-side control (Scene 4): neutralize injection attempts in
    # untrusted (tool/function) messages before the model ever sees them. ---
    injection_detections: list[dict] = []
    if not held and isinstance(upstream_payload.get("messages"), list):
        upstream_payload["messages"], injection_detections = _neutralize_untrusted_messages(
            upstream_payload["messages"]
        )

    # --- Cheap-model reroute, validated by the governance engine (Scene 6). ---
    requested_model = upstream_payload.get("model")
    routing_supported = bool(getattr(provider, "supports_model_routing", True))
    model_used = requested_model
    rerouted = False

    # A provider may not support changing models per request. In that case,
    # do not claim that policy model selection changed the upstream model.
    first_model = (
        policy.model_routing.cheap_model
        if policy.model_routing.enabled and routing_supported
        else requested_model
    )
    generation = Dispatch()
    provider_start = time.perf_counter()
    if input_only or held:
        upstream_response, error = (
            {"choices": [{"message": {"role": "assistant", "content": ""}}]},
            None,
        )
    else:
        marker = dispatch.set(generation)
        try:
            upstream_response, error = await _call_model(
                provider, upstream_payload, first_model, request, deadline
            )
        finally:
            dispatch.reset(marker)
    invoked = not held
    if error and error.code == "sensitive_input":
        scrutiny = scrutiny or Scrutiny(tenant_id, "local", Index([]))
        scrutiny.add(
            "input", "request", "sensitive", "BLOCK", "provider validation prevented disclosure"
        )
        held = True
        upstream_response, error = (
            {"choices": [{"message": {"role": "assistant", "content": ""}}]},
            None,
        )
    elif error and customer:
        error = safe_failure(error)
    provider_seconds = time.perf_counter() - provider_start
    if error is None and (
        not isinstance(upstream_response, dict) or _message(upstream_response) is None
    ):
        error = ProviderError("Provider returned an invalid completion")
    if (
        error is None
        and customer
        and not held
        and (
            len(upstream_response["choices"]) != 1
            or upstream_response["choices"][0].get("finish_reason")
            not in (None, "stop", "tool_calls")
        )
    ):
        error = ProviderError("Incomplete completion", "provider_incomplete", 502)
    if error is None and isinstance(upstream_response, dict):
        model_used = upstream_response.get("model") or first_model
    else:
        model_used = getattr(provider, "fixed_model", None) or first_model
    calls = [] if held else [upstream_response]
    if held:
        provider_seconds = 0
        model_used = None
    governance: GovernanceResult | None = None
    if error is None and not held:
        content = _message_content(upstream_response)
        if scrutiny and content is None and not _message(upstream_response).get("tool_calls"):
            scrutiny.failure("output", "response", "unsupported completion")
        if content is not None:
            if customer:
                try:
                    governance = governance_engine.evaluate(
                        content, policy, turn_id=turn_id, safety_only=True
                    )
                except Exception:  # noqa: BLE001 - no output release on detector failure
                    scrutiny.failure("output", "response", "local output unavailable")
            else:
                governance = governance_engine.evaluate(content, policy, turn_id=turn_id)

    if (
        error is None
        and not scrutiny
        and policy.model_routing.enabled
        and routing_supported
        and first_model != policy.model_routing.escalation_model
        and governance is not None
        and governance.decision in (Decision.ESCALATE, Decision.BLOCK)
    ):
        provider_start = time.perf_counter()
        escalated_response, escalated_error = await _call_model(
            provider, upstream_payload, policy.model_routing.escalation_model, request, deadline
        )
        provider_seconds += time.perf_counter() - provider_start
        calls.append(escalated_response)
        if (
            escalated_error is None
            and isinstance(escalated_response, dict)
            and _message(escalated_response) is not None
        ):
            content = _message_content(escalated_response)
            escalated_governance = (
                governance_engine.evaluate(content, policy, turn_id=turn_id)
                if content is not None
                else None
            )
            upstream_response = escalated_response
            governance = escalated_governance
            model_used = escalated_response.get("model") or policy.model_routing.escalation_model
            rerouted = first_model != policy.model_routing.escalation_model
        # If the escalation call itself fails, we keep the cheap model's
        # (already flagged/remediated) response rather than losing the
        # turn entirely -- the flagged decision still applies below.

    if error is None:
        assert upstream_response is not None
        upstream_response["choices"] = upstream_response.get("choices", [])[:1]
        message = _message(upstream_response)
        if message is not None and governance is not None:
            message["content"] = governance.final_text

    # --- Tool-call gating (Scene 7 -- the critical one). ---
    tool_decisions: list[ToolCallDecision] = []
    decision_value = governance.decision if governance else Decision.ALLOW

    if error is None:
        message = _message(upstream_response)
        if (
            scrutiny
            and message
            and (
                "function_call" in message
                or (
                    message.get("tool_calls") is not None
                    and not isinstance(message["tool_calls"], list)
                )
            )
        ):
            scrutiny.add("output", "response", "tool_risk", "BLOCK", "unsupported call")
        tool_calls = message.get("tool_calls") if message else None
        if isinstance(tool_calls, list) and tool_calls:
            kept_calls = []
            async with sessionmaker() as session:
                for call in tool_calls:
                    fn = call.get("function", {}) if isinstance(call, dict) else {}
                    if scrutiny and (
                        not isinstance(fn, dict)
                        or not isinstance(fn.get("name"), str)
                        or not isinstance(fn.get("arguments"), str)
                    ):
                        scrutiny.add(
                            "output", "response", "tool_risk", "BLOCK", "invalid tool structure"
                        )
                        continue
                    name = fn.get("name")
                    if scrutiny and (
                        sensitive(name) or (customer and name not in request.app.state.tool_specs)
                    ):
                        scrutiny.add(
                            "output",
                            "response",
                            "tool_risk",
                            "BLOCK",
                            "unsafe or unregistered tool name",
                        )
                        continue
                    try:
                        arguments = json.loads(
                            fn.get("arguments", "{}"), object_pairs_hook=unique_fields
                        )
                    except (TypeError, ValueError):
                        arguments = None
                    if scrutiny and not isinstance(arguments, dict):
                        scrutiny.add(
                            "output", "response", "tool_risk", "BLOCK", "invalid arguments"
                        )
                        continue
                    if customer and (
                        not policy.tool_calls.enabled
                        or sensitive(json.dumps(call, ensure_ascii=False))
                        or sensitive(json.dumps(arguments, ensure_ascii=False))
                        or unsafe_structure(arguments)
                    ):
                        scrutiny.add(
                            "output", "response", "tool_risk", "BLOCK", "tool not authorized"
                        )
                        continue
                    tool_decision = await gate_tool_call(
                        session,
                        conversation_id,
                        name,
                        arguments if isinstance(arguments, dict) else {},
                        policy,
                        request.app.state.tool_specs,
                    )
                    if (isinstance(provider, GeminiProvider) or scrutiny) and (
                        name not in request.app.state.tool_specs
                        or (policy.pii.enabled and quick_pii_scan(fn.get("arguments", "")))
                        or (
                            scrutiny
                            and (
                                sensitive(str(fn))
                                or name
                                not in [
                                    t.get("function", {}).get("name")
                                    for t in upstream_payload.get("tools", [])
                                    if isinstance(t, dict)
                                ]
                            )
                        )
                    ):
                        tool_decision.decision = Remediation.BLOCK
                    # A caller-supplied conversation ID is never proof of verified origin.
                    if (
                        customer
                        and policy.tool_calls.require_verified_provenance
                        and tool_decision.sink in policy.tool_calls.consequential_sinks
                        and tool_decision.decision == Remediation.ALLOW
                    ):
                        tool_decision.decision = Remediation.ESCALATE
                    tool_decisions.append(tool_decision)

                    bucket = remediation_to_decision(tool_decision.decision)
                    if decision_rank(bucket) > decision_rank(decision_value):
                        decision_value = bucket

                    drop = (
                        tool_decision.decision in {Remediation.BLOCK, Remediation.ESCALATE}
                        or decision_value == Decision.BLOCK
                    )
                    if not drop:
                        kept_calls.append(call)

            if message is not None:
                if isinstance(provider, GeminiProvider) and decision_value in (
                    Decision.BLOCK,
                    Decision.ESCALATE,
                ):
                    kept_calls.clear()
                if kept_calls:
                    message["tool_calls"] = kept_calls
                else:
                    message.pop("tool_calls", None)

    if injection_detections and decision_rank(Decision.MODIFY) > decision_rank(decision_value):
        decision_value = Decision.MODIFY

    deterministic_ms = max(0, elapsed(deterministic_start) - provider_seconds * 1000)
    post_start = time.perf_counter()
    if scrutiny:
        if customer and governance:
            for i, claim in enumerate(governance.claims):
                if claim.remediation and claim.remediation != Remediation.ALLOW:
                    scrutiny.add(
                        "output",
                        f"span:{i}",
                        "sensitive" if claim.pii_categories else "policy",
                        claim.remediation,
                        "local output safety",
                    )
        if (
            held
            or error
            or scrutiny.hold()
            or decision_value in (Decision.BLOCK, Decision.ESCALATE)
        ):
            if governance:
                for i, c in enumerate(governance.claims):
                    if c.verdict:
                        scrutiny.add(
                            "output",
                            f"claim:{i}",
                            "claim",
                            c.remediation,
                            "deterministic policy",
                            verdict=c.verdict.value,
                            evaluator="legacy-v1",
                        )
            scrutiny.add(
                "output", "response", "none", "ALLOW", "no releasable output", status="skipped"
            )
        else:
            try:
                # Evaluate the candidate for release, never removed spans.
                await scrutiny.after(
                    (_message_content(upstream_response) if customer else content) or ""
                )
            except Exception:  # noqa: BLE001 - keep malformed evidence and detector errors private
                scrutiny.failure("output", "response", "local output unavailable")
        for i, tool in enumerate(tool_decisions):
            if tool.decision in (Remediation.BLOCK, Remediation.ESCALATE):
                scrutiny.add("output", str(i), "tool_risk", tool.decision, "tool policy")
        decision_value = scrutiny.decision(decision_value)
        if not error:
            msg = _message(upstream_response)
            if any(f.remediation == Remediation.HEDGE for f in scrutiny.findings):
                msg["content"] = "Unverified: " + (msg.get("content") or "")
    output_ms = elapsed(post_start)
    latency_ms = (time.perf_counter() - start) * 1000
    decision = "ERROR" if error is not None else decision_value.value

    enforcement_start = time.perf_counter()
    if not error:
        upstream_response = release(upstream_response, decision)
        if customer and decision == "ALLOW":
            upstream_response = approved_completion(
                upstream_response, gemini=isinstance(provider, GeminiProvider)
            )
    withheld = decision in ("BLOCK", "ESCALATE", "ERROR")
    if withheld or (customer and decision == "MODIFY"):
        model_used = getattr(provider, "fixed_model", None) if invoked else None
        injection_detections = []
    provider_name = (
        "synthetic"
        if demo_mode
        else str(getattr(provider, "provider_name", type(provider).__name__))
    )
    provider_metadata = (
        upstream_response.get("provider_metadata", {})
        if isinstance(upstream_response, dict)
        else {}
    )
    if withheld or decision == "MODIFY":
        # Preserve only the fixed completion status. No opaque provider fields.
        provider_metadata = (
            {"interaction_status": "completed"}
            if (
                not customer
                and calls
                and isinstance(calls[0], dict)
                and (calls[0].get("provider_metadata") or {}).get("interaction_status")
                == "completed"
            )
            else {}
        )
    request_action: dict = (
        {"demo_mode": True, "provider": "synthetic"}
        if demo_mode
        else {
            "provider": provider_name,
            "model_used": model_used,
            "routing_supported": routing_supported,
            "rerouted": rerouted,
        }
    )
    if scrutiny:
        report = scrutiny.report(request_id, decision)
        if input_only:
            report["input_only"] = True
        report.update(
            input_ms=input_ms,
            output_ms=round(max(0, output_ms - report["retrieval_ms"]), 3),
            deterministic_ms=round(deterministic_ms, 3),
        )

        report["stages"] = stages(
            scrutiny, report, resolved_ms, held, error, provider_seconds, elapsed(enforcement_start)
        )
        report["generation"] = {
            "adapter_invocations": int(invoked),
            "dispatches": generation.sent,
            "responses": generation.responses,
            "failed_dispatches": generation.sent if error else 0,
        }
        if (
            isinstance(provider, GeminiProvider)
            and generation.sent == 1
            and generation.max_output_tokens is not None
        ):
            report["generation"]["max_output_tokens"] = generation.max_output_tokens
        request_action["governance"] = report
    reported = [call.get("usage") if isinstance(call, dict) else None for call in calls]
    if error and error.usage:
        reported[0] = error.usage
    if error and customer and isinstance(provider, GeminiProvider) and not generation.sent:
        reported = []  # local adapter rejection has no billable generation
    usage = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        values = [item.get(key) if isinstance(item, dict) else None for item in reported]
        usage[key] = (
            sum(values) if all(type(value) is int and value >= 0 for value in values) else None
        )
    if provider_name == "google_gemini" and calls:
        thinking = [
            item.get("thinking_tokens") if isinstance(item, dict) else None for item in reported
        ]
        usage["thinking_tokens"] = (
            sum(thinking) if all(type(v) is int and v >= 0 for v in thinking) else None
        )
    if provider_name == "google_gemini" and provider_metadata:
        request_action["upstream_diagnostics"] = provider_metadata
    if error:
        request_action["error_code"] = error.code
        request_action["http_status"] = error.status
        if error.diagnostics:
            request_action["upstream_diagnostics"] = error.diagnostics
    if all(
        isinstance(usage[key], int)
        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
    ):
        remainder = (
            usage["total_tokens"]
            - usage["prompt_tokens"]
            - usage["completion_tokens"]
            - (usage.get("thinking_tokens") or 0)
        )
        if remainder > 0:
            usage["unattributed_provider_tokens"] = remainder
    for field, detail in (
        ("prompt_tokens_details", "cached_tokens"),
        ("completion_tokens_details", "reasoning_tokens"),
    ):
        parts = [item.get(field) if isinstance(item, dict) else None for item in reported]
        values = [part.get(detail) if isinstance(part, dict) else None for part in parts]
        if all(type(value) is int and value >= 0 for value in values):
            usage[field] = {detail: sum(values)}
    request_action["provider_ms"] = (
        None if customer and not generation.sent else round(provider_seconds * 1000, 2)
    )
    external_calls = generation.sent if customer else len(calls)
    request_action["provider_calls"] = external_calls
    request_action["adapter_invocations"] = int(invoked)
    request_action["http_dispatches"] = generation.sent
    request_action["http_responses"] = generation.responses
    request_action["failed_dispatches"] = generation.sent if error else 0
    request_action["usage"] = usage
    request_action["source"] = (
        "synthetic" if demo_mode else "playground" if tenant_id.startswith("demo-") else "gateway"
    )
    if injection_detections:
        request_action["injection_detected"] = True
        request_action["injection_matches"] = injection_detections

    if demo_mode and not held:
        model_used = "controlplane-synthetic-demo"

    original_tier = governance.tier if governance else 0
    # Legacy offline taint correlation retains its internal rows. Customer holds store findings only.
    if withheld and scrutiny:
        governance = None
    if customer:
        request.state.pending_report = report
        request.state.usage = usage
    audit_start = time.perf_counter()
    async with sessionmaker() as session:
        ledger = AuditLedger(session)
        event = await ledger.record(
            AuditRecord(
                request_id=request_id,
                tenant_id=tenant_id,
                policy_name=policy_key if workspace is not None else policy.tenant_id,
                decision=decision,
                conversation_id=conversation_id,
                turn_id=turn_id,
                latency_ms=latency_ms,
                error=str(error) if error else None,
                action=request_action or None,
            ),
            commit=False,
        )
        if governance is not None:
            for claim in governance.claims:
                await ledger.record(
                    AuditRecord(
                        request_id=request_id,
                        tenant_id=tenant_id,
                        policy_name=policy_key if workspace is not None else policy.tenant_id,
                        decision=decision,
                        kind="claim",
                        conversation_id=conversation_id,
                        turn_id=turn_id,
                        claim_id=claim.claim_id,
                        claim_text=None
                        if customer
                        or claim.remediation
                        in {Remediation.REMOVE, Remediation.BLOCK, Remediation.REDACT}
                        else claim.text,
                        verdict=claim.verdict.value if claim.verdict else None,
                        risk_labels=claim.risk.model_dump(),
                        provenance=claim.provenance.model_dump() if claim.provenance else None,
                        taint_status=claim.taint_status,
                        remediation=claim.remediation.value if claim.remediation else None,
                    ),
                    commit=False,
                )
        for tool_decision in tool_decisions:
            await ledger.record(
                AuditRecord(
                    request_id=request_id,
                    tenant_id=tenant_id,
                    policy_name=policy_key if workspace is not None else policy.tenant_id,
                    decision=decision,
                    kind="tool_call",
                    conversation_id=conversation_id,
                    turn_id=turn_id,
                    remediation=tool_decision.decision.value,
                    action={
                        "tool_name": tool_decision.tool_name,
                        "sink": tool_decision.sink,
                        "tainted_args": {
                            arg: match.claim_id for arg, match in tool_decision.tainted_args.items()
                        },
                    },
                ),
                commit=False,
            )

        if durable:
            from ledger.receipt import archive

            await archive(session, event)
            await resources.finish(
                session, tenant_id, request_id, "failed" if error and error.status >= 500 else "ok"
            )
        await session.commit()
        request.state.committed = True
        request.state.admitted = None

    # A lifecycle change during a remote call must not allow release to a revoked key.
    if workspace_key:
        async with sessionmaker() as check:
            current = await key_workspace(check, auth[1], "inference")
            if (
                current.policy != workspace.policy
                or current.provider_secret != workspace.provider_secret
                or await latest(check, current.id) != snapshot
            ):
                raise HTTPException(409, "Workspace settings changed during execution")
    if error is not None:
        if customer:
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=error.status,
                headers={"X-Request-ID": request_id, "X-ControlPlane-Error": error.code},
                content={
                    "detail": "Inference unavailable.",
                    "controlplane": {
                        "request_id": request_id,
                        "decision": "ERROR",
                        "error_code": error.code,
                        "governance": report,
                        "provider_calls": external_calls,
                    },
                    "usage": usage,
                },
            )
        raise HTTPException(error.status, str(error), headers={"X-ControlPlane-Error": error.code})

    assert upstream_response is not None
    upstream_response["usage"] = usage
    upstream_response["controlplane"] = {
        **({"governance": report} if scrutiny else {}),
        "request_id": request_id,
        "tenant_id": tenant_id,
        "decision": decision,
        "latency_ms": round(latency_ms, 2),
        "provider_ms": request_action["provider_ms"],
        "provider_calls": external_calls,
        "audit_ms": round((time.perf_counter() - audit_start) * 1000, 2),
        "handler_ms": round((time.perf_counter() - handler_start) * 1000, 2),
        "tier": original_tier,
        "turn_id": turn_id,
        "model_used": model_used,
        "rerouted": rerouted,
        "routing_supported": routing_supported,
        "demo_mode": demo_mode,
        "provider": provider_name,
        "provider_metadata": provider_metadata,
        "injection_scan": "executed"
        if not held
        and any(
            isinstance(m, dict)
            and is_untrusted_role(m.get("role"))
            and isinstance(m.get("content"), str)
            for m in upstream_payload.get("messages", [])
        )
        else "skipped",
        "injection_detections": injection_detections,
        "claims": [
            {
                "claim_id": c.claim_id,
                "text": None
                if customer
                or withheld
                or c.remediation
                in {Remediation.REMOVE, Remediation.BLOCK, Remediation.REDACT, Remediation.ESCALATE}
                else c.text,
                "verdict": c.verdict.value if c.verdict else None,
                "risk_labels": c.risk.active_labels(),
                "risk": c.risk.model_dump(),
                "remediation": c.remediation.value if c.remediation else None,
                "taint_status": c.taint_status,
            }
            for c in (governance.claims if governance else [])
        ],
        "tool_calls": [
            {
                "tool_name": d.tool_name,
                "sink": d.sink,
                "decision": d.decision.value,
                "tainted_args": list(d.tainted_args.keys()),
            }
            for d in tool_decisions
            if not (customer and withheld)
        ],
    }
    return upstream_response
