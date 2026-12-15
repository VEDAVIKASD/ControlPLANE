-- Isolated synthetic customer web database only, after migration 004.
BEGIN;
GRANT USAGE ON SCHEMA public TO cp_lifecycle_web;
GRANT SELECT,INSERT,UPDATE,DELETE ON platform_activations,platform_accounts,
 platform_organizations,platform_workspaces,platform_login_buckets,platform_memberships,
 platform_keys,platform_sessions,platform_invitations TO cp_lifecycle_web;
GRANT SELECT,INSERT ON audit_events,workspace_governance TO cp_lifecycle_web;
GRANT USAGE ON SEQUENCE audit_events_id_seq TO cp_lifecycle_web;
COMMIT;
