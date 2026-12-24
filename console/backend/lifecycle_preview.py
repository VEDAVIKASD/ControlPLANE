"""Standalone Preview factory. No dotenv, application defaults, or migration hooks."""

import os
import ssl

import certifi
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from console.backend.lifecycle import private_app
from console.lifecycle_contract import SERVICE, preview

HOST = "ep-dry-meadow-aqe53e4h.c-8.us-east-1.aws.neon.tech"
DATABASE = "controlplane_lifecycle_qa"
ROLE = "cp_lifecycle_preview"

# Table privileges and column exceptions are checked against effective rights.
TABLES = {
    "cp_failures": "SELECT",
    "cp_workspace_status": "SELECT",
    "cp_request_metrics": "SELECT",
    "cp_ledger_health": "SELECT",
    "cp_integrity_checks": "SELECT",

    "platform_accounts": "INSERT",
    "platform_organizations": "SELECT INSERT",
    "platform_lifecycle_events": "SELECT INSERT",
    "platform_lifecycle_nonces": "SELECT INSERT DELETE",
    "platform_memberships": "INSERT DELETE",
    "platform_activations": "SELECT INSERT DELETE",
    "platform_sessions": "DELETE",
    "platform_invitations": "DELETE",
    "platform_workspaces": "",
    "platform_keys": "",
    "audit_events": "INSERT",
}
COLUMNS = {
    "platform_accounts": {
        "SELECT": "id email revision lifecycle",
        "UPDATE": "revision lifecycle password_hash recovery_hash",
    },
    "platform_workspaces": {
        "SELECT": "id name organization_id",
        "INSERT": "id name organization_id policy",
    },
    "platform_memberships": {"SELECT": "account_id workspace_id"},
    "platform_activations": {"UPDATE": "digest expires_at"},
    "platform_sessions": {"SELECT": "account_id"},
    "platform_invitations": {"SELECT": "issuer_id workspace_id"},
    "platform_keys": {"SELECT": "creator_id workspace_id", "UPDATE": "revoked"},
    "audit_events": {"SELECT": "id hash"},
}


