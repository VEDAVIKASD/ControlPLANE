"""Disposable PostgreSQL only. Ignore inherited application configuration."""

import asyncio
import base64
import hashlib
import os
import secrets
import ssl
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import asyncpg
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from console.ops import core, operator, preflight
from console.ops.standalone import create_app

ORIGIN = preflight.ORIGIN
HEAD = {"origin": ORIGIN, "x-cp-ops": "1"}
ADMIN = "admin@example.test"
JUST = {"confirm": True, "reference": "QA-123", "reason": "access_review"}


def lab(tmp, mp):
    mp.setattr(preflight, "QA_ONLY", False)  # Disposable cluster supports the full role regression suite.
    suffix = uuid4().hex
    name = "ops_test_" + suffix
    role = "staff_" + suffix
    owner = "owner_" + suffix
    op = "operator_" + suffix
    pw = secrets.token_urlsafe(32)
    other = secrets.token_urlsafe(32)
    host = "127.0.0.1"
    port = int(os.environ["OPS_TEST_PG_PORT"])
    ca = os.environ["OPS_TEST_CA"]
    mp.setattr(preflight.certifi, "where", lambda: ca)
    for k, v in {
        "HOST": host,
        "PORT": port,
        "DATABASE": name,
        "ROLE": role,
        "OWNER": owner,
        "OPERATOR": op,
    }.items():
        mp.setattr(preflight, k, v)

    async def root(database="postgres"):
        return await asyncpg.connect(
            host=host,
            port=port,
            ssl=ssl.create_default_context(cafile=ca),
            user="postgres",
            password=Path(os.environ["OPS_TEST_PG_PASSWORD_FILE"]).read_text().strip(),
            database=database,
        )

    async def setup():
        db = await root()
        await db.execute(f"""CREATE ROLE {owner} NOLOGIN;
                CREATE ROLE {role} LOGIN PASSWORD '{pw}';
                CREATE ROLE {op} LOGIN PASSWORD '{other}';""")
        await db.execute(f"CREATE DATABASE {name} OWNER {owner}")
        await db.execute(
            f"REVOKE ALL ON DATABASE {name} FROM PUBLIC; GRANT CONNECT ON DATABASE {name} TO {role},{op}"
        )
        await db.close()
        db = await root(name)
        await db.execute(f"SET ROLE {owner}")
        await db.execute(Path("console/ops/schema.sql").read_text())
        await db.execute(Path("console/ops/monitoring-indexes.sql").read_text())
        await db.execute(f"""GRANT USAGE ON SCHEMA ops TO {role},{op};
            GRANT SELECT,INSERT,UPDATE ON ops.staff TO {role},{op};
            GRANT SELECT,INSERT,UPDATE,DELETE ON ops.sessions, ops.throttle TO {role};
            GRANT SELECT,DELETE ON ops.sessions TO {op};
            GRANT SELECT,INSERT ON ops.audit TO {role},{op}""")
        await db.close()

    asyncio.run(setup())

    async def sql(query, *args, admin=False):
        db = await root(name) if admin else await core.connect()
        try:
            return await db.fetch(query, *args)
        finally:
            await db.close()

    for k in list(os.environ):
        if k.startswith(
            (
                "CONTROLPLANE_",
                "VERCEL",
                "GEMINI_",
                "POSTGRES_",
                "AI_GATEWAY_",
                "VITE_",
                "NEXT_PUBLIC_",
                "ANTHROPIC_",
                "OPENAI_",
            )
        ) or k in ("OPS_OPERATOR_URL", "DATABASE_URL", "AUTH_SECRET", "NEXTAUTH_SECRET"):
            mp.delenv(k)
    mp.setenv("OPS_DATABASE_URL", f"postgresql://{role}:{pw}@{host}:{port}/{name}")
    mp.setenv("OPS_ORIGIN", ORIGIN)
    key = Fernet.generate_key()
    mp.setenv("OPS_MFA_KEY", key.decode())
    mp.setenv("OPS_MFA_KEY_SHA256", hashlib.sha256(base64.urlsafe_b64decode(key)).hexdigest())
    t = [1800000000]
    mp.setattr(core, "now", lambda: t[0])

    def issue(command="bootstrap", email=ADMIN, verified=True, digest=None):
        ticket = secrets.token_urlsafe(32) if digest is None else None
        with mp.context() as private:
            private.setenv("OPS_OPERATOR_URL", f"postgresql://{op}:{other}@{host}:{port}/{name}")
            asyncio.run(
                operator.execute(
                    SimpleNamespace(
                        command=command,
                        email=email,
                        reference="QA-123",
                        confirm=True,
                        identity_verified=verified,
                        digest=core.digest(ticket) if ticket else digest,
                    )
                )
            )
        return ticket

    app = create_app(Path("staff/dist"))
    with TestClient(app, base_url=ORIGIN, headers=HEAD) as client:
        yield SimpleNamespace(
            client=client,
            issue=issue,
            sql=lambda *args, **kw: asyncio.run(sql(*args, **kw)),
            clock=t,
            app=app,
            role=role,
            owner=owner,
            db=name,
        )
