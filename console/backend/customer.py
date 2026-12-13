"""Workspace projections. Do not return stored prompts, claims or credential material."""

import os
from datetime import UTC
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from console.backend.platform import Session, User
from gateway.platform_access import MANAGERS, membership
from gateway.providers.gemini import MODEL
from gateway.workspace_governance import Change, latest, save
from ledger.audit import AuditLedger, AuditRecord
from ledger.models import AuditEvent, TenantSetting
from ledger.platform_models import Workspace, WorkspaceKey
from policy.loader import load_all_policies

router = APIRouter(prefix="/api/platform/workspaces/{tenant}")
LIMIT = 1000


def project(row, review):
    action = row.action or {}
    report = action.get("governance") or {}
    findings = report.get("findings", [])
    risks = sorted(
        {
            f["category"]
            for f in findings
            if f.get("category") not in (None, "none")
            and (f.get("remediation") != "ALLOW" or f.get("severity") in ("medium", "high"))
        }
    )
    return {
        "request_id": row.request_id,
        "decision": row.decision,
        "policy": row.policy_name,
        "created_at": row.created_at
        if row.created_at.tzinfo
        else row.created_at.replace(tzinfo=UTC),
        "latency": row.latency_ms,
        "provider": action.get("provider"),
        "model": action.get("model_used"),
        "inference": (action.get("usage") or {}).get("total_tokens"),
        "provider_ms": action.get("provider_ms"),
        "attempts": action.get("provider_calls"),
        "evaluator": report.get("tokens"),
        "calls": report.get("calls"),
        "dispatches": report.get("evaluator_dispatches"),
        "generation": action.get("provider_calls") if report.get("stages") else None,
        "governance_ms": sum(
            report[k] for k in ("input_ms", "output_ms", "deterministic_ms", "retrieval_ms")
        )
        if all(
            isinstance(report.get(k), (int, float))
            for k in ("input_ms", "output_ms", "deterministic_ms", "retrieval_ms")
        )
        else None,
        "judge_ms": sum(
            f["ms"]
            for f in findings
            if f.get("evaluator", "").endswith("judge-v1") and f.get("ms") is not None
        )
        if report.get("calls")
        and any(f.get("evaluator", "").endswith("judge-v1") for f in findings)
        else None,
        "risks": risks,
        "review": review,
        "input_only": bool(report.get("input_only")),
    }


def decisions(tenant):
    return select(AuditEvent).where(AuditEvent.tenant_id == tenant, AuditEvent.kind == "request")


@router.get("/activity")
async def activity(tenant: str, session: Session, account: User, request_id: str | None = None):
    await membership(session, account, tenant)
    query = decisions(tenant)
    if request_id:
        query = query.where(AuditEvent.request_id == request_id)
    rows = (await session.scalars(query.order_by(AuditEvent.id.desc()).limit(LIMIT + 1))).all()
    ids = [r.request_id for r in rows[:LIMIT] if r.decision == "ESCALATE"]
    reviews = {}
    if ids:
        actions = await session.scalars(
            select(AuditEvent.action).where(
                AuditEvent.tenant_id == tenant,
                AuditEvent.kind == "human_review",
                AuditEvent.action["reviewed_request_id"].as_string().in_(ids),
            )
        )
        reviews = {
            a["reviewed_request_id"]: a["agree"]
            for a in actions
            if not a.get("reviewed_claim_id") and "agree" in a
        }
    return {
        "limited": len(rows) > LIMIT,
        "rows": [project(r, reviews.get(r.request_id)) for r in rows[:LIMIT]],
    }


@router.get("/configuration")
async def configuration(tenant: str, session: Session, account: User):
    await membership(session, account, tenant)
    ws = await session.get(Workspace, tenant)
    policy = load_all_policies()[ws.policy]
    setting = await session.get(TenantSetting, tenant)
    snapshot = await latest(session, tenant)
    active = await session.scalar(
        select(WorkspaceKey.id)
        .where(
            WorkspaceKey.workspace_id == tenant,
            WorkspaceKey.scope == "inference",
            WorkspaceKey.revoked.is_(False),
        )
        .limit(1)
    )
    checks = await acknowledgments(session, tenant, account)
    return {
        "policy_seen": ("policy", ws.policy) in checks,
        "receipt_seen": any(step == "receipt" for step, _ in checks),
        "model": os.getenv("GEMINI_MODEL", MODEL),
        "mode": snapshot.mode,
        "revision": snapshot.revision,
        "permissions": snapshot.permissions.model_dump(),
        "sources": sum(p.current for p in snapshot.sources),
        "limits": snapshot.limits.model_dump(),
        "appetite": setting.risk_appetite if setting else 0.5,
        "active_key": bool(active),
        "rules": policy.model_dump(
            mode="json",
            include={
                "description",
                "allowed_remediations",
                "fail_mode",
                "tool_calls",
                "pii",
                "unverifiable_handling",
            },
        ),
    }


