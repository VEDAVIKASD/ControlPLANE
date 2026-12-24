-- Only in the dedicated synthetic database after 004. No role or database creation.
BEGIN;
GRANT USAGE ON SCHEMA public TO cp_lifecycle_preview;
GRANT SELECT(id,email,revision,lifecycle), INSERT, UPDATE(revision,lifecycle,password_hash,recovery_hash) ON platform_accounts TO cp_lifecycle_preview;
GRANT SELECT,INSERT ON platform_organizations,platform_lifecycle_events TO cp_lifecycle_preview;
GRANT SELECT(id,name,organization_id),INSERT(id,name,organization_id,policy) ON platform_workspaces TO cp_lifecycle_preview;
GRANT SELECT(account_id,workspace_id),INSERT,DELETE ON platform_memberships TO cp_lifecycle_preview;
GRANT SELECT,INSERT,DELETE ON platform_lifecycle_nonces TO cp_lifecycle_preview;
GRANT SELECT,INSERT,UPDATE(digest,expires_at),DELETE ON platform_activations TO cp_lifecycle_preview;
GRANT SELECT(account_id),DELETE ON platform_sessions TO cp_lifecycle_preview;
GRANT SELECT(issuer_id,workspace_id),DELETE ON platform_invitations TO cp_lifecycle_preview;
GRANT SELECT(creator_id,workspace_id),UPDATE(revoked) ON platform_keys TO cp_lifecycle_preview;
GRANT SELECT(id,hash),INSERT ON audit_events TO cp_lifecycle_preview;
GRANT USAGE ON SEQUENCE audit_events_id_seq TO cp_lifecycle_preview;
GRANT SELECT ON cp_failures,cp_workspace_status,cp_request_metrics,cp_ledger_health,cp_integrity_checks TO cp_lifecycle_preview;
COMMIT;
