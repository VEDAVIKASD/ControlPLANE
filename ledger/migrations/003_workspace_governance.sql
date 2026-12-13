-- Review and apply only after approval. A missing row means Standard, revision zero.
CREATE TABLE workspace_governance (
    workspace_id VARCHAR(36) NOT NULL REFERENCES platform_workspaces(id),
    revision INTEGER NOT NULL CHECK (revision > 0),
    actor VARCHAR(36) NOT NULL REFERENCES platform_accounts(id),
    approved_at BIGINT NOT NULL,
    settings JSON NOT NULL,
    PRIMARY KEY (workspace_id, revision)
);
-- The application role needs SELECT and INSERT only. No grants to PUBLIC.
