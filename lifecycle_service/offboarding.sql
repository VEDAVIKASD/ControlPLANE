-- Phase 5B synthetic database only. Install as the NOLOGIN schema owner after 004.
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
DO $check$
BEGIN
    IF current_database() <> 'controlplane_lifecycle_qa' OR current_user <> 'cp_lifecycle_owner'
       OR NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname=current_user
          AND NOT (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls OR rolreplication))
       OR EXISTS (SELECT FROM pg_catalog.pg_auth_members WHERE member=current_user::regrole)
       OR EXISTS (SELECT FROM public.platform_accounts)
    THEN RAISE EXCEPTION 'Require empty isolated owner-controlled database'; END IF;
END
$check$;

CREATE FUNCTION public.lifecycle_clear_owned_bindings() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $body$
BEGIN
    IF OLD.lifecycle <> 'offboarded' AND NEW.lifecycle <> 'offboarded' THEN RETURN NULL; END IF;
    IF TG_RELID <> 'public.platform_accounts'::regclass OR TG_OP <> 'UPDATE'
       OR TG_NARGS <> 1 OR OLD.lifecycle = 'offboarded'
       OR NEW.lifecycle <> 'offboarded' OR NEW.id <> OLD.id
       OR NEW.revision <> OLD.revision + 1 OR session_user <> TG_ARGV[0]
       OR NOT EXISTS (SELECT FROM pg_roles r WHERE r.rolname=session_user AND r.rolcanlogin
          AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
          AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid))
       OR NOT EXISTS (
           SELECT FROM public.platform_lifecycle_events e
           JOIN public.audit_events a ON a.request_id=e.operation AND a.tenant_id=e.workspace_id
           JOIN public.platform_workspaces w ON w.id=e.workspace_id
           JOIN public.platform_organizations o ON o.id=w.organization_id
           WHERE o.owner_id=OLD.id AND e.account_id=OLD.id AND e.action='offboard'
             AND e.revision=NEW.revision AND a.kind='lifecycle' AND a.decision='ALLOW'
             AND a.policy_name='customer_lifecycle'
             AND a.action->>'operation'='offboard' AND a.action->>'actor'=e.actor
             AND a.action->>'reason'='offboarding'
             AND a.action->>'account_id'=OLD.id AND a.action->>'reference'=e.reference
             AND a.action->>'revision'=NEW.revision::text
             AND e.xmin=pg_current_xact_id()::xid AND a.xmin=pg_current_xact_id()::xid
       )
    THEN RAISE EXCEPTION 'Invalid terminal transition' USING ERRCODE='42501'; END IF;

    UPDATE public.platform_workspaces AS w SET provider_secret=NULL
      FROM public.platform_organizations AS o
      WHERE w.organization_id=o.id AND o.owner_id=OLD.id AND w.provider_secret IS NOT NULL;
    RETURN NULL;
END
$body$;

REVOKE ALL ON FUNCTION public.lifecycle_clear_owned_bindings() FROM PUBLIC, cp_lifecycle_preview, cp_lifecycle_web;

-- Receipts and the ledger row must exist before the transaction can commit.
CREATE CONSTRAINT TRIGGER lifecycle_clear_owned_bindings
AFTER UPDATE ON public.platform_accounts
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
EXECUTE FUNCTION public.lifecycle_clear_owned_bindings('cp_lifecycle_preview');
COMMIT;
