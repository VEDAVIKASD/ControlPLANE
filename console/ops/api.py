"""Deny-by-default staff routes. All data lives in the dedicated operations database."""

import asyncio
import os
import re
import secrets
from functools import lru_cache
from typing import Literal
from uuid import UUID, uuid4

import asyncpg
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.routing import Match

from console.lifecycle_contract import Change as CustomerChange
from console.lifecycle_contract import Directory, Monitor, permitted

from . import core as c
from . import incidents, lifecycle

COOKIE = "__Host-cp_ops"
PASSWORD = PasswordHasher()
PUBLIC = {"login", "begin", "finish"}
MEMBER = {"monitor", "incident_list", "customers", "customer_change", "me", "logout", "end_session"}
SECURITY = {"incident_change", "incident_scan", "directory", "invite", "change", "history", "retire"}


@lru_cache(maxsize=1)
def dummy():
    return PASSWORD.hash(secrets.token_urlsafe(32))


def denied(status=401):
    return JSONResponse(
        {"detail": "Staff authentication failed." if status == 401 else "Try again later."}, status
    )


def authorized_identity(row):
    return not c.preflight.QA_ONLY or (
        row["role"] == c.ADMIN and row["email"] == c.preflight.QA_ADMIN
    )


async def active_staff(db, request):
    user = await db.fetchrow(
        """SELECT s.id sid,u.id,u.email,u.role,u.revision
        FROM ops.sessions s JOIN ops.staff u ON u.id=s.staff_id
        WHERE s.digest=$1 AND u.state='active' AND s.touched>$2 AND s.issued>$3""",
        c.digest(request.cookies.get(COOKIE, "")),
        c.now() - c.IDLE,
        c.now() - c.LIFE,
    )
    if not user or not authorized_identity(user):
        raise HTTPException(401, "Staff sign-in required.")
    return user


async def boundary(request: Request):
    name = request.scope["route"].name
    if name not in PUBLIC | MEMBER | SECURITY:
        raise HTTPException(403, "Access denied.")
    if c.preflight.QA_ONLY and name in {
        "invite", "change", "retire"
    }:
        raise HTTPException(403, "Administrator-only evaluation.")
    forbidden = False
    db = await c.connect()
    try:
        if name in {"monitor", "incident_scan"}:
            async with c.transaction(db):
                actor = await active_staff(db, request)
                try:
                    if name == "incident_scan":
                        request.state.approval = incidents.Approval.model_validate_json(
                            await request.body()
                        )
                        cmd = Monitor(action="overview")
                    else:
                        cmd = Monitor.model_validate_json(await request.body())
                except ValueError:
                    raise HTTPException(422, "Invalid monitoring scope.") from None
                forbidden = not permitted(actor["role"], cmd.action) or (
                    name == "incident_scan" and actor["role"] != c.ADMIN
                )
                await c.audit(
                    db,
                    actor["id"],
                    ("access_denied." if forbidden else "intent.") + name,
                    cmd.workspace or "platform",
                )
            if forbidden:
                raise HTTPException(403, "Restricted monitoring scope.")
            # No staff lock is held across a remote telemetry read.
            try:
                request.state.metrics = await lifecycle.send(actor, cmd, request.headers.getlist("x-vercel-oidc-token"))
                request.state.conflict = request.state.metrics is None
            except Exception:  # noqa: BLE001 - never relay transport failures
                request.state.metrics = None
                request.state.conflict = False
            request.state.scope_id = cmd.workspace
            request.state.gateway = (
                await lifecycle.health() if name == "monitor" and not cmd.workspace else None
            )
        # Persist a signed-command intent before dispatch. Recheck the session under
        # the same staff lock afterwards, including any intervening role change.
        if name in {"customers", "customer_change"}:
            async with c.transaction(db):
                actor = await active_staff(db, request)
                try:
                    model = Directory if name == "customers" else CustomerChange
                    cmd = model.model_validate_json(await request.body())
                except ValueError:
                    raise HTTPException(422, "Invalid lifecycle request.") from None
                request.state.command = cmd
                forbidden = not permitted(actor["role"], cmd.action)
                await c.audit(
                    db,
                    actor["id"],
                    ("access_denied." if forbidden else "intent.") + cmd.action,
                    getattr(cmd, "operation", ""),
                    getattr(cmd, "reference", ""),
                )
            if forbidden:
                raise HTTPException(403, "Restricted customer action.")
        async with c.transaction(db):
            request.state.db = db
            if name not in PUBLIC:
                user = await active_staff(db, request)
                if (name in SECURITY and user["role"] != c.ADMIN) or (
                    name in {"customers", "customer_change", "monitor", "incident_scan"}
                    and (
                        user["sid"] != actor["sid"]
                        or user["role"] != actor["role"]
                        or not permitted(user["role"], cmd.action)
                    )
                ):
                    await c.audit(db, user["id"], "access_denied." + name)
                    forbidden = True
                else:
                    request.state.user = user
                    await db.execute(
                        "UPDATE ops.sessions SET touched=$1 WHERE id=$2", c.now(), user["sid"]
                    )
            if not forbidden:
                yield
        if forbidden:
            raise HTTPException(403, "Security administrator required.")
    finally:
        await db.close()


