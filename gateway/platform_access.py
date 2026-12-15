"""Resolve workspace identities against the database on each request."""
import hashlib
import os
import time
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import select

from ledger.platform_models import (
    Account,
    BrowserSession,
    Membership,
    Organization,
    Workspace,
    WorkspaceKey,
)

SESSION_COOKIE = "cp_platform_session"
KEY_PREFIX = "cp_live_"
MANAGERS = {"owner", "admin"}
BUILDERS = MANAGERS | {"developer"}


def enabled():
    return os.getenv("CONTROLPLANE_PLATFORM_ENABLED") == "1"


def shared_inference_allowed(tenant):
    workspaces = os.getenv("CONTROLPLANE_SHARED_WORKSPACES", "").split(",")
    return os.getenv("CONTROLPLANE_PLATFORM_SHARED_INFERENCE") == "1" and tenant in {
        value.strip() for value in workspaces if value.strip()
    }


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def workspace_id(value):
    try:
        parsed = UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(400, "Choose a workspace.") from None
    if str(parsed) != value:
        raise HTTPException(400, "Invalid workspace ID.")
    return value


def require_browser_write(request):
    if request.headers.get("x-controlplane-csrf") != "1" or request.headers.get(
        "sec-fetch-site", "none"
    ) not in {"same-origin", "none"}:
        raise HTTPException(403, "Same-origin request required.")


async def session_account(session, request):
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 128:
        raise HTTPException(401, "Sign in to continue.")
    record = await session.get(BrowserSession, digest(token))
    if not record or record.expires_at <= time.time():
        raise HTTPException(401, "Sign in to continue.")
    stmt = select(Account.id).where(Account.id == record.account_id, Account.lifecycle == "active")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        stmt = stmt.with_for_update(read=True)
    if not await session.scalar(stmt):
        raise HTTPException(401, "Sign in to continue.")
    if request.method not in {"GET","HEAD","OPTIONS"}:
        # Recovery may have deleted the session while we waited on the account lock.
        live=await session.scalar(select(BrowserSession.digest).where(
            BrowserSession.digest==digest(token),BrowserSession.expires_at>int(time.time())
        ).with_for_update(read=True))
        if not live:raise HTTPException(401,"Sign in to continue.")
    return record.account_id


async def membership(session, account, tenant, roles=None, *, lock=False):
    # Freeze owned workspaces for all collaborators. Serialize new credentials with suspension.
    owner = (select(Account.id).join(Organization, Organization.owner_id == Account.id)
             .join(Workspace, Workspace.organization_id == Organization.id)
             .where(Workspace.id == workspace_id(tenant), Account.lifecycle == "active"))
    if not await session.scalar(owner.with_for_update(read=True, of=Account)):
        raise HTTPException(403, "Workspace access denied.")
    row = await session.get(Membership, (workspace_id(tenant), account), with_for_update=lock)
    if not row or (roles is not None and row.role not in roles):
        raise HTTPException(403, "Workspace access denied.")
    return row


async def key_workspace(session, token, scope):
    if not token.startswith(KEY_PREFIX) or len(token) != len(KEY_PREFIX) + 43:
        raise HTTPException(401, "Invalid workspace key.")
    stmt = (
        select(Workspace)
        .join(WorkspaceKey, WorkspaceKey.workspace_id == Workspace.id)
        .join(Membership, (Membership.workspace_id == Workspace.id)
              & (Membership.account_id == WorkspaceKey.creator_id))
        .join(Organization, Workspace.organization_id == Organization.id)
        .where(Organization.owner_id.in_(select(Account.id).where(Account.lifecycle == "active")),
               WorkspaceKey.creator_id.in_(select(Account.id).where(Account.lifecycle == "active")),
               WorkspaceKey.digest == digest(token), WorkspaceKey.revoked.is_(False),
               WorkspaceKey.scope == scope, Membership.role.in_(BUILDERS))
    )
    workspace = await session.scalar(stmt)
    if not workspace:
        raise HTTPException(401, "Invalid workspace key for this operation.")
    return workspace


def provider_fernet():
    try:
        return Fernet(os.environ["CONTROLPLANE_PROVIDER_ENCRYPTION_KEY"].encode())
    except (KeyError, ValueError):
        raise HTTPException(503, "Workspace credential storage unavailable.") from None


def encrypt_provider_key(tenant, key):
    return provider_fernet().encrypt(f"{tenant}:{key}".encode()).decode()


def decrypt_provider_key(tenant, ciphertext):
    try:
        bound_tenant, key = provider_fernet().decrypt(ciphertext.encode()).decode().split(":", 1)
        if bound_tenant == tenant:
            return key
    except (InvalidToken, ValueError):
        pass
    raise HTTPException(503, "Workspace credential unavailable.")
