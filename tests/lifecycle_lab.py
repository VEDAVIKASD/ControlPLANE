"""Disposable customer and private service fixtures. Never read a real database URL."""

import asyncio
import os
import secrets
import socket
import ssl
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import asyncpg
import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from console.backend import platform
from console.backend.lifecycle import private_app
from console.backend.main import create_app
from ledger.db import get_sessionmaker
from tests.integration.test_platform import CSRF


@contextmanager
def service(mp, staff):
    host = "127.0.0.1"
    port = int(os.environ["OPS_TEST_PG_PORT"])
    ca = ssl.create_default_context(cafile=os.environ["OPS_TEST_CA"])
    suffix = uuid4().hex
    name = "customer_test_" + suffix
    role = "lifecycle_" + suffix
    web = "web_" + suffix
    verify_pw = secrets.token_urlsafe(32)

    owner = "lc_owner_" + suffix
    web_pw = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(32)
    root = Path(os.environ["OPS_TEST_PG_PASSWORD_FILE"]).read_text().strip()

    async def sql(query, *args, database=name):
        conn = await asyncpg.connect(
            host=host, port=port, user="postgres", password=root, database=database, ssl=ca
        )
        try:
            if args:
                return await conn.fetch(query, *args)
            return await conn.execute(query)
        finally:
            await conn.close()

    cleanup_pw = secrets.token_urlsafe(24)

    async def setup():
        await sql(f"CREATE ROLE {owner} NOLOGIN", database="postgres")
        await sql(f"CREATE DATABASE {name} OWNER {owner}", database="postgres")
        await sql(f"""REVOKE ALL ON DATABASE {name} FROM PUBLIC;
            CREATE ROLE {role} LOGIN PASSWORD '{password}';
            CREATE ROLE {web} LOGIN PASSWORD '{web_pw}';
            GRANT CONNECT ON DATABASE {name} TO {role},{web};
            REVOKE CREATE ON SCHEMA public FROM PUBLIC""")
        for file in [
            Path("ledger/schema.sql"),
            *sorted(Path("ledger/migrations").glob("00[1-6]*sql")),
        ]:
            await sql(f"SET ROLE {owner};" + file.read_text())
        await sql(
            f"SET ROLE {owner};"
            + Path("lifecycle_service/offboarding.sql")
            .read_text()
            .replace("cp_lifecycle_preview", role)
            .replace("cp_lifecycle_web", web)
            .replace("cp_lifecycle_owner", owner)
            .replace("controlplane_lifecycle_qa", name)
        )
        await sql(
            Path("lifecycle_service/grants.sql").read_text().replace("cp_lifecycle_preview", role)
        )
        await sql(
            Path("lifecycle_service/web_grants.sql").read_text().replace("cp_lifecycle_web", web)
        )
        await sql(f"""CREATE ROLE verifier_{suffix} LOGIN PASSWORD '{verify_pw}';
        CREATE ROLE cleanup_{suffix} LOGIN PASSWORD '{cleanup_pw}';
        GRANT CONNECT ON DATABASE {name} TO cleanup_{suffix};
        GRANT SELECT,DELETE ON cp_admissions,cp_failures,cp_integrity_checks TO cleanup_{suffix};
        GRANT CONNECT ON DATABASE {name} TO verifier_{suffix};
        GRANT SELECT ON cp_signed_receipts,audit_events TO verifier_{suffix};
        GRANT INSERT(events,valid_chain,samples,matched) ON cp_integrity_checks TO verifier_{suffix};
        """)
        assert not (
            await sql("SELECT has_database_privilege($1,$2,'CONNECT') allowed", staff.role, name)
        )[0]["allowed"]
        assert not (
            await sql("SELECT has_database_privilege($1,$2,'CONNECT') allowed", role, staff.db)
        )[0]["allowed"]

        assert not (
            await sql("SELECT has_database_privilege($1,$2,'CONNECT') allowed", web, staff.db)
        )[0]["allowed"]
        for table, column in (
            ("platform_workspaces", "provider_secret"),
            ("audit_events", "claim_text"),
            ("audit_events", "action"),
            ("platform_keys", "digest"),
            ("platform_sessions", "digest"),
            ("platform_accounts", "password_hash"),
            ("platform_accounts", "recovery_hash"),
        ):
            assert not (
                await sql(
                    "SELECT has_column_privilege($1,$2,$3,'SELECT') allowed", role, table, column
                )
            )[0]["allowed"]

    asyncio.run(setup())

    def engine(user, pw):
        return create_async_engine(
            f"postgresql+asyncpg://{user}:{pw}@{host}:{port}/{name}",
            poolclass=NullPool,
            hide_parameters=True,
            connect_args={"ssl": ca},
        )

    async def verify_web():
        from gateway import governance_preflight, lifecycle_preflight

        async with engine(web, web_pw).connect() as conn:
            for check in (
                governance_preflight.MIGRATION,
                governance_preflight.RESTRICTIONS,
                lifecycle_preflight.CHECK,
            ):
                assert await conn.scalar(check) is True

    asyncio.run(verify_web())
    signing = Ed25519PrivateKey.generate()
    private = private_app(
        get_sessionmaker(engine(role, password)), signing.public_key(), "https://testserver"
    )
    mp.setenv("OPS_LIFECYCLE_SIGNING_KEY", signing.private_bytes_raw().hex())
    mp.setattr(platform, "enabled", lambda: True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        mp.setenv("OPS_LIFECYCLE_PORT", str(sock.getsockname()[1]))
        mp.setenv("OPS_LIFECYCLE_CA", os.environ["OPS_TEST_CA"])
        base = Path(os.environ["OPS_TEST_CA"]).parent
        # Only the public verification key and restricted local role cross into the child.
        child = {
            "PATH": os.environ["PATH"],
            "HOME": os.environ["HOME"],
            "LIFECYCLE_PUBLIC_KEY": signing.public_key().public_bytes_raw().hex(),
            "LIFECYCLE_LOCAL_PORT": os.environ["OPS_LIFECYCLE_PORT"],
            "LIFECYCLE_LOCAL_DB": f"postgresql+asyncpg://{role}:{password}@{host}:{port}/{name}",
            "LIFECYCLE_DATABASE_CA": os.environ["OPS_TEST_CA"],
        }
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "console.backend.lifecycle:local_service",
                "--factory",
                "--fd",
                str(sock.fileno()),
                "--ssl-certfile",
                str(base / "server.crt"),
                "--ssl-keyfile",
                str(base / "server.key"),
                "--no-access-log",
                "--log-level",
                "error",
                "--ws",
                "none",
            ],
            env=child,
            pass_fds=(sock.fileno(),),
        )
        try:
            with httpx.Client(
                verify=ssl.create_default_context(cafile=os.environ["OPS_TEST_CA"]),
                trust_env=False,
                timeout=1,
            ) as probe:
                for _ in range(200):
                    assert process.poll() is None
                    try:
                        if (
                            probe.get(
                                "https://127.0.0.1:" + os.environ["OPS_LIFECYCLE_PORT"] + "/"
                            ).status_code
                            == 404
                        ):
                            break
                    except httpx.TransportError:
                        time.sleep(0.05)
                else:
                    raise RuntimeError("Local service startup timeout")
            customer = create_app(engine=engine(web, web_pw))
            with TestClient(customer, headers=CSRF) as client:
                yield SimpleNamespace(
                    customer=client,
                    new_gateway_engine=lambda: engine(web, web_pw),
                    maintenance=get_sessionmaker(engine("cleanup_" + suffix, cleanup_pw)),
                    verifier=get_sessionmaker(engine("verifier_" + suffix, verify_pw)),
                    app=customer,
                    private=private,
                    signing=signing,
                    sql=lambda *args: asyncio.run(sql(*args)),
                    role=role,
                    web=web,
                    owner=owner,
                    receiver_engine=engine(role, password),
                    web_engine=engine(web, web_pw),
                )
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
