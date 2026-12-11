"""Browser account, workspace and credential management."""
import os
import re
import secrets
import time
from typing import Annotated, Literal
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, SecretStr, StringConstraints
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from gateway.access import hosted
from gateway.platform_access import (
    shared_inference_allowed,
    BUILDERS,
    KEY_PREFIX,
    MANAGERS,
    SESSION_COOKIE,
    digest,
    enabled,
    encrypt_provider_key,
    membership,
    require_browser_write,
    session_account,
)
from ledger.platform_models import (
    Account,
    BrowserSession,
    Invitation,
    LoginBucket,
    Membership,
    Organization,
    Workspace,
    WorkspaceKey,
)
from policy.loader import load_all_policies

SESSION_AGE = 12 * 60 * 60
INVITATION_AGE = 24 * 60 * 60
hasher = PasswordHasher()
dummy_password_hash = hasher.hash(secrets.token_urlsafe())
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Role = Literal["admin", "developer", "viewer"]
Scope = Literal["inference", "audit:read"]
WorkspaceRole = Annotated[str, StringConstraints(max_length=36)]


async def session_for(request: Request):
    if not enabled():
        raise HTTPException(503, "Developer platform is unavailable.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        require_browser_write(request)
    async with request.app.state.sessionmaker() as session:
        yield session


Session = Annotated[AsyncSession, Depends(session_for)]
router = APIRouter(prefix="/api/platform")


async def account_for(request: Request, session: Session):
    return await session_account(session, request)


User = Annotated[str, Depends(account_for)]


class Login(BaseModel):
    email: str
    password: SecretStr


class Recovery(Login):
    recovery_code: SecretStr


class NewWorkspace(BaseModel):
    name: Name
    organization_name: Name | None = None
    organization_id: WorkspaceRole | None = None


class NewKey(BaseModel):
    name: Name
    scope: Scope


class InviteRole(BaseModel):
    role: Role


class Redeem(BaseModel):
    code: SecretStr


class PolicyAssignment(BaseModel):
    policy: str


class ProviderSettings(BaseModel):
    api_key: SecretStr


def email_address(value):
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise HTTPException(400, "Enter a valid email address.")
    return value


def password_value(value, *, new=False):
    password = value.get_secret_value()
    minimum = 12 if new else 1
    if not minimum <= len(password) <= 128:
        raise HTTPException(400, f"Password must contain {minimum} to 128 characters.")
    return password


async def limit_attempts(session, request, action, identity):
    # Vercel sets its own forwarded-for header. Other deployments use the peer address.
    peer = request.client.host if request.client else "unknown"
    if hosted() and request.headers.get("x-vercel-forwarded-for"):
        peer = request.headers["x-vercel-forwarded-for"].split(",")[0].strip()
    now = int(time.time()) // 900
    insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
    await session.execute(delete(LoginBucket).where(LoginBucket.window < now - 1))
    limited = False
    for value, ceiling in ((f"peer:{peer}", 30), (f"account:{identity}", 10)):
        query = insert(LoginBucket).values(digest=digest(f"{action}:{value}:{now}"), window=now, attempts=1)
        query = query.on_conflict_do_update(
            index_elements=[LoginBucket.digest], set_={"attempts": LoginBucket.attempts + 1}
        ).returning(LoginBucket.attempts)
        limited |= (await session.scalar(query)) > ceiling
    await session.commit()
    if limited:
        raise HTTPException(429, "Too many attempts. Try again later.")


async def issue_session(session, request, response, account):
    previous = request.cookies.get(SESSION_COOKIE)
    if previous:
        await session.execute(delete(BrowserSession).where(BrowserSession.digest == digest(previous)))
    await session.execute(delete(BrowserSession).where(BrowserSession.expires_at <= int(time.time())))
    token = secrets.token_urlsafe(32)
    session.add(BrowserSession(digest=digest(token), account_id=account, expires_at=int(time.time()) + SESSION_AGE))
    await session.commit()
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_AGE, path="/api", secure=hosted(),
                        httponly=True, samesite="strict")


@router.post("/register", status_code=201)
async def register(data: Login, request: Request, session: Session):
    email = email_address(data.email)
    password = password_value(data.password, new=True)
    await limit_attempts(session, request, "register", email)
    recovery = secrets.token_urlsafe(32)
    session.add(Account(id=str(uuid4()), email=email,
                        password_hash=await run_in_threadpool(hasher.hash, password),
                        recovery_hash=digest(recovery)))
    try:
        await session.commit()
    except IntegrityError:
        raise HTTPException(409, "Unable to register with this address.") from None
    return {"recovery_code": recovery}