router = APIRouter(
    prefix="/api/ops", dependencies=[Depends(boundary, scope="function")], include_in_schema=False
)


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Start(Inputs):
    ticket: SecretStr = Field(min_length=43, max_length=43)
    password: SecretStr = Field(min_length=15, max_length=128)


class Finish(Inputs):
    challenge: SecretStr = Field(min_length=43, max_length=43)
    code: SecretStr = Field(min_length=6, max_length=6)


class Login(Inputs):
    email: str = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)
    code: SecretStr = Field(min_length=6, max_length=6)


class Invite(c.Change):
    email: str = Field(pattern=c.EMAIL, max_length=254)
    role: c.Role


class Update(c.Change):
    revision: int = Field(gt=0)
    action: Literal["suspend", "restore", "revoke", "role"]
    role: c.Role | None = None


async def allowed(db, identifier):
    # Bound work even when clients rotate identifiers. No forwarded IP trust.
    now = c.now()
    await db.execute("DELETE FROM ops.throttle WHERE until_time<=$1", now)
    for key, limit in [("global", 80), (c.digest(identifier), 5)]:
        count = await db.fetchval(
            """INSERT INTO ops.throttle VALUES($1,1,$2)
        ON CONFLICT(bucket) DO UPDATE SET hits=ops.throttle.hits+1 RETURNING hits""",
            key,
            now + 300,
        )
        if count > limit:
            if count == limit + 1:
                await c.audit(db, "anonymous", "throttled")
            return False
    return True


async def reject(db):
    await c.audit(db, "anonymous", "authentication_failed")
    return denied()


@router.post("/enroll")
async def begin(request: Request, data: Start):
    db = request.state.db
    token = data.ticket.get_secret_value()
    if not await allowed(db, token):
        return denied(429)
    row = await db.fetchrow(
        "SELECT id,email,role FROM ops.staff WHERE ticket=$1 AND deadline>$2 AND state='pending'",
        c.digest(token),
        c.now(),
    )
    password = data.password.get_secret_value()
    if not row or not authorized_identity(row) or len(password.strip()) < 15:
        return await reject(db)
    uid = row["id"]
    key = pyotp.random_base32()
    challenge = secrets.token_urlsafe(32)
    hashed = await asyncio.to_thread(PASSWORD.hash, password)
    await db.execute(
        """UPDATE ops.staff SET password_hash=$1,factor=$2,ticket=$3,state='enrolling',
        revision=revision+1 WHERE id=$4""",
        hashed,
        c.cipher().encrypt((str(uid) + ":" + key).encode()),
        c.digest(challenge),
        uid,
    )
    await c.audit(db, uid, "enrollment_started")
    return {"secret": key, "challenge": challenge, "account": str(uid)}


