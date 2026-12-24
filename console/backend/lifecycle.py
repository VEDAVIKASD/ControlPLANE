"""Customer-owned private ASGI application. Never mount on the public console."""

import asyncio
import base64
import hashlib
import secrets
import time
from uuid import uuid4

from argon2 import PasswordHasher
from cryptography.exceptions import InvalidSignature
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import delete, insert, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import load_only

from console.lifecycle_contract import (
    PATH,
    Directory,
    Envelope,
    Monitor,
    Page,
    Result,
    permitted,
    signing_input,
)
from ledger.audit import AuditLedger, AuditRecord
from ledger.platform_models import (
    Account,
    Activation,
    BrowserSession,
    Invitation,
    LifecycleEvent,
    Membership,
    Organization,
    ServiceNonce,
    Workspace,
    WorkspaceKey,
)

dummy_password_hash = PasswordHasher().hash(secrets.token_urlsafe(32))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def require(condition):
    if not condition:
        raise HTTPException(409)


async def directory(db, query):
    # Project named fields only. No credential column or ledger payload in the result.
    stmt = select(
        Account.id, Account.email, Account.lifecycle, Account.revision, Activation.expires_at
    ).outerjoin(Activation, Activation.account_id == Account.id)
    if query.after:
        stmt = stmt.where(Account.id > str(query.after))
    if query.search:
        value = query.search.strip().lower()
        from sqlalchemy import func

        owners = select(Organization.owner_id).where(
            or_(
                func.lower(Organization.name).contains(value, autoescape=True),
                Organization.id.in_(
                    select(Workspace.organization_id).where(
                        or_(
                            func.lower(Workspace.name).contains(value, autoescape=True),
                            Workspace.id == value,
                        )
                    )
                ),
                Organization.id == value,
            )
        )
        stmt = stmt.where(
            or_(Account.email.contains(value, autoescape=True), Account.id.in_(owners))
        )
    rows = (await db.execute(stmt.order_by(Account.id).limit(26))).all()
    customers = []
    for uid, email, state, revision, expires in rows[:25]:
        if expires is not None and state in {"active", "pending", "recovering"}:
            state = (
                "expired"
                if expires <= time.time()
                else "pending"
                if state != "recovering"
                else state
            )
        customers.append(
            {
                "id": uid,
                "email": email,
                "state": state,
                "revision": revision,
                "expires": expires,
                "spaces": [],
            }
        )
    index = {c["id"]: c for c in customers}
    spaces = await db.execute(
        select(
            Organization.owner_id, Organization.id, Organization.name, Workspace.id, Workspace.name
        )
        .join(Workspace, Workspace.organization_id == Organization.id)
        .where(Organization.owner_id.in_(index.keys()))
        .order_by(Organization.name, Workspace.name)
    )
    for owner, org, title, wid, name in spaces:
        index[owner]["spaces"].append(
            {"organization_id": org, "organization": title, "id": wid, "name": name}
        )
    return Page.model_validate({"customers": customers, "more": len(rows) > 25}, strict=False)


async def add_space(db, uid, cmd):
    if cmd.organization_id:
        oid = str(cmd.organization_id)
        require(
            await db.scalar(
                select(Organization.id).where(Organization.id == oid, Organization.owner_id == uid)
            )
        )
    else:
        oid = str(uuid4())
        db.add(Organization(id=oid, owner_id=uid, name=cmd.organization))
        await db.flush()
    wid = str(uuid4())
    await db.execute(
        insert(Workspace.__table__).values(
            id=wid, organization_id=oid, name=cmd.workspace, policy="customer_support"
        )
    )
    await db.flush()
    db.add(Membership(workspace_id=wid, account_id=uid, role="owner"))
    return wid


async def invalidate(db, uid, owned):
    await db.execute(
        delete(BrowserSession)
        .execution_options(synchronize_session=False)
        .where(BrowserSession.account_id == uid)
    )
    await db.execute(
        update(WorkspaceKey)
        .execution_options(synchronize_session=False)
        .where(or_(WorkspaceKey.creator_id == uid, WorkspaceKey.workspace_id.in_(owned)))
        .values(revoked=True)
    )
    await db.execute(
        delete(Invitation)
        .execution_options(synchronize_session=False)
        .where(or_(Invitation.issuer_id == uid, Invitation.workspace_id.in_(owned)))
    )


