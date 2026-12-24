"""Isolated Phase 5B staff target. Any target change requires review and a new build."""

import base64
import hashlib
import os
import re
import ssl
from urllib.parse import urlsplit

import certifi
from cryptography.fernet import Fernet

from console.lifecycle_contract import STAFF_BRANCH as BRANCH
from console.lifecycle_contract import STAFF as ORIGIN

HOST = "ep-dry-meadow-aqe53e4h.c-8.us-east-1.aws.neon.tech"
PORT = 5432
DATABASE = "controlplane_ops_qa"
QA_ADMIN = "gate-a-admin-7f31@example.invalid"
QA_ONLY = True
QA_OID = 65542
ROLE = "cp_ops_qa_preview"
OWNER = "cp_ops_qa_owner"
OPERATOR = "cp_ops_qa_operator"


def require(ok):
    if not ok:
        raise RuntimeError("Staff preflight failed.")


def configuration():
    require(os.getenv("OPS_ORIGIN") == ORIGIN)
    if "VERCEL" in os.environ or "VERCEL_ENV" in os.environ:
        require(
            os.getenv("VERCEL_ENV") == "preview"
            and os.getenv("VERCEL_GIT_COMMIT_REF") == BRANCH
            and re.fullmatch("[a-f0-9]{40}", os.getenv("VERCEL_GIT_COMMIT_SHA", ""))
        )
    require(
        not any(
            k.startswith(
                (
                    "CONTROLPLANE_",
                    "GEMINI_",
                    "AI_GATEWAY_",
                    "OPENAI_",
                    "ANTHROPIC_",
                    "POSTGRES_",
                    "NEXT_PUBLIC_",
                    "VITE_",
                )
            )
            or k
            in {
                "DATABASE_URL",
                "AUTH_SECRET",
                "NEXTAUTH_SECRET",
                "PGPASSWORD",
                "PGSERVICE",
                "PGOPTIONS",
                "PGHOSTADDR",
                "OPS_OPERATOR_URL",
                "LIFECYCLE_LOCAL_DB",
                "GATEWAY_INTERNAL_URL",
                "CONSOLE_INTERNAL_URL",
            }
            for k in os.environ
        )
    )
    value = os.getenv("OPS_MFA_KEY", "")
    require(len(value) == 44)
    key = base64.b64decode(value, altchars=b"-_", validate=True)
    require(
        len(key) == 32 and len(set(key)) >= 16 and base64.urlsafe_b64encode(key).decode() == value
    )
    require(hashlib.sha256(key).hexdigest() == os.getenv("OPS_MFA_KEY_SHA256"))
    Fernet(value.encode())
    endpoint(os.getenv("OPS_DATABASE_URL", ""), ROLE)


def endpoint(dsn, role):
    url = urlsplit(dsn)
    require(
        url.scheme in ("postgres", "postgresql")
        and url.hostname == HOST
        and (url.port or 5432) == PORT
        and url.path == "/" + DATABASE
        and url.username == role
        and url.password
        and not url.query
        and not url.fragment
        and not any(ch.isspace() for ch in dsn)
    )
    return url


def trust():
    context = ssl.create_default_context(cafile=certifi.where())
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    return context


TABLES = {
    "staff": (
        "id:uuid email:text role:text state:text revision:int4 password_hash:text? factor:bytea? last_step:int8 ticket:text? deadline:int8?",
        {"SELECT", "INSERT", "UPDATE"},
    ),
    "sessions": (
        "id:uuid staff_id:uuid digest:text issued:int8 touched:int8",
        {"SELECT", "INSERT", "UPDATE", "DELETE"},
    ),
    "throttle": ("bucket:text hits:int4 until_time:int8", {"SELECT", "INSERT", "UPDATE", "DELETE"}),
    "audit": (
        "seq:int8 recorded:int8 actor:text action:text subject:text reason:text previous:text hash:text",
        {"SELECT", "INSERT"},
    ),
}


