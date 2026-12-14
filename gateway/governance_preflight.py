"""Private, read-only startup assertions for the governance activation Preview."""

import base64
import hashlib
import os

from sqlalchemy import text

from ledger.receipt import verification_key

BRANCH = "feature/governance-activation"
DATABASE = "controlplane_governance_activation"
ROLE = "cp_governance_preview"
HOST = "ep-dry-meadow-aqe53e4h.c-8.us-east-1.aws.neon.tech"
SIGNING_SHA256 = "7e0b5e178807633b50a2e7cf56cd11d16bf642aba959123189f2f40dc84f6e8a"

# Validate the installed migration, not just a table with the expected name.
MIGRATION = text("""
    SELECT (
        SELECT array_agg(attname || ':' || format_type(atttypid, atttypmod) ORDER BY attnum)
        FROM pg_attribute
        WHERE attrelid = to_regclass('public.workspace_governance')
          AND attnum > 0 AND NOT attisdropped AND attnotnull
    ) = ARRAY['workspace_id:character varying(36)', 'revision:integer',
              'actor:character varying(36)', 'approved_at:bigint', 'settings:json']
    AND (
        SELECT array_agg(pg_get_constraintdef(oid))
        FROM pg_constraint
        WHERE conrelid = to_regclass('public.workspace_governance') AND convalidated
    ) @> ARRAY['PRIMARY KEY (workspace_id, revision)', 'CHECK ((revision > 0))',
               'FOREIGN KEY (workspace_id) REFERENCES platform_workspaces(id)',
               'FOREIGN KEY (actor) REFERENCES platform_accounts(id)']
""")

# Supplement the shared audit and role checks. Reject inherited or assumable roles.
RESTRICTIONS = text("""
    SELECT session_user = current_user
       AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname <> current_user
                       AND (pg_has_role(oid, 'MEMBER') OR pg_has_role(oid, 'SET')
                            OR pg_has_role(oid, 'USAGE')))
       AND NOT EXISTS (SELECT FROM pg_namespace WHERE has_schema_privilege(oid, 'CREATE'))
       AND NOT has_sequence_privilege('public.audit_events_id_seq', 'UPDATE')
       AND (
           SELECT count(*) = 2 AND bool_and(
               relowner <> current_user::regrole AND NOT relrowsecurity
               AND has_table_privilege(oid, 'SELECT') AND has_table_privilege(oid, 'INSERT')
               AND NOT has_any_column_privilege(oid, 'UPDATE,REFERENCES')
               AND NOT has_table_privilege(oid, 'DELETE,TRUNCATE,TRIGGER,MAINTAIN')
               AND NOT has_any_column_privilege(oid, 'SELECT WITH GRANT OPTION,INSERT WITH GRANT OPTION')
           )
           FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
             AND relname IN ('audit_events', 'workspace_governance')
       )
""")


def applies(url):
    return os.getenv("VERCEL_ENV") == "preview" and (
        os.getenv("VERCEL_GIT_COMMIT_REF") == BRANCH or url.database == DATABASE
    )


def validate(url):
    if (
        os.getenv("VERCEL_GIT_COMMIT_REF", BRANCH) != BRANCH
        or url.drivername != "postgresql+asyncpg"
        or url.host != HOST
        or url.port not in (None, 5432)
        or dict(url.query) != {"ssl": "verify-full"}
    ):
        raise ValueError
    public = verification_key()
    if not public or hashlib.sha256(base64.b64decode(public)).hexdigest() != SIGNING_SHA256:
        raise ValueError