def receipt(event):
    return Result.model_validate(
        {
            "operation": event.operation,
            "account": event.account_id,
            "revision": event.revision,
            "workspace": event.workspace_id,
        },
        strict=False,
    )


async def apply(db, envelope):
    cmd = envelope.command
    action = cmd.action
    actor = str(envelope.actor)
    operation = str(cmd.operation)
    fingerprint = digest(actor + ":" + envelope.role + ":" + cmd.model_dump_json())
    await db.execute(text("SELECT pg_advisory_xact_lock(55780016)"))
    if not 0 <= int(time.time()) - envelope.issued < 30:
        raise HTTPException(403)
    old = await db.get(LifecycleEvent, operation)
    if old:
        require(old.fingerprint == fingerprint)
        return receipt(old)
    now = int(time.time())
    if action == "provision":
        uid = str(uuid4())
        account = Account(
            id=uid,
            email=cmd.email,
            password_hash=dummy_password_hash,
            recovery_hash=digest(secrets.token_urlsafe(32)),
            revision=1,
            lifecycle="pending",
        )
        db.add(account)
        await db.flush()
        wid = await add_space(db, uid, cmd)
        db.add(
            Activation(account_id=uid, workspace_id=wid, digest=cmd.digest, expires_at=now + 900)
        )
    else:
        uid = str(cmd.account)
        account = await db.scalar(
            select(Account)
            .options(load_only(Account.id, Account.lifecycle, Account.revision))
            .where(Account.id == uid)
            .with_for_update()
        )
        require(account and account.revision == cmd.revision and account.lifecycle != "offboarded")
        pending = await db.get(Activation, uid, with_for_update=True)
        owned = select(Workspace.id).join(Organization).where(Organization.owner_id == uid)
        wid = await db.scalar(owned.order_by(Workspace.id).limit(1))
        require(wid)
        if action == "offboard":
            await invalidate(db, uid, owned)
            await db.execute(
                delete(Activation)
                .execution_options(synchronize_session=False)
                .where(Activation.account_id == uid)
            )
            await db.execute(
                delete(Membership)
                .execution_options(synchronize_session=False)
                .where(or_(Membership.account_id == uid, Membership.workspace_id.in_(owned)))
            )
            # Clearing is deferred until the database verifies both offboarding records.
            account.password_hash = dummy_password_hash
            account.recovery_hash = digest(secrets.token_urlsafe(32))
            account.lifecycle = "offboarded"
        elif action == "reactivate":
            require(account.lifecycle == "suspended")
            account.lifecycle = "recovering" if pending else "active"
        elif action == "suspend":
            require(account.lifecycle != "suspended")
            await invalidate(db, uid, owned)
            if pending:
                pending.expires_at = 0
            account.lifecycle = "suspended"
        elif action == "reissue":
            require(pending and account.lifecycle != "suspended" and pending.digest != cmd.digest)
            pending.digest = cmd.digest
            pending.expires_at = now + 900
            wid = pending.workspace_id
        else:
            require(account.lifecycle == "active" and not pending)
            if action == "recover":
                await invalidate(db, uid, owned)
                account.lifecycle = "recovering"
                account.password_hash = dummy_password_hash
                account.recovery_hash = digest(secrets.token_urlsafe(32))
                db.add(
                    Activation(
                        account_id=uid, workspace_id=wid, digest=cmd.digest, expires_at=now + 900
                    )
                )
            else:
                require(action in {"organization", "workspace"})
                wid = await add_space(db, uid, cmd)
        account.revision += 1
    event = LifecycleEvent(
        operation=operation,
        fingerprint=fingerprint,
        ticket_fingerprint=digest("ticket:" + cmd.digest) if cmd.digest else None,
        account_id=uid,
        actor=actor,
        action=action,
        reference=cmd.reference,
        recorded=now,
        revision=account.revision,
        workspace_id=wid,
    )
    db.add(event)
    await AuditLedger(db).record(
        AuditRecord(
            request_id=operation,
            tenant_id=wid,
            kind="lifecycle",
            policy_name="customer_lifecycle",
            decision="ALLOW",
            action={
                "operation": action,
                "actor": actor,
                "account_id": uid,
                "reference": cmd.reference,
                "reason": cmd.reason,
                "revision": account.revision,
            },
        ),
        commit=False,
    )
    return receipt(event)