@router.post("/login")
async def login(data: Login, request: Request, response: Response, session: Session):
    email = email_address(data.email)
    password = password_value(data.password)
    await limit_attempts(session, request, "login", email)
    account = await session.scalar(select(Account).where(Account.email == email))
    encoded = account.password_hash if account else dummy_password_hash
    if not await run_in_threadpool(_verify, encoded, password) or not account:
        raise HTTPException(401, "Invalid sign-in details.")
    # Lock and recheck the hash so recovery cannot race session creation.
    current = await session.get(Account, account.id, populate_existing=True, with_for_update=True)
    if current is None or current.password_hash != encoded:
        raise HTTPException(401, "Invalid sign-in details.")
    await issue_session(session, request, response, current.id)
    return {"email": email}


def _verify(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, session: Session):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await session.execute(delete(BrowserSession).where(BrowserSession.digest == digest(token)))
        await session.commit()
    response.delete_cookie(SESSION_COOKIE, path="/api", secure=hosted(), httponly=True, samesite="strict")


@router.post("/recover")
async def recover(data: Recovery, request: Request, session: Session):
    email = email_address(data.email)
    password = password_value(data.password, new=True)
    await limit_attempts(session, request, "recover", email)
    code = data.recovery_code.get_secret_value()
    replacement = secrets.token_urlsafe(32)
    account = await session.scalar(
        update(Account).where(Account.email == email, Account.recovery_hash == digest(code))
        .values(password_hash=await run_in_threadpool(hasher.hash, password), recovery_hash=digest(replacement))
        .returning(Account.id)
    )
    if not account:
        raise HTTPException(401, "Invalid recovery details.")
    await session.execute(delete(BrowserSession).where(BrowserSession.account_id == account))
    await session.execute(update(WorkspaceKey).where(WorkspaceKey.creator_id == account).values(revoked=True))
    await session.commit()
    return {"recovery_code": replacement}


@router.get("/me")
async def me(session: Session, account: User):
    user = await session.get(Account, account)
    return {"email": user.email}


@router.get("/workspaces")
async def list_workspaces(session: Session, account: User):
    rows = await session.execute(
        select(Workspace, Membership.role, Organization.name)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .join(Organization, Workspace.organization_id == Organization.id)
        .where(Membership.account_id == account).order_by(Organization.name, Workspace.name)
    )
    return [{"id": ws.id, "name": ws.name, "policy": ws.policy, "role": role,
             "organization_id": ws.organization_id, "organization": org} for ws, role, org in rows]


@router.post("/workspaces", status_code=201)
async def create_workspace(data: NewWorkspace, session: Session, account: User):
    if data.organization_id:
        org = await session.get(Organization, data.organization_id)
        if not org or org.owner_id != account:
            raise HTTPException(403, "Organization access denied.")
    else:
        org = Organization(id=str(uuid4()), owner_id=account, name=data.organization_name or data.name)
        session.add(org)
        await session.flush()
    ws = Workspace(id=str(uuid4()), organization_id=org.id, name=data.name, policy="customer_support")
    session.add(ws)
    await session.flush()
    session.add(Membership(workspace_id=ws.id, account_id=account, role="owner"))
    await session.commit()
    return {"id": ws.id}


@router.get("/workspaces/{tenant}/settings")
async def settings(tenant: str, session: Session, account: User):
    await membership(session, account, tenant)
    ws = await session.get(Workspace, tenant)
    policies = load_all_policies()
    return {"policy": ws.policy, "policies": [{"id": k, "name": p.display_name} for k, p in policies.items()],
            "provider": "Google Gemini", "credential_configured": bool(ws.provider_secret),
            "shared_inference": shared_inference_allowed(tenant) and bool(os.getenv("GEMINI_API_KEY"))}


@router.put("/workspaces/{tenant}/policy")
async def change_policy(tenant: str, data: PolicyAssignment, session: Session, account: User):
    await membership(session, account, tenant, MANAGERS, lock=True)
    if data.policy not in load_all_policies():
        raise HTTPException(400, "Unknown governance policy.")
    ws = await session.get(Workspace, tenant)
    ws.policy = data.policy
    await session.commit()
    return {"policy": ws.policy}


@router.put("/workspaces/{tenant}/provider")
async def change_provider(tenant: str, data: ProviderSettings, session: Session, account: User):
    await membership(session, account, tenant, MANAGERS, lock=True)
    key = data.api_key.get_secret_value().strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", key):
        raise HTTPException(400, "Enter a Gemini API key.")
    ws = await session.get(Workspace, tenant)
    ws.provider_secret = encrypt_provider_key(tenant, key)
    await session.commit()
    return {"credential_configured": True}


@router.delete("/workspaces/{tenant}/provider", status_code=204)
async def remove_provider(tenant: str, session: Session, account: User):
    await membership(session, account, tenant, MANAGERS, lock=True)
    ws = await session.get(Workspace, tenant)
    ws.provider_secret = None
    await session.commit()


