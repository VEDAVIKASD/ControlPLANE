"""Private startup check for isolated customer Previews."""

import asyncio
import logging
import os
import socket
import ssl

from sqlalchemy import text

from gateway import governance_preflight as activation
from gateway import lifecycle_preflight as lifecycle
from gateway.platform_access import enabled, provider_fernet

DATABASE = "controlplane_customer_console_ux"
ROLE = "cp_console_ux_preview"
BRANCH = "feature/customer-console-ux"

# Resolve privileges on the same connection that the application actually uses.
CHECK = text("""
    SELECT current_database() = :db AND current_user = :role
        AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
        AND NOT has_database_privilege(current_database(), 'CREATE,TEMP')
        AND NOT has_schema_privilege('public', 'CREATE')
        AND has_table_privilege('public.audit_events', 'SELECT')
        AND has_table_privilege('public.audit_events', 'INSERT')
        AND has_sequence_privilege('public.audit_events_id_seq', 'USAGE')
        AND NOT has_any_column_privilege('public.audit_events', 'UPDATE')
        AND NOT has_table_privilege('public.audit_events', 'DELETE,TRUNCATE,TRIGGER,REFERENCES')
    FROM pg_roles WHERE rolname = current_user
""")


def applies(url):
    return lifecycle.applies(url) or activation.applies(url) or os.getenv("VERCEL_ENV") == "preview" and (
        os.getenv("VERCEL_GIT_COMMIT_REF") == BRANCH or url.database == DATABASE
    )


def verified_tls(driver, host):
    # asyncpg's transport exposes client-side TLS even if a proxy terminates it.
    tls = driver._transport.get_extra_info("ssl_object")
    return bool(
        tls
        and tls.version()
        and tls.getpeercert()
        and tls.context.verify_mode == ssl.CERT_REQUIRED
        and tls.context.check_hostname
        and tls.server_hostname == host
    )


async def check_preview(engine):
    url = engine.url
    if not applies(url):
        return
    governance = activation.applies(url)
    target = (activation.DATABASE, activation.ROLE) if governance else (DATABASE, ROLE)
    label = "Governance" if governance else "UX"
    customer = lifecycle.applies(url)
    if customer:
        label = "Lifecycle"
        target = (lifecycle.DATABASE, lifecycle.ROLE)
    stage = "configuration"
    try:
        if not (
            enabled()
            and os.getenv("CONTROLPLANE_PLATFORM_SHARED_INFERENCE") == "0"
            and (url.database, url.username) == target
            and url.query.get("ssl") == "verify-full"
        ):
            raise ValueError
        if governance:
            activation.validate(url)
        if customer:
            lifecycle.validate(url)
        provider_fernet()
        stage = "connection"
        async with asyncio.timeout(15), engine.connect() as conn:
            stage = "tls"
            raw = await conn.get_raw_connection()
            if not verified_tls(raw.driver_connection, url.host):
                raise ValueError
            stage = "identity_and_grants"
            if await conn.scalar(CHECK, {"db": target[0], "role": target[1]}) is not True:
                raise ValueError
            if governance or customer:
                stage = "migration_003"
                if await conn.scalar(activation.MIGRATION) is not True:
                    raise ValueError
                stage = "restricted_grants"
                if await conn.scalar(activation.RESTRICTIONS) is not True:
                    raise ValueError
                if customer:
                    stage = "migration_004"
                    if await conn.scalar(lifecycle.CHECK) is not True:
                        raise ValueError
    except Exception as exc:  # noqa: BLE001 - never log raw driver messages
        if governance and stage == "connection":
            error = getattr(exc, "orig", exc)
            if isinstance(error, ssl.SSLCertVerificationError):
                stage = "tls_certificate_or_hostname"
            elif isinstance(error, ssl.SSLError):
                stage = "tls_handshake"
            elif isinstance(error, socket.gaierror):
                stage = "dns"
            elif isinstance(error, TimeoutError):
                stage = "connection_timeout"
            elif getattr(error, "sqlstate", None) in {"28000", "28P01"}:
                stage = "database_authentication"
        raise RuntimeError(f"{label} Preview preflight failed at {stage}") from None
    logging.getLogger(__name__).info("%s Preview database, TLS and audit grants verified", label)
