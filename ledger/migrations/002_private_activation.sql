CREATE TABLE IF NOT EXISTS platform_activations (
    account_id VARCHAR(36) PRIMARY KEY REFERENCES platform_accounts(id),
    workspace_id VARCHAR(36) NOT NULL UNIQUE REFERENCES platform_workspaces(id),
    digest VARCHAR(64) NOT NULL UNIQUE,
    expires_at INTEGER NOT NULL
);
