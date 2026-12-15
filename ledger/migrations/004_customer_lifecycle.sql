-- Local customer database only. Run as the schema owner before starting Phase 5B.
BEGIN;
ALTER TABLE platform_accounts
 ADD COLUMN lifecycle varchar(16) NOT NULL DEFAULT 'active'
 CHECK (lifecycle IN ('active','pending','recovering','suspended','offboarded')),
 ADD COLUMN revision integer NOT NULL DEFAULT 1 CHECK (revision > 0);
CREATE TABLE platform_lifecycle_events (
 operation varchar(36) PRIMARY KEY,
 fingerprint varchar(64) NOT NULL,
 ticket_fingerprint varchar(64) UNIQUE,
 account_id varchar(36) NOT NULL REFERENCES platform_accounts(id),
 actor varchar(36) NOT NULL,
 action varchar(24) NOT NULL,
 reference varchar(24) NOT NULL,
 recorded bigint NOT NULL,
 revision integer NOT NULL,
 workspace_id varchar(36) NOT NULL REFERENCES platform_workspaces(id)
);
CREATE INDEX lifecycle_account ON platform_lifecycle_events(account_id,revision);
REVOKE ALL ON platform_lifecycle_events FROM PUBLIC;
CREATE TABLE platform_lifecycle_nonces (
 nonce varchar(36) PRIMARY KEY,
 expires bigint NOT NULL
);
REVOKE ALL ON platform_lifecycle_nonces FROM PUBLIC;
COMMIT;
