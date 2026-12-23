-- Isolated synthetic customer web database only, after migrations 001–006.
BEGIN;
GRANT USAGE ON SCHEMA public TO cp_lifecycle_web;
GRANT SELECT,INSERT,UPDATE,DELETE ON platform_activations,platform_accounts,
 platform_organizations,platform_workspaces,platform_login_buckets,platform_memberships,
 platform_keys,platform_sessions,platform_invitations TO cp_lifecycle_web;
GRANT SELECT,INSERT ON audit_events,workspace_governance TO cp_lifecycle_web;
GRANT USAGE ON SEQUENCE audit_events_id_seq TO cp_lifecycle_web;
GRANT SELECT ON cp_receipt_cutover,tenant_settings TO cp_lifecycle_web;
GRANT SELECT,INSERT ON request_reservations,cp_signed_receipts TO cp_lifecycle_web;
GRANT SELECT,INSERT,UPDATE(outcome,finished) ON cp_admissions TO cp_lifecycle_web;
GRANT SELECT,INSERT,UPDATE(total) ON cp_failures TO cp_lifecycle_web;
COMMIT;