@router.get("/workspaces/{tenant}/members")
async def list_members(tenant: str, session: Session, account: User):
    await membership(session, account, tenant, MANAGERS)
    rows = await session.execute(select(Membership, Account.email)
                                 .join(Account, Account.id == Membership.account_id)
                                 .where(Membership.workspace_id == tenant).order_by(Account.email))
    return [{"id": row.account_id, "email": email, "role": row.role} for row, email in rows]


def can_manage(actor, current, desired):
    if current == "owner" or (actor == "admin" and "admin" in {current, desired}):
        raise HTTPException(403, "Only owners may manage administrators.")


@router.post("/workspaces/{tenant}/invitations", status_code=201)
async def invite(tenant: str, data: InviteRole, session: Session, account: User):
    actor = await membership(session, account, tenant, MANAGERS, lock=True)
    can_manage(actor.role, None, data.role)
    token = secrets.token_urlsafe(32)
    session.add(Invitation(digest=digest(token), workspace_id=tenant, issuer_id=account,
                           role=data.role, expires_at=int(time.time()) + INVITATION_AGE))
    await session.commit()
    return {"invitation_code": token}


@router.post("/invitations/redeem")
async def redeem(data: Redeem, session: Session, account: User):
    token = digest(data.code.get_secret_value())
    invite = await session.scalar(delete(Invitation).where(
        Invitation.digest == token, Invitation.expires_at > int(time.time())
    ).returning(Invitation))
    if not invite:
        raise HTTPException(404, "Invitation unavailable.")
    issuer = await membership(session, invite.issuer_id, invite.workspace_id, MANAGERS, lock=True)
    can_manage(issuer.role, None, invite.role)
    if await session.get(Membership, (invite.workspace_id, account)):
        raise HTTPException(409, "Already a member of this workspace.")
    session.add(Membership(workspace_id=invite.workspace_id, account_id=account, role=invite.role))
    try:
        await session.commit()
    except IntegrityError:
        raise HTTPException(409, "Already a member of this workspace.") from None
    return {"id": invite.workspace_id}


@router.put("/workspaces/{tenant}/members/{member_id}")
@router.delete("/workspaces/{tenant}/members/{member_id}")
async def change_member(tenant: str, member_id: str, request: Request,
                        session: Session, account: User, data: InviteRole | None = None):
    actor = await membership(session, account, tenant, MANAGERS, lock=True)
    target = await membership(session, member_id, tenant, lock=True)
    desired = data.role if data and request.method == "PUT" else None
    if request.method == "PUT" and not desired:
        raise HTTPException(400, "Select a role.")
    can_manage(actor.role, target.role, desired)
    if desired in BUILDERS:
        target.role = desired
    else:
        await session.execute(update(WorkspaceKey).where(
            WorkspaceKey.workspace_id == tenant, WorkspaceKey.creator_id == member_id
        ).values(revoked=True))
        if desired:
            target.role = desired
        else:
            await session.delete(target)
    await session.commit()
    return {"role": desired}


def new_key(tenant, creator, name, scope):
    secret = KEY_PREFIX + secrets.token_urlsafe(32)
    return WorkspaceKey(id=str(uuid4()), workspace_id=tenant, creator_id=creator,
                        name=name, digest=digest(secret), scope=scope), secret


@router.get("/workspaces/{tenant}/keys")
async def list_keys(tenant: str, session: Session, account: User):
    actor = await membership(session, account, tenant, BUILDERS)
    query = select(WorkspaceKey).where(WorkspaceKey.workspace_id == tenant)
    if actor.role == "developer":
        query = query.where(WorkspaceKey.creator_id == account)
    rows = await session.scalars(query.order_by(WorkspaceKey.name))
    return [{"id": k.id, "name": k.name, "scope": k.scope, "revoked": k.revoked} for k in rows]


@router.post("/workspaces/{tenant}/keys", status_code=201)
async def create_key(tenant: str, data: NewKey, session: Session, account: User):
    await membership(session, account, tenant, BUILDERS, lock=True)
    record, token = new_key(tenant, account, data.name, data.scope)
    session.add(record)
    await session.commit()
    return {"id": record.id, "key": token}


@router.post("/workspaces/{tenant}/keys/{key_id}/{action}")
async def manage_key(tenant: str, key_id: str, action: Literal["revoke", "rotate"],
                     session: Session, account: User):
    actor = await membership(session, account, tenant, BUILDERS, lock=True)
    query = update(WorkspaceKey).where(WorkspaceKey.id == key_id, WorkspaceKey.workspace_id == tenant,
                                      WorkspaceKey.revoked.is_(False))
    if actor.role == "developer":
        query = query.where(WorkspaceKey.creator_id == account)
    existing = await session.scalar(query.values(revoked=True).returning(WorkspaceKey))
    if not existing:
        raise HTTPException(404, "Active key unavailable.")
    result = {"revoked": True}
    if action == "rotate":
        replacement, secret = new_key(tenant, account, existing.name, existing.scope)
        session.add(replacement)
        result.update(id=replacement.id, key=secret)
    await session.commit()
    return result