class Judgment(BaseModel):
    agree: bool


@router.post("/judgments/{rid}")
async def judge(tenant: str, rid: str, body: Judgment, session: Session, account: User):
    await membership(session, account, tenant, MANAGERS, lock=True)
    # Serialize different reviewers before reading prior votes. Lock the
    # workspace because the runtime role has no UPDATE privilege on audit rows.
    await session.get(Workspace, tenant, with_for_update=True)
    row = await session.scalar(decisions(tenant).where(AuditEvent.request_id == rid))
    if not row:
        raise HTTPException(404, "Request not found.")
    if row.decision != "ESCALATE":
        raise HTTPException(409, "Only escalations can be reviewed.")
    history = await session.scalars(
        select(AuditEvent.action).where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.kind == "human_review",
            AuditEvent.action["reviewed_request_id"].as_string() == rid,
        )
    )
    if any(not a.get("reviewed_claim_id") for a in history):
        raise HTTPException(409, "Already reviewed. Refresh the queue.")
    await AuditLedger(session).record(
        AuditRecord(
            request_id=f"review-{uuid4()}",
            tenant_id=tenant,
            policy_name=row.policy_name,
            decision="ADMIN_ACTION",
            kind="human_review",
            action={
                "reviewed_request_id": rid,
                "reviewed_claim_id": None,
                "reviewed_decision": row.decision,
                "reviewer": account,
                "agree": body.agree,
                "notes": None,
            },
        )
    )
    return {"status": "recorded"}


async def acknowledgments(session, tenant, account):
    rows = await session.scalars(
        select(AuditEvent.action).where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.kind == "setup_check",
            AuditEvent.action["account"].as_string() == account,
        )
    )
    return {(a["step"], a["subject"]) for a in rows}


class Acknowledgment(BaseModel):
    step: Literal["policy", "receipt"]
    subject: str


@router.post("/acknowledgments")
async def acknowledge(tenant: str, body: Acknowledgment, session: Session, account: User):
    await membership(session, account, tenant, lock=True)
    workspace = await session.get(Workspace, tenant)
    if body.step == "policy" and body.subject != workspace.policy:
        raise HTTPException(409, "The assigned policy changed. Refresh before reviewing.")
    if body.step == "receipt" and not await session.scalar(
        decisions(tenant).where(AuditEvent.hash == body.subject)
    ):
        raise HTTPException(404, "No matching request.")
    checks = await acknowledgments(session, tenant, account)
    if (body.step, body.subject) not in checks and not (
        body.step == "receipt" and any(k == "receipt" for k, _ in checks)
    ):
        await AuditLedger(session).record(
            AuditRecord(
                request_id=f"setup-{uuid4()}",
                tenant_id=tenant,
                policy_name=workspace.policy,
                decision="ADMIN_ACTION",
                kind="setup_check",
                action={"account": account, "step": body.step, "subject": body.subject},
            )
        )
    return {"acknowledged": True}


@router.get("/governance")
async def governance_settings(tenant: str, session: Session, account: User):
    await membership(session, account, tenant, {"owner"})
    return await latest(session, tenant)


@router.put("/governance")
async def change_governance(tenant: str, session: Session, account: User, request: Request):
    await membership(session, account, tenant, {"owner"}, lock=True)
    try:
        change = Change.model_validate(await request.json())
    except (ValueError, TypeError):
        # Validation errors must not echo evidence or accidentally pasted credentials.
        raise HTTPException(
            422,
            "Check limits, permissions and evidence. Sensitive data and embedded instructions are prohibited.",
        ) from None
    snapshot = await save(session, tenant, account, change)
    await session.commit()
    return snapshot