async def authenticate(request, response, row, code):
    db = request.state.db
    now = c.now()
    if not row or row["last_step"] >= now // 30 or not re.fullmatch("[0-9]{6}", code):
        return await reject(db)
    uid, secret = c.cipher().decrypt(row["factor"]).decode().split(":")
    if uid != str(row["id"]) or not pyotp.TOTP(secret).verify(code, for_time=now):
        return await reject(db)
    enroll = row["state"] == "enrolling"
    await db.execute(
        """UPDATE ops.staff SET last_step=$1,ticket=NULL,deadline=NULL,state='active',
        revision=revision+$2 WHERE id=$3""",
        now // 30,
        int(enroll),
        row["id"],
    )
    token = secrets.token_urlsafe(32)
    await db.execute(
        "DELETE FROM ops.sessions WHERE digest=$1 OR touched<=$2 OR issued<=$3",
        c.digest(request.cookies.get(COOKIE, "")),
        now - c.IDLE,
        now - c.LIFE,
    )
    await db.execute(
        "INSERT INTO ops.sessions VALUES($1,$2,$3,$4,$4)", uuid4(), row["id"], c.digest(token), now
    )
    await c.audit(db, uid, "enrolled" if enroll else "signed_in")
    response.set_cookie(
        COOKIE, token, max_age=c.LIFE, httponly=True, secure=True, samesite="strict", path="/"
    )
    return {"ok": True}


@router.post("/verify")
async def finish(request: Request, response: Response, data: Finish):
    db = request.state.db
    challenge = data.challenge.get_secret_value()
    if not await allowed(db, challenge):
        return denied(429)
    row = await db.fetchrow(
        "SELECT * FROM ops.staff WHERE ticket=$1 AND deadline>$2 AND state='enrolling'",
        c.digest(challenge),
        c.now(),
    )
    if row and not authorized_identity(row):
        return await reject(db)
    return await authenticate(request, response, row, data.code.get_secret_value())


@router.post("/login")
async def login(request: Request, response: Response, data: Login):
    db = request.state.db
    email = data.email.strip().lower()
    if not await allowed(db, email):
        return denied(429)
    row = await db.fetchrow("SELECT * FROM ops.staff WHERE email=$1 AND state='active'", email)
    try:
        await asyncio.to_thread(
            PASSWORD.verify,
            row["password_hash"] if row else dummy(),
            data.password.get_secret_value(),
        )
    except VerifyMismatchError:
        return await reject(db)
    if row and not authorized_identity(row):
        return await reject(db)
    return await authenticate(request, response, row, data.code.get_secret_value())


@router.get("/me")
async def me(request: Request):
    db, user = request.state.db, request.state.user
    sessions = await db.fetch(
        """SELECT id,issued,touched FROM ops.sessions WHERE staff_id=$1
        AND touched>$2 AND issued>$3 ORDER BY issued DESC""",
        user["id"],
        c.now() - c.IDLE,
        c.now() - c.LIFE,
    )
    return {**dict(user), "sessions": [dict(s) for s in sessions]}


@router.post("/logout")
async def logout(request: Request, response: Response):
    db, user = request.state.db, request.state.user
    await db.execute("DELETE FROM ops.sessions WHERE id=$1", user["sid"])
    await c.audit(db, user["id"], "signed_out")
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return {"ok": True}


@router.post("/sessions/{sid}")
async def end_session(request: Request, sid: UUID, data: c.Change):
    db, user = request.state.db, request.state.user
    if not await db.fetchval(
        "DELETE FROM ops.sessions WHERE staff_id=$1 AND id=$2 RETURNING id", user["id"], sid
    ):
        raise HTTPException(404, "Session unavailable.")
    await c.audit(db, user["id"], "session_revoked", sid, data.justification())
    return {"ok": True}


@router.get("/staff")
async def directory(request: Request):
    return [
        {**dict(r), "synthetic": c.synthetic(r)}
        for r in await request.state.db.fetch(
            "SELECT id,email,role,state,revision FROM ops.staff ORDER BY email"
        )
    ]


