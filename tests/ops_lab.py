"""Disposable PostgreSQL only. Never read a production DSN."""

import asyncio
import os
import secrets
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import asyncpg
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from console.backend.main import create_app
from console.ops import core, operator
from ledger.db import init_models
from tests.integration.test_gateway_roundtrip import _sqlite_engine

ORIGIN = "https://ops.example.test"
HEAD = {"origin": ORIGIN, "x-cp-ops": "1"}
ADMIN = "admin@example.test"
JUST = {"confirm": True, "reference": "QA-123", "reason": "access_review"}


def lab(tmp, mp):
    suffix = uuid4().hex
    name = "ops_test_" + suffix
    role = "staff_" + suffix
    pw = secrets.token_urlsafe(32)
    opts = {"host": "127.0.0.1", "port": int(os.environ["OPS_TEST_PG_PORT"]), "ssl": False}

    async def root(database="postgres"):
        return await asyncpg.connect(
            **opts,
            user="postgres",
            password=Path(os.environ["OPS_TEST_PG_PASSWORD_FILE"]).read_text().strip(),
            database=database,
        )

    async def setup():
        db = await root()
        await db.execute(f"CREATE DATABASE {name}")
        await db.close()
        db = await root(name)
        await db.execute(Path("console/ops/schema.sql").read_text())
        await db.execute(f"""CREATE ROLE {role} LOGIN PASSWORD '{pw}';
            GRANT USAGE ON SCHEMA ops TO {role};
            GRANT SELECT,INSERT,UPDATE ON ops.staff TO {role};
            GRANT SELECT,INSERT,UPDATE,DELETE ON ops.sessions, ops.throttle TO {role};
            GRANT SELECT,INSERT ON ops.audit TO {role}""")
        await db.close()

    asyncio.run(setup())

    async def conn():
        return await asyncpg.connect(**opts, database=name, user=role, password=pw)

    async def sql(query, *args):
        db = await conn()
        try:
            return await db.fetch(query, *args)
        finally:
            await db.close()

    mp.setattr(core, "connect", conn)
    mp.setenv("OPS_DATABASE_URL", "local-test-only")
    mp.setenv("OPS_ORIGIN", ORIGIN)
    mp.setenv("OPS_MFA_KEY", Fernet.generate_key().decode())
    mp.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    t = [1800000000]
    mp.setattr(core, "now", lambda: t[0])

    def issue(command="bootstrap", email=ADMIN, verified=True):
        path = tmp / uuid4().hex
        asyncio.run(
            operator.execute(
                SimpleNamespace(
                    command=command,
                    email=email,
                    reference="QA-123",
                    confirm=True,
                    identity_verified=verified,
                    output=path,
                )
            )
        )
        assert path.stat().st_mode & 0o777 == 0o600
        ticket = path.read_text().strip()
        path.unlink()
        return ticket

    app = create_app(engine=_sqlite_engine(tmp / "customers.db"))
    with TestClient(app, base_url=ORIGIN, headers=HEAD) as client:
        client.portal.call(init_models, app.state.engine)
        yield SimpleNamespace(
            client=client, issue=issue, sql=lambda *args: asyncio.run(sql(*args)), clock=t, app=app
        )