async def inspect(db):
    async with db.transaction(readonly=True):
        await db.execute("SET LOCAL search_path=pg_catalog")
        if QA_ONLY:
            require(await db.fetchval("SELECT oid FROM pg_database WHERE datname=current_database()") == QA_OID)
        require(
            await db.fetchval(
                """
        SELECT current_database()=$1 AND session_user=$2 AND current_user=$2
          AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
          AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid)
          AND NOT EXISTS(SELECT FROM pg_namespace WHERE has_schema_privilege(oid,'CREATE'))
          AND NOT has_database_privilege(current_database(),'CREATE,TEMP')
          AND NOT EXISTS(SELECT FROM pg_database WHERE datname IN ('controlplane_governance_activation','controlplane_lifecycle_qa','controlplane_internal_operations')
                         AND has_database_privilege(oid,'CONNECT'))
          AND EXISTS(SELECT FROM pg_roles WHERE rolname=$3 AND NOT rolcanlogin
                     AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls))
          AND EXISTS(SELECT FROM pg_database d WHERE datname=$1 AND pg_get_userbyid(datdba)=$3
                     AND NOT EXISTS (SELECT FROM aclexplode(coalesce(d.datacl,acldefault('d',d.datdba)))
                                     WHERE grantee=0 OR (grantee=r.oid AND is_grantable)))
          AND NOT EXISTS(SELECT FROM pg_roles WHERE rolname IN ('cp_governance_preview','cp_lifecycle_preview','cp_lifecycle_web','cp_ops_preview','cp_ops_operator','cp_ops_owner')
                      AND has_database_privilege(oid,current_database(),'CONNECT'))
          AND EXISTS(SELECT FROM pg_namespace WHERE nspname='ops' AND pg_get_userbyid(nspowner)=$3
                     AND has_schema_privilege(oid,'USAGE')
                     AND NOT EXISTS(SELECT FROM aclexplode(nspacl) WHERE grantee=0 OR (grantee=r.oid AND is_grantable)))
          AND NOT EXISTS(SELECT FROM pg_class WHERE relowner=r.oid)
          AND NOT EXISTS(SELECT FROM pg_proc WHERE proowner=r.oid)
          AND NOT EXISTS(SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
             WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND p.prosecdef AND has_function_privilege(p.oid,'EXECUTE'))
        FROM pg_roles r WHERE r.rolname=current_user
        """,
                DATABASE,
                ROLE,
                OWNER,
            )
        )
        rows = await db.fetch("""
          SELECT relname, relkind::text AS relkind, pg_get_userbyid(relowner) AS owner, relrowsecurity,
          ARRAY(SELECT attname||':'||typname||CASE WHEN attnotnull THEN '' ELSE '?' END
              FROM pg_attribute JOIN pg_type ON atttypid=pg_type.oid WHERE attrelid=c.oid
              AND attnum>0 AND NOT attisdropped ORDER BY attnum) AS shape,
          ARRAY(SELECT privilege_type FROM aclexplode(c.relacl) WHERE grantee=current_user::regrole) AS grants,
          EXISTS(SELECT FROM aclexplode(c.relacl) WHERE grantee=0 OR (grantee=current_user::regrole AND is_grantable))
          OR EXISTS(SELECT FROM pg_attribute WHERE attrelid=c.oid AND attacl IS NOT NULL) AS extra,
          EXISTS(SELECT FROM pg_index WHERE indrelid=c.oid AND indisprimary AND indisvalid) AS pk
          FROM pg_class c WHERE relnamespace='ops'::regnamespace AND relkind NOT IN ('i','I')
        """)
        require({r["relname"] for r in rows} == set(TABLES))
        for row in rows:
            shape, grants = TABLES[row["relname"]]
            require(
                row["owner"] == OWNER
                and row["relkind"] == "r"
                and not row["relrowsecurity"]
                and row["pk"]
                and not row["extra"]
                and row["shape"] == shape.split()
                and set(row["grants"]) == grants
            )
        require(
            await db.fetchval(
                """
            SELECT count(*)=1 AND bool_and(t.tgname='immutable' AND t.tgenabled IN ('O','A')
            AND t.tgtype=58 AND t.tgqual IS NULL AND t.tgattr=''::int2vector AND p.oid='ops.immutable()'::regprocedure
            AND pg_get_userbyid(p.proowner)=$1 AND p.prosrc=$2)
            FROM pg_trigger t JOIN pg_proc p ON t.tgfoid=p.oid
            WHERE t.tgrelid='ops.audit'::regclass AND NOT t.tgisinternal
        """,
                OWNER,
                "\nBEGIN RAISE EXCEPTION 'Append only'; END\n",
            )
        )
