"""Append-only incident streams under the existing staff transaction lock."""

import json
import os
import time
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import Field, model_validator

from console.lifecycle_contract import Reference, Wire

from . import core

# Calendar window counts, evaluated by a confirmed security-admin scan.
RULES = {
    "errors": ("gateway", "high", 5),
    "timeouts": ("provider", "medium", 3),
    "limited": ("provider", "medium", 5),
    "eval_failed": ("evaluator", "high", 3),
    "enforcement_failed": ("governance", "critical", 1),
    "unsigned": ("receipts", "high", 1),
}


def thresholds():
    return {
        name: FieldLimit(limit=int(os.getenv("OPS_THRESHOLD_" + name.upper(), default))).limit
        for name, (_, _, default) in RULES.items()
    }


class FieldLimit(Wire):
    limit: int = Field(ge=1, le=1000000)


class Approval(Wire):
    confirm: bool

    @model_validator(mode="after")
    def confirmed(self):
        if not self.confirm:
            raise ValueError("Explicit confirmation required")
        return self

    reference: Reference


class Update(Approval):
    action: Literal["open", "acknowledge", "resolve"]
    incident: UUID | None = Field(default=None, strict=False)
    revision: int | None = Field(default=None, ge=1)
    service: (
        Literal[
            "gateway",
            "provider",
            "evaluator",
            "governance",
            "database",
            "receipts",
            "ledger",
            "customer service",
            "staff",
        ]
        | None
    ) = None
    severity: Literal["low", "medium", "high", "critical"] | None = None
    reason: Literal["service_disruption", "investigating", "verified_recovery", "false_alarm"]

    @model_validator(mode="after")
    def valid(self):
        opening = self.action == "open"
        if (
            any((x is not None) != opening for x in (self.service, self.severity))
            or any((x is None) != opening for x in (self.incident, self.revision))
            or self.reason
            not in {
                "open": {"service_disruption"},
                "acknowledge": {"investigating"},
                "resolve": {"verified_recovery", "false_alarm"},
            }[self.action]
        ):
            raise ValueError("Invalid transition")
        return self


async def streams(db):
    # At most one active manual incident per service and one per rule.
    # Include these independently of the recent feed so old open incidents cannot disappear.
    rows = await db.fetch("""WITH recent AS (
      SELECT subject FROM ops.audit WHERE action='incident.open' ORDER BY seq DESC LIMIT 100
    ), latest AS (
      SELECT DISTINCT ON (reason::jsonb->>'rule') subject FROM ops.audit
      WHERE action='incident.open' ORDER BY reason::jsonb->>'rule',seq DESC LIMIT 32
    ), active AS (
      SELECT a.subject FROM ops.audit a WHERE a.action='incident.open' AND NOT EXISTS (
        SELECT FROM ops.audit r WHERE r.subject=a.subject AND r.action='incident.resolve'
      ) ORDER BY a.seq DESC LIMIT 33
    ), targets AS (
      SELECT subject FROM recent UNION SELECT subject FROM latest UNION SELECT subject FROM active
    )
    SELECT h.* FROM targets t CROSS JOIN LATERAL (
      SELECT seq,recorded,actor,subject,action,reason FROM ops.audit
       WHERE subject=t.subject AND action LIKE 'incident.%' ORDER BY seq LIMIT 4
    ) h ORDER BY seq LIMIT 661""")
    index = {}
    for row in rows:
        key = row["subject"]
        action = row["action"].split(".")[1]
        data = json.loads(row["reason"])
        if action == "open":
            index[key] = {
                "id": key,
                "service": data["service"],
                "severity": data["severity"],
                "rule": data["rule"],
                "value": data["value"],
                "history": [],
            }
        entry = index[key]
        entry.update(
            status={"open": "open", "acknowledge": "acknowledged", "resolve": "resolved"}[action],
            revision=row["seq"],
        )
        entry["history"].append(
            {
                "actor": row["actor"],
                "at": row["recorded"],
                "action": action,
                "reason": data["reason"],
                "reference": data["reference"],
            }
        )
    if (
        any(len(i["history"]) > 3 for i in index.values())
        or sum(i["status"] != "resolved" for i in index.values()) > 32
    ):
        raise HTTPException(503, "Incident history inconsistent")
    return sorted(index.values(), key=lambda i: i["revision"], reverse=True)


async def record(request, key, action, **data):
    await core.audit(
        request.state.db,
        request.state.user["id"],
        "incident." + action,
        key,
        json.dumps(data, sort_keys=True),
    )


async def change(request, cmd):
    entries = await streams(request.state.db)
    if cmd.action == "open":
        if any(
            i["status"] != "resolved" and i["service"] == cmd.service and i["rule"] == "manual"
            for i in entries
        ):
            raise HTTPException(409, "Active incident exists.")
        await record(
            request,
            uuid4(),
            "open",
            service=cmd.service,
            severity=cmd.severity,
            rule="manual",
            value=None,
            reference=cmd.reference,
            reason=cmd.reason,
        )
    else:
        item = next((i for i in entries if i["id"] == str(cmd.incident)), None)
        required = "open" if cmd.action == "acknowledge" else "acknowledged"
        if not item or item["revision"] != cmd.revision or item["status"] != required:
            raise HTTPException(409, "Refresh incident state.")
        await record(request, cmd.incident, cmd.action, reason=cmd.reason, reference=cmd.reference)
    return await streams(request.state.db)


async def scan(request, metrics, approval):
    if metrics is None or not -1 <= time.time() - metrics.as_of <= 60:
        raise HTTPException(503, "Fresh overview required")
    entries = await streams(request.state.db)
    limits = thresholds()
    breaches = {
        k: getattr(metrics, k)
        for k in RULES
        if getattr(metrics, k) is not None and getattr(metrics, k) >= limits[k]
    }
    if metrics.linked is False:
        breaches["broken_link"] = 1
    checked = metrics.integrity
    if checked and 0 <= metrics.as_of - checked.checked <= 300:
        if not checked.valid_chain:
            breaches["rehash_failed"] = 1
        if checked.matched < checked.samples:
            breaches["receipt_mismatch"] = checked.samples - checked.matched
    prior = await request.state.db.fetchval(
        "SELECT reason FROM ops.audit WHERE action='threshold.scan' ORDER BY seq DESC LIMIT 1"
    )
    before = json.loads(prior)["breaches"] if prior else {}
    for rule, value in breaches.items():
        previous = next((i for i in entries if i["rule"] == rule), None)
        if previous and (previous["status"] != "resolved" or before.get(rule) == value):
            continue
        service, severity, _ = RULES.get(
            rule, ("receipts" if rule == "receipt_mismatch" else "ledger", "critical", 1)
        )
        await record(
            request,
            uuid4(),
            "open",
            service=service,
            severity=severity,
            rule=rule,
            value=value,
            reason="threshold_breach",
            reference=approval.reference,
        )
    await core.audit(
        request.state.db,
        request.state.user["id"],
        "threshold.scan",
        approval.reference,
        json.dumps({"limits": limits, "breaches": breaches}, sort_keys=True),
    )
    return await streams(request.state.db)
