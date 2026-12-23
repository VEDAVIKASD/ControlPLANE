"""Customer web Preview, distinct from the private command receiver."""

import os
import re

from sqlalchemy import text

from gateway.governance_preflight import HOST
from ledger.receipt import verification_key

BRANCH = "feature/customer-lifecycle"
DATABASE = "controlplane_lifecycle_qa"
ROLE = "cp_lifecycle_web"

CHECK = text("""
 SELECT NOT EXISTS (SELECT FROM pg_database WHERE datname IN
     ('controlplane_internal_operations','controlplane_ops_qa','controlplane_governance_activation')
     AND has_database_privilege(oid,'CONNECT'))
 AND (SELECT count(*)=2 FROM pg_attribute
     WHERE attrelid='public.platform_accounts'::regclass AND attnotnull
     AND NOT attisdropped AND attname IN ('revision','lifecycle'))
 AND (SELECT count(*)=2 FROM pg_class WHERE relnamespace='public'::regnamespace
     AND relkind='r' AND relname IN ('platform_lifecycle_nonces','platform_lifecycle_events')
     AND NOT has_any_column_privilege(oid,'SELECT,INSERT,UPDATE,REFERENCES')
     AND NOT has_table_privilege(oid,'DELETE,TRUNCATE,TRIGGER,MAINTAIN'))
""")


def applies(url):
    return os.getenv("VERCEL_GIT_COMMIT_REF") == BRANCH or url.database == DATABASE


def validate(url):
    if (
        os.getenv("VERCEL_ENV") != "preview"
        or os.getenv("VERCEL_GIT_COMMIT_REF") != BRANCH
        or not re.fullmatch("[0-9a-f]{40}", os.getenv("VERCEL_GIT_COMMIT_SHA", ""))
        or (url.drivername, url.host, url.port, url.database, url.username)
        != ("postgresql+asyncpg", HOST, 5432, DATABASE, ROLE)
        or dict(url.query) != {"ssl": "verify-full"}
        or any(k.startswith(("OPS_", "LIFECYCLE_", "GEMINI_", "UPSTREAM_")) for k in os.environ)
        or os.getenv("CONTROLPLANE_PROVISIONERS")
        or not verification_key()
    ):
        raise ValueError("Invalid customer Preview configuration")
