"""Staff identity store. No customer models, gateway configuration or shared credentials."""

import hashlib
import json
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from types import MappingProxyType
from typing import Literal
from urllib.parse import unquote
from uuid import UUID, uuid4

import asyncpg
from cryptography.fernet import Fernet
from pydantic import BaseModel, ConfigDict, Field

from . import preflight

Role = Literal["viewer", "support", "provisioning_admin", "security_admin"]
ADMIN = "security_admin"
# One run only. Identifiers are public designations, never authenticators.
QA = MappingProxyType(
    {
        "gate-a-v-7f31@example.invalid": (UUID("ee765e67-bad1-45a6-a68a-1e67673117ee"), "viewer"),
        "gate-a-s-7f31@example.invalid": (UUID("b025363a-2b18-4323-b001-560ce67e6942"), "support"),
        "gate-a-p-7f31@example.invalid": (
            UUID("98ff52fb-ac27-467e-9c4c-7cbd2d34ea5e"),
            "provisioning_admin",
        ),
    }
)


def synthetic(row):
    return QA.get(row["email"]) == (row["id"], row["role"])


LOCK = 55780015
IDLE = 900
LIFE = 28800
ENROLL = 900
EMAIL = r"^[a-z0-9._+%-]+@[a-z0-9.-]+[.][a-z]{2,}$"


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirm: Literal[True]
    reason: Literal[
        "approved_hire",
        "access_review",
        "role_change",
        "lost_device",
        "suspected_compromise",
        "offboarding",
        "verified_recovery",
    ]
    reference: str = Field(pattern=r"^[A-Z]{2,10}-[0-9]{1,10}$")

    def justification(self):
        return self.reason + " " + self.reference


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def now():
    return int(time.time())


def cipher():
    return Fernet(os.environ["OPS_MFA_KEY"].encode())


async def connect(*, operator=False):
    role = preflight.OPERATOR if operator else preflight.ROLE
    url = preflight.endpoint(
        os.environ["OPS_OPERATOR_URL" if operator else "OPS_DATABASE_URL"], role
    )
    return await asyncpg.connect(
        host=preflight.HOST,
        port=preflight.PORT,
        database=preflight.DATABASE,
        user=role,
        password=unquote(url.password),
        ssl=preflight.trust(),
        timeout=5,
        command_timeout=10,
        statement_cache_size=0,
        server_settings={"search_path": "pg_catalog"},
    )


@asynccontextmanager
async def transaction(db):
    async with db.transaction():
        # All mutations and reads share one order, including revocations and CLI recovery.
        await db.execute("SELECT pg_advisory_xact_lock($1)", LOCK)
        yield


def audit_hash(seq, recorded, actor, action, subject, reason, previous):
    return digest(
        json.dumps([seq, recorded, actor, action, subject, reason, previous], separators=(",", ":"))
    )


async def audit(db, actor, action, subject="", reason=""):
    head = await db.fetchrow("SELECT seq,hash FROM ops.audit ORDER BY seq DESC LIMIT 1")
    fields = (
        head["seq"] + 1 if head else 1,
        now(),
        str(actor),
        action,
        str(subject),
        reason,
        head["hash"] if head else "0" * 64,
    )
    await db.execute(
        "INSERT INTO ops.audit VALUES ($1,$2,$3,$4,$5,$6,$7,$8)", *fields, audit_hash(*fields)
    )


def verify(rows):
    prev = "0" * 64
    for i, row in enumerate(rows, 1):
        if (
            row["seq"] != i
            or row["previous"] != prev
            or row["hash"]
            != audit_hash(
                *(
                    row[k]
                    for k in ("seq", "recorded", "actor", "action", "subject", "reason", "previous")
                )
            )
        ):
            return False
        prev = row["hash"]
    return True


async def provision(
    db, email, role, actor, reason, *, recover=False, bootstrap=False, ticket_digest=None
):
    """Caller holds transaction lock and has verified operator authority."""
    if len(email) > 254 or not re.fullmatch(EMAIL, email):
        raise ValueError("Invalid address")
    if email in QA and (bootstrap or (not recover and role != QA[email][1])):
        raise ValueError("Reserved QA identity")
    if bootstrap and await db.fetchval("SELECT EXISTS(SELECT FROM ops.staff)"):
        raise ValueError("Already initialized")
    if recover or bootstrap:
        if not re.fullmatch("[0-9a-f]{64}", ticket_digest or ""):
            raise ValueError("Owner-generated digest required")
        token = None
    else:
        token = secrets.token_urlsafe(32)
        ticket_digest = digest(token)
    if recover:
        uid = await db.fetchval(
            """UPDATE ops.staff SET state='pending',ticket=$2,deadline=$3,
            revision=revision+1,password_hash=NULL,factor=NULL,last_step=-1
            WHERE email=$1 AND state!='suspended' AND revision>0 RETURNING id""",
            email,
            ticket_digest,
            now() + ENROLL,
        )
        if not uid:
            raise ValueError("Recovery unavailable")
        await db.execute("DELETE FROM ops.sessions WHERE staff_id=$1", uid)
        action = "reset_factors"
    else:
        uid = QA[email][0] if email in QA else uuid4()
        await db.execute(
            """INSERT INTO ops.staff(id,email,role,state,ticket,deadline)
            VALUES($1,$2,$3,'pending',$4,$5)""",
            uid,
            email,
            role,
            ticket_digest,
            now() + ENROLL,
        )
        action = ("bootstrap." if bootstrap else "invite.") + role
    await audit(db, actor, action, uid, reason)
    return token
