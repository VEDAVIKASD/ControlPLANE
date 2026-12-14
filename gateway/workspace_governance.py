"""One immutable workspace snapshot drives both the console and the request path."""

import hashlib
import json
import os
import time
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from detectors.context import classify
from gateway.intelligence import GeminiJudge, Index, Limits, Passage, Scrutiny, Strict, sensitive
from gateway.platform_access import decrypt_provider_key
from ledger.audit import AuditLedger, AuditRecord
from ledger.platform_models import GovernanceRevision, Workspace

ENGINE = "4c.3"


class Permissions(Strict):
    input: bool = False
    output: bool = False
    evidence: bool = False


class Controls(Strict):
    connection: Literal["workspace", "dedicated"] = "workspace"
    mode: Literal["standard", "enhanced", "strict"] = "standard"
    permissions: Permissions = Field(default_factory=Permissions)
    limits: Limits = Field(default_factory=Limits)
    output_tokens: int = Field(default=192, ge=64, le=256)

    @model_validator(mode="after")
    def check(self):
        if self.mode == "standard" and any(self.permissions.model_dump().values()):
            raise ValueError("Standard is local only")
        return self


class Source(Strict):
    source: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,64}$")
    text: str = Field(min_length=1, max_length=1200)
    current: bool = True
    conflict: bool = False

    @model_validator(mode="after")
    def safe(self):
        if (
            not self.text.strip()
            or sensitive(self.source)
            or sensitive(self.text)
            or classify(self.text, untrusted=True) != "none"
        ):
            raise ValueError("Unsafe evidence")
        return self


class Approved(Source):
    version: int
    actor: str
    approved_at: int


class Snapshot(Controls):
    revision: int = 0
    sources: list[Approved] = Field(default_factory=list, max_length=32)


class Change(Strict):
    revision: int = Field(ge=0)
    controls: Controls | None = None
    passage: Source | None = None

    @model_validator(mode="after")
    def single(self):
        if (self.controls is None) == (self.passage is None):
            raise ValueError("Choose one operation")
        return self


async def latest(session, tenant):
    row = await session.scalar(
        select(GovernanceRevision)
        .where(GovernanceRevision.workspace_id == tenant)
        .order_by(GovernanceRevision.revision.desc())
        .limit(1)
    )
    return Snapshot.model_validate(row.settings) if row else Snapshot()


async def save(session, tenant, actor, change, *, reset=False):
    ws = await session.get(Workspace, tenant, with_for_update=True, populate_existing=True)
    old = await latest(session, tenant)
    if reset:
        # A pending consent form must not silently apply to a replacement key.
        if not ws.provider_secret and not any(old.permissions.model_dump().values()):
            return
        controls = Controls.model_validate(
            old.model_dump(exclude={"revision", "sources", "permissions"})
        )
        change = Change(revision=old.revision, controls=controls)
    if change.revision != old.revision:
        raise HTTPException(409, "Configuration changed. Reload before saving.")
    now = int(time.time())
    sources = {s.source: s for s in old.sources}
    if change.passage:
        p = change.passage
        prior = sources.get(p.source)
        if not prior and len(sources) >= 32:
            raise HTTPException(422, "Source limit reached.")
        sources[p.source] = Approved(
            **p.model_dump(),
            version=prior.version + 1 if prior else 1,
            actor=actor,
            approved_at=now,
        )
    controls = change.controls or old
    if any(controls.permissions.model_dump().values()) and not ws.provider_secret:
        raise HTTPException(409, "Connect a workspace credential first.")
    new = Snapshot(
        **controls.model_dump(exclude={"revision", "sources"}),
        revision=old.revision + 1,
        sources=list(sources.values()),
    )
    session.add(
        GovernanceRevision(
            workspace_id=tenant,
            actor=actor,
            revision=new.revision,
            approved_at=now,
            settings=new.model_dump(),
        )
    )
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "Configuration changed. Reload before saving.") from None
    await AuditLedger(session).record(
        AuditRecord(
            request_id=str(uuid4()),
            kind="governance_edit",
            tenant_id=tenant,
            decision="ADMIN_ACTION",
            policy_name=ws.policy,
            action={"actor": actor, "time": now, "reset": reset, **manifest(new)},
        ),
        commit=False,
    )
    return new


def manifest(snapshot):
    return {
        "engine": ENGINE,
        "detector": "local-v3",
        **snapshot.model_dump(exclude={"sources"}),
        "sources": [
            {
                "id": p.source,
                "version": p.version,
                "current": p.current,
                "conflict": p.conflict,
                "sha256": hashlib.sha256(p.text.encode()).hexdigest(),
            }
            for p in sorted(snapshot.sources, key=lambda x: x.source)
        ],
    }


def resolve(workspace, snapshot):
    tenant = workspace.id
    docs = [
        Passage(tenant=tenant, **p.model_dump(exclude={"actor", "approved_at"}))
        for p in snapshot.sources
    ]
    remote = snapshot.mode != "standard"
    judge = None
    if remote and workspace.provider_secret and any(snapshot.permissions.model_dump().values()):
        try:
            if snapshot.connection == "dedicated":
                bindings = json.loads(os.getenv("CONTROLPLANE_EVALUATORS") or "{}")
                keys = json.loads(os.getenv("CONTROLPLANE_EVALUATOR_KEYS") or "{}")
                if (
                    bindings.get(tenant) != "dedicated"
                    or not isinstance(keys.get(tenant), str)
                    or not keys[tenant].strip()
                ):
                    raise ValueError("No dedicated binding")
                judge = GeminiJudge(keys[tenant])
            else:
                judge = GeminiJudge(decrypt_provider_key(tenant, workspace.provider_secret))
            judge.output_tokens = snapshot.output_tokens
        except (HTTPException, ValueError, AttributeError, TypeError):
            pass  # Scrutiny records required unavailability and holds.
    s = Scrutiny(
        tenant,
        "required" if snapshot.mode == "strict" else "adaptive" if remote else "local",
        Index(docs),
        judge,
        limits=snapshot.limits,
    )
    s.settings = manifest(snapshot)
    if judge:
        s.settings["evaluator"] = {
            "model": judge.client.fixed_model,
            "thinking": judge.client.level,
            "tokens": min(judge.output_tokens, judge.client.limit),
            "seconds": min(snapshot.limits.seconds, judge.client.timeout),
            "input_bytes": judge.client.input_limit,
        }
    s.permissions = snapshot.permissions
    return s


def fingerprint(policy, s, policy_key, tools):
    data = {
        "policy_id": policy_key,
        "tools": {name: spec.model_dump(mode="json") for name, spec in tools.items()},
        "policy": policy.model_dump(mode="json"),
        "engine": ENGINE,
        "configuration": s.settings,
        "mode": s.mode,
        "limits": s.limits.model_dump(),
        "judge": s.judge.name if s.judge else None,
    }
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
