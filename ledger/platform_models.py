"""Developer-platform records. Workspace IDs are the ledger tenant IDs."""
from sqlalchemy import JSON, BigInteger, CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ledger.models import Base


class Account(Base):
    __tablename__ = "platform_accounts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    lifecycle: Mapped[str] = mapped_column(String(16), server_default="active")
    revision: Mapped[int] = mapped_column(server_default="1")
    password_hash: Mapped[str] = mapped_column(Text)
    recovery_hash: Mapped[str] = mapped_column(String(64), unique=True)


class BrowserSession(Base):
    __tablename__ = "platform_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"), index=True)
    expires_at: Mapped[int]


class Organization(Base):
    __tablename__ = "platform_organizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"))
    name: Mapped[str] = mapped_column(String(100))


class Workspace(Base):
    __tablename__ = "platform_workspaces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("platform_organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    policy: Mapped[str] = mapped_column(String(64))
    provider_secret: Mapped[str | None] = mapped_column(Text)


class Membership(Base):
    __tablename__ = "platform_memberships"
    __table_args__ = (CheckConstraint("role IN ('owner','admin','developer','viewer')"),)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("platform_workspaces.id"), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(12))


class Invitation(Base):
    __tablename__ = "platform_invitations"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("platform_workspaces.id"))
    issuer_id: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"))
    role: Mapped[str] = mapped_column(String(12))
    expires_at: Mapped[int]


class WorkspaceKey(Base):
    __tablename__ = "platform_keys"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("platform_workspaces.id"), index=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"))
    name: Mapped[str] = mapped_column(String(100))
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    scope: Mapped[str] = mapped_column(String(20))
    revoked: Mapped[bool] = mapped_column(default=False)


class LoginBucket(Base):
    __tablename__ = "platform_login_buckets"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    window: Mapped[int]
    attempts: Mapped[int]


class Activation(Base):
    __tablename__ = "platform_activations"
    account_id: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("platform_workspaces.id"), unique=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[int]


class GovernanceRevision(Base):
    """Immutable snapshots. The composite key also arbitrates concurrent first writes."""
    __tablename__ = "workspace_governance"
    workspace_id: Mapped[str] = mapped_column(ForeignKey("platform_workspaces.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"))
    approved_at: Mapped[int] = mapped_column(BigInteger)
    settings: Mapped[dict] = mapped_column(JSON)


class LifecycleEvent(Base):
    """Append-only customer command receipts. Never store activation material."""
    __tablename__ = "platform_lifecycle_events"
    operation: Mapped[str] = mapped_column(String(36), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    ticket_fingerprint: Mapped[str | None] = mapped_column(String(64), unique=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("platform_accounts.id"))
    actor: Mapped[str] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(24))
    reference: Mapped[str] = mapped_column(String(24))
    recorded: Mapped[int] = mapped_column(BigInteger)
    revision: Mapped[int]
    workspace_id: Mapped[str] = mapped_column(ForeignKey("platform_workspaces.id"))


class ServiceNonce(Base):
    __tablename__ = "platform_lifecycle_nonces"
    nonce: Mapped[str] = mapped_column(String(36), primary_key=True)
    expires: Mapped[int] = mapped_column(BigInteger)