def private_app(sessions, public_key, origin, guard=None):
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)

    @app.post(PATH)
    async def handle(request: Request):
        def reject(status):
            return JSONResponse(
                {"detail": "Command unavailable."}, status, headers={"Cache-Control": "no-store"}
            )

        if (
            request.headers.getlist("host") != [origin.removeprefix("https://")]
            or request.scope.get("raw_path", b"") != PATH.encode()
            or request.url.query
            or len(request.headers.getlist("x-cp-signature")) > 1
        ):
            return reject(403)
        if any(h in request.headers for h in ("origin", "cookie", "authorization")):
            return reject(403)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 8192:
                return reject(413)
            raw.extend(chunk)
        try:
            public_key.verify(
                base64.b64decode(request.headers.get("x-cp-signature", ""), validate=True),
                signing_input(origin, bytes(raw)),
            )
            envelope = Envelope.model_validate_json(raw)
        except (InvalidSignature, ValueError, ValidationError):
            return reject(403)
        now = int(time.time())
        if not 0 <= now - envelope.issued < 30 or not permitted(
            envelope.role, envelope.command.action
        ):
            return reject(403)
        try:
            async with asyncio.timeout(4), sessions.begin() as db:
                await db.execute(text("SET LOCAL statement_timeout = '3s'"))
                if guard:
                    await guard(db)
                await db.execute(delete(ServiceNonce).where(ServiceNonce.expires <= now))
                db.add(ServiceNonce(nonce=str(envelope.nonce), expires=now + 60))
                await db.flush()
            # Consume the nonce even if a later business rule rejects the command.
            async with asyncio.timeout(4), sessions.begin() as db:
                if isinstance(envelope.command, Monitor):
                    await db.execute(
                        text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                    )
                if guard:
                    await guard(db)
                await db.execute(text("SET LOCAL statement_timeout = '3s'"))
                if int(time.time()) - envelope.issued >= 30:
                    return reject(403)
                if isinstance(envelope.command, Monitor):
                    from console.backend.monitoring import snapshot

                    result = await snapshot(db, envelope.command)
                elif isinstance(envelope.command, Directory):
                    result = await directory(db, envelope.command)
                else:
                    result = await apply(db, envelope)
            return JSONResponse(
                result.model_dump(mode="json"), headers={"Cache-Control": "no-store"}
            )
        except HTTPException as exc:
            return reject(exc.status_code)
        except IntegrityError:
            return reject(409)
        except Exception:  # noqa: BLE001 - never expose SQL or activation details
            return reject(503)

    return app


def local_service():
    """Uvicorn factory for the isolated local customer service process."""
    import os
    import re
    import ssl
    from urllib.parse import urlsplit

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from sqlalchemy.ext.asyncio import create_async_engine

    from ledger.db import get_sessionmaker

    url = os.environ["LIFECYCLE_LOCAL_DB"]
    target = urlsplit(url)
    if (
        "VERCEL" in os.environ
        or "VERCEL_ENV" in os.environ
        or "OPS_LIFECYCLE_SIGNING_KEY" in os.environ
        or target.hostname != "127.0.0.1"
        or target.query
        or not re.fullmatch(r"/customer_test_[a-f0-9]{32}", target.path)
        or not re.fullmatch(r"lifecycle_[a-f0-9]{32}", target.username or "")
        or target.scheme != "postgresql+asyncpg"
    ):
        raise RuntimeError("Disposable customer DB required")
    public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(os.environ["LIFECYCLE_PUBLIC_KEY"]))
    tls = ssl.create_default_context(cafile=os.environ["LIFECYCLE_DATABASE_CA"])
    engine = create_async_engine(url, hide_parameters=True, connect_args={"ssl": tls})
    port = int(os.environ["LIFECYCLE_LOCAL_PORT"])
    from console.backend.lifecycle_preview import verify

    async def guard(db):
        await verify(db, target.path[1:], target.username, target.hostname)

    return private_app(get_sessionmaker(engine), public, f"https://127.0.0.1:{port}", guard)