@router.post("/staff")
async def invite(request: Request, data: Invite):
    if data.email in c.QA and data.role != c.QA[data.email][1]:
        raise HTTPException(409, "Reserved QA identity.")
    try:
        ticket = await c.provision(
            request.state.db, data.email, data.role, request.state.user["id"], data.justification()
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(409, "Account already exists.") from None
    return {"ticket": ticket}


class Retirement(c.Change):
    revision: int = Field(gt=0, le=2147483647)
    reason: Literal["offboarding"]


@router.post("/staff/{uid}/retire")
async def retire(request: Request, uid: UUID, data: Retirement):
    # boundary holds the staff transaction lock from authentication through audit.
    db, user = request.state.db, request.state.user
    row = await db.fetchrow(
        "SELECT id,email,role,state,revision FROM ops.staff WHERE id=$1 FOR UPDATE", uid
    )
    if not row or uid == user["id"] or user["role"] != c.ADMIN or not c.synthetic(row):
        raise HTTPException(403, "Retirement restricted.")
    if (
        row["revision"] == -data.revision
        and row["state"] == "suspended"
        and await db.fetchval(
            """SELECT EXISTS(SELECT FROM ops.audit WHERE actor=$1 AND subject=$2
               AND action='retire_qa' AND reason=$3)""",
            str(user["id"]),
            str(uid),
            data.justification(),
        )
    ):
        return {"ok": True}
    if row["revision"] != data.revision:
        raise HTTPException(409, "Refresh staff access.")
    # Legacy clients and the accepted server require a strictly positive revision.
    # A negative revision blocks restoration even through that earlier deployment.
    await db.execute(
        """UPDATE ops.staff SET state='suspended',revision=-revision,
           password_hash=NULL,factor=NULL,last_step=-1,ticket=NULL,deadline=NULL
           WHERE id=$1""",
        uid,
    )
    await db.execute("DELETE FROM ops.sessions WHERE staff_id=$1", uid)
    await c.audit(db, user["id"], "retire_qa", uid, data.justification())
    return {"ok": True}


@router.post("/staff/{uid}")
async def change(request: Request, uid: UUID, data: Update):
    db, user = request.state.db, request.state.user
    if uid == user["id"]:
        raise HTTPException(403, "Self-management is restricted.")
    row = await db.fetchrow("SELECT id,email,state,role,revision FROM ops.staff WHERE id=$1", uid)
    if not row or row["revision"] <= 0 or data.revision != row["revision"]:
        raise HTTPException(409, "Refresh staff access.")
    state, role = row["state"], row["role"]
    action = data.action
    if action == "role" and c.synthetic(row):
        raise HTTPException(403, "Fixed QA role.")
    if action == "role" and state == "active" and data.role and data.role != role:
        role = data.role
        action += "." + role
    elif action == "suspend" and state != "suspended":
        state = "suspended"
    elif action == "restore" and state == "suspended":
        # The private operator must re-verify identity after suspension.
        state = "pending"
    elif action != "revoke":
        raise HTTPException(409, "Invalid transition.")
    await db.execute(
        """UPDATE ops.staff SET state=$2,role=$3,revision=revision+1,
        ticket=CASE WHEN $2='suspended' THEN NULL ELSE ticket END WHERE id=$1""",
        uid,
        state,
        role,
    )
    await db.execute("DELETE FROM ops.sessions WHERE staff_id=$1", uid)
    await c.audit(db, user["id"], action, uid, data.justification())
    return {"ok": True}


@router.get("/audit")
async def history(request: Request, before: int | None = None):
    return [
        dict(r)
        for r in await request.state.db.fetch(
            """SELECT * FROM ops.audit
        WHERE ($1::bigint IS NULL OR seq<$1) ORDER BY seq DESC LIMIT 100""",
            before,
        )
    ]


async def operations_response(request, call_next):
    # A new route on the parent app must not silently inherit staff access.
    if not any(route.matches(request.scope)[0] == Match.FULL for route in router.routes):
        return JSONResponse({"detail": "Unknown staff operation."}, 404)
    origin = os.getenv("OPS_ORIGIN", "")
    headers = request.headers
    if not origin.startswith("https://") or not all(
        os.getenv(k) for k in ("OPS_DATABASE_URL", "OPS_MFA_KEY")
    ):
        return JSONResponse({"detail": "Staff access unavailable."}, 503)
    if (
        "https://" + headers.get("host", "") != origin
        or headers.get("origin", origin) != origin
        or "authorization" in headers
        or headers.get("sec-fetch-site", "same-origin") != "same-origin"
        or headers.get("x-cp-ops") != "1"
        or (
            request.method != "GET"
            and (
                headers.get("origin") != origin
                or headers.get("content-type", "").split(";")[0] != "application/json"
            )
        )
    ):
        return JSONResponse({"detail": "Staff request denied."}, 403)
    # There are no uploads. Bound bodies before parsing or acquiring a DB connection.
    if request.method == "POST":
        length = headers.get("content-length", "")
        if not re.fullmatch("[0-9]{1,4}", length) or int(length) > 8192:
            return JSONResponse({"detail": "A bounded request is required."}, 413)
        if len(await request.body()) != int(length):
            return JSONResponse({"detail": "Invalid body size."}, 400)
    try:
        return await call_next(request)
    except Exception:  # noqa: BLE001 - suppress database and cryptographic failure details
        return JSONResponse({"detail": "Staff service unavailable."}, 503)


async def dispatch(request):
    cmd = request.state.command
    actor = request.state.user
    subject = str(getattr(cmd, "operation", ""))
    reason = getattr(cmd, "reference", "")
    if isinstance(cmd, CustomerChange):
        reason = cmd.reason + " " + reason + " " + str(cmd.account or "new")
    try:
        result = await lifecycle.send(actor, cmd, request.headers.getlist("x-vercel-oidc-token"))
    except Exception:  # noqa: BLE001 - keep transport and validation errors private
        await c.audit(request.state.db, actor["id"], "unknown." + cmd.action, subject, reason)
        return JSONResponse({"detail": "Check history before retrying."}, 503)
    if result is None:
        await c.audit(request.state.db, actor["id"], "conflict." + cmd.action, subject, reason)
        return JSONResponse({"detail": "Refresh customer state."}, 409)
    if isinstance(cmd, CustomerChange) and not cmd.account:
        reason = reason.removesuffix("new") + str(result.account)
    # Reconciliation retries record a new attempt but only one confirmed mutation.
    replay = isinstance(cmd, CustomerChange) and await request.state.db.fetchval(
        "SELECT EXISTS(SELECT FROM ops.audit WHERE subject=$1 AND action=$2 AND actor=$3)",
        subject,
        "customer." + cmd.action,
        str(actor["id"]),
    )
    await c.audit(
        request.state.db,
        actor["id"],
        ("reconciled." if replay else "customer.") + cmd.action,
        subject,
        reason,
    )
    return result


@router.post("/customers/search")
async def customers(request: Request):
    return await dispatch(request)


@router.post("/customers/change")
async def customer_change(request: Request):
    return await dispatch(request)


@router.post("/monitor")
async def monitor(request: Request):
    state = request.state
    await c.audit(
        state.db,
        state.user["id"],
        "monitor.read" if state.metrics else "monitor.unavailable",
        state.scope_id or "platform",
    )
    if state.conflict:
        return JSONResponse({"detail": "Scope unavailable."}, 409)
    return {"snapshot": state.metrics, "gateway": state.gateway}


@router.get("/incidents")
async def incident_list(request: Request):
    return {
        "incidents": await incidents.streams(request.state.db),
        "thresholds": incidents.thresholds(),
    }


@router.post("/incidents/change")
async def incident_change(request: Request, data: incidents.Update):
    return await incidents.change(request, data)


@router.post("/incidents/scan")
async def incident_scan(request: Request):
    if not request.state.metrics:
        return JSONResponse({"detail": "No fresh measurements."}, 503)
    return await incidents.scan(request, request.state.metrics, request.state.approval)