async def verify(db, database=DATABASE, role=ROLE, host=HOST):
    raw = await (await db.connection()).get_raw_connection()
    tls = raw.driver_connection._transport.get_extra_info("ssl_object")
    if not (
        tls
        and tls.getpeercert()
        and tls.context.check_hostname
        and tls.context.verify_mode == ssl.CERT_REQUIRED
        and tls.server_hostname == host
    ):
        raise RuntimeError("Unverified TLS")
    ok = await db.scalar(
        text("""
        SELECT current_database()=:database AND session_user=current_user AND current_user=:role
        AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
        AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
        AND NOT has_database_privilege(current_database(),'CREATE,TEMP')
        AND NOT has_schema_privilege('public','CREATE')
        AND NOT EXISTS (SELECT FROM pg_database WHERE datname IN
            ('controlplane_internal_operations','controlplane_ops_qa','controlplane_governance_activation')
            AND has_database_privilege(oid,'CONNECT'))
        AND NOT EXISTS (SELECT FROM pg_namespace WHERE has_schema_privilege(oid,'CREATE'))
        AND NOT EXISTS (SELECT FROM pg_class WHERE relowner=r.oid)
        AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace
             AND relkind='r' AND has_table_privilege(oid,'MAINTAIN'))
        AND has_sequence_privilege('public.audit_events_id_seq','USAGE')
        AND NOT has_sequence_privilege('public.audit_events_id_seq','SELECT,UPDATE')
        FROM pg_roles r WHERE rolname=current_user
    """),
        {"database": database, "role": role},
    )
    if not ok:
        raise RuntimeError("Database identity rejected")
    # Bind the trigger to the isolated database owner, exact function body and runtime.
    guard = await db.scalar(
        text("""
        SELECT count(*)=1 FROM pg_trigger t
        JOIN pg_proc p ON p.oid=t.tgfoid
        JOIN pg_roles r ON r.oid=p.proowner
        JOIN pg_database d ON d.datdba=r.oid AND d.datname=current_database()
        WHERE t.tgrelid='public.platform_accounts'::regclass
          AND t.tgname='lifecycle_clear_owned_bindings' AND t.tgenabled IN ('O','A')
          AND t.tgtype=17 AND t.tgdeferrable AND t.tginitdeferred
          AND t.tgnargs=1 AND t.tgargs=convert_to(current_user::text,'UTF8') || decode('00','hex')
          AND t.tgqual IS NULL AND t.tgattr=''::int2vector
          AND p.oid='public.lifecycle_clear_owned_bindings()'::regprocedure
          AND p.prolang=(SELECT oid FROM pg_language WHERE lanname='plpgsql')
          AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace
              AND relkind IN ('r','p') AND relowner<>r.oid)
          AND p.prosecdef AND p.proconfig=ARRAY['search_path=pg_catalog, pg_temp']
          AND NOT has_function_privilege(p.oid,'EXECUTE')
          AND NOT (r.rolcanlogin OR r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
          AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
          AND encode(sha256(convert_to(p.prosrc,'UTF8')),'hex')='9604e9b55641051f62d762c7337b979c46200e2a48ff7e511c734ff9cfc8507f'
    """)
    )
    if not guard:
        raise RuntimeError("Terminal guard rejected")
    rows = await db.execute(
        text("""
        SELECT c.relname, a.attname, p,
            CASE WHEN p IN ('SELECT','INSERT','UPDATE','REFERENCES')
                THEN has_column_privilege(c.oid,a.attnum,p)
                ELSE has_table_privilege(c.oid,p) END,
            CASE WHEN p IN ('SELECT','INSERT','UPDATE','REFERENCES')
                THEN has_column_privilege(c.oid,a.attnum,p || ' WITH GRANT OPTION')
                ELSE has_table_privilege(c.oid,p || ' WITH GRANT OPTION') END
        FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','REFERENCES','DELETE','TRUNCATE','TRIGGER']) AS p
        WHERE c.relnamespace='public'::regnamespace AND c.relkind IN ('r','p','v','m','f')
        AND a.attnum>0 AND NOT a.attisdropped
    """)
    )
    seen = set()
    for table, col, privilege, actual, grantable in rows:
        seen.add(table)
        allowed = (
            privilege in TABLES.get(table, "").split()
            or col in COLUMNS.get(table, {}).get(privilege, "").split()
        )
        if grantable or actual != allowed:
            raise RuntimeError("Database grants rejected")
    if not TABLES.keys() <= seen:
        raise RuntimeError("Schema unavailable")


def build():
    preview(SERVICE)
    if any(
        k.startswith(
            (
                "OPS_",
                "PG",
                "LIFECYCLE_LOCAL",
                "GEMINI_",
                "OPENAI_",
                "ANTHROPIC_",
                "AI_GATEWAY_",
                "UPSTREAM_",
                "CONTROLPLANE_",
                "POSTGRES_",
            )
        )
        or k in {"DATABASE_URL", "LIFECYCLE_DATABASE_CA"}
        for k in os.environ
    ):
        raise ValueError("Unexpected configuration")
    url = make_url(os.environ["LIFECYCLE_DATABASE_URL"])
    if (
        (url.drivername, url.host, url.port, url.database, url.username)
        != ("postgresql+asyncpg", HOST, 5432, DATABASE, ROLE)
        or url.query
        or not url.password
    ):
        raise ValueError("Wrong target")
    key = bytes.fromhex(os.environ["LIFECYCLE_PUBLIC_KEY"])
    if len(set(key)) < 16:
        raise ValueError("Invalid public key")
    public = Ed25519PublicKey.from_public_bytes(key)
    tls = ssl.create_default_context(cafile=certifi.where())
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    engine = create_async_engine(
        url,
        hide_parameters=True,
        poolclass=NullPool,
        connect_args={
            "ssl": tls,
            "timeout": 3,
            "command_timeout": 3,
            "server_settings": {"search_path": "pg_catalog,public", "statement_timeout": "3000"},
        },
    )
    return private_app(async_sessionmaker(engine, expire_on_commit=False), public, SERVICE, verify)


def application():
    try:
        return build()
    except Exception:  # noqa: BLE001 - never render driver or secret parsing errors
        app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

        @app.middleware("http")
        async def unavailable(request, call_next):
            return JSONResponse(
                {"detail": "Command unavailable."}, 503, headers={"Cache-Control": "no-store"}
            )

        return app
