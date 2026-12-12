-- Developer Alpha. Apply on the isolated preview database after ledger/schema.sql.

BEGIN;

CREATE TABLE IF NOT EXISTS platform_accounts (
	id VARCHAR(36) NOT NULL,
	email VARCHAR(254) NOT NULL,
	password_hash TEXT NOT NULL,
	recovery_hash VARCHAR(64) NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (email),
	UNIQUE (recovery_hash)
);

CREATE TABLE IF NOT EXISTS platform_login_buckets (
	digest VARCHAR(64) NOT NULL,
	"window" INTEGER NOT NULL,
	attempts INTEGER NOT NULL,
	PRIMARY KEY (digest)
);

CREATE TABLE IF NOT EXISTS platform_organizations (
	id VARCHAR(36) NOT NULL,
	owner_id VARCHAR(36) NOT NULL,
	name VARCHAR(100) NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(owner_id) REFERENCES platform_accounts (id)
);

CREATE TABLE IF NOT EXISTS platform_sessions (
	digest VARCHAR(64) NOT NULL,
	account_id VARCHAR(36) NOT NULL,
	expires_at INTEGER NOT NULL,
	PRIMARY KEY (digest),
	FOREIGN KEY(account_id) REFERENCES platform_accounts (id)
);

CREATE INDEX IF NOT EXISTS ix_platform_sessions_account_id ON platform_sessions (account_id);

CREATE TABLE IF NOT EXISTS platform_workspaces (
	id VARCHAR(36) NOT NULL,
	organization_id VARCHAR(36) NOT NULL,
	name VARCHAR(100) NOT NULL,
	policy VARCHAR(64) NOT NULL,
	provider_secret TEXT,
	PRIMARY KEY (id),
	FOREIGN KEY(organization_id) REFERENCES platform_organizations (id)
);

CREATE INDEX IF NOT EXISTS ix_platform_workspaces_organization_id ON platform_workspaces (organization_id);

CREATE TABLE IF NOT EXISTS platform_invitations (
	digest VARCHAR(64) NOT NULL,
	workspace_id VARCHAR(36) NOT NULL,
	issuer_id VARCHAR(36) NOT NULL,
	role VARCHAR(12) NOT NULL,
	expires_at INTEGER NOT NULL,
	PRIMARY KEY (digest),
	FOREIGN KEY(workspace_id) REFERENCES platform_workspaces (id),
	FOREIGN KEY(issuer_id) REFERENCES platform_accounts (id)
);

CREATE TABLE IF NOT EXISTS platform_keys (
	id VARCHAR(36) NOT NULL,
	workspace_id VARCHAR(36) NOT NULL,
	creator_id VARCHAR(36) NOT NULL,
	name VARCHAR(100) NOT NULL,
	digest VARCHAR(64) NOT NULL,
	scope VARCHAR(20) NOT NULL,
	revoked BOOLEAN NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(workspace_id) REFERENCES platform_workspaces (id),
	FOREIGN KEY(creator_id) REFERENCES platform_accounts (id),
	UNIQUE (digest)
);

CREATE INDEX IF NOT EXISTS ix_platform_keys_workspace_id ON platform_keys (workspace_id);

CREATE TABLE IF NOT EXISTS platform_memberships (
	workspace_id VARCHAR(36) NOT NULL,
	account_id VARCHAR(36) NOT NULL,
	role VARCHAR(12) NOT NULL,
	PRIMARY KEY (workspace_id, account_id),
	CHECK (role IN ('owner','admin','developer','viewer')),
	FOREIGN KEY(workspace_id) REFERENCES platform_workspaces (id),
	FOREIGN KEY(account_id) REFERENCES platform_accounts (id)
);

CREATE INDEX IF NOT EXISTS ix_platform_memberships_account_id ON platform_memberships (account_id);

COMMIT;
