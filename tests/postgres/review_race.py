"""Exercise real PostgreSQL row locks in a fresh, private, loopback-only cluster."""

import os
import secrets
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from console.backend.main import create_app
from ledger.audit import verify_chain
from ledger.db import init_models
from ledger.models import AuditEvent
from tests.integration.test_customer import seed
from tests.integration.test_platform import CSRF, onboard


def run(port, password):
    os.environ["CONTROLPLANE_PLATFORM_ENABLED"] = "1"
    engine = create_async_engine(
        "postgresql+asyncpg://fixture@/postgres",
        connect_args={"host": "127.0.0.1", "port": port, "password": password},
        poolclass=NullPool,
    )
    app = create_app(engine=engine)
    with TestClient(app) as owner, TestClient(app) as admin:
        owner.portal.call(init_models, engine)

        async def apply_migration():
            # Fresh throwaway cluster only. Reproduce upgrading the pre-4C schema.
            async with engine.begin() as connection:
                await connection.exec_driver_sql("DROP TABLE workspace_governance")
                sql = Path("ledger/migrations/003_workspace_governance.sql").read_text()
                await connection.exec_driver_sql(sql)

        owner.portal.call(apply_migration)
        tenant, _ = onboard(owner, "owner@example.test", "A")
        onboard(admin, "admin@example.test", "B")
        root = "/api/platform/workspaces/" + tenant
        owner.portal.call(seed, app, tenant, 1)
        path = root + "/judgments/fixture-0000"
        assert admin.post(path, headers=CSRF, json={"agree": True}).status_code == 403
        invite = (
            owner.post(root + "/invitations", headers=CSRF, json={"role": "admin"})
            .raise_for_status()
            .json()
        )
        admin.post(
            "/api/platform/invitations/redeem",
            headers=CSRF,
            json={"code": invite["invitation_code"]},
        ).raise_for_status()
        gate = Barrier(2)

        def submit(client):
            gate.wait(10)
            return client.post(path, headers=CSRF, json={"agree": client is owner}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(submit, [owner, admin]))
        assert statuses == [200, 409], statuses

        config = root + "/governance"
        assert admin.get(config).status_code == 403

        def change(mode):
            gate.wait(10)
            return owner.put(
                config, headers=CSRF, json={"revision": 0, "controls": {"mode": mode}}
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(change, ["strict", "enhanced"])) == [200, 409]
        assert owner.get(config).json()["revision"] == 1
        print("Migration applied, owner race [200,409], admin rejected")

        async def verify():
            async with app.state.sessionmaker() as session:
                rows = (await session.scalars(select(AuditEvent).order_by(AuditEvent.id))).all()
                assert len([r for r in rows if r.kind == "human_review"]) == 1
                assert len([r for r in rows if r.kind == "governance_edit"]) == 1
                assert verify_chain(rows)

        owner.portal.call(verify)
        print("Two managers", statuses, "one judgment, chain verified")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        password = secrets.token_urlsafe(32)
        pwfile = Path(directory) / "password"
        pwfile.write_text(password + "\n")
        bins = Path(os.environ["PG_BIN"])
        db = Path(directory) / "db"
        subprocess.run(
            [
                bins / "initdb",
                "-D",
                db,
                "-U",
                "fixture",
                "-A",
                "scram-sha-256",
                f"--pwfile={pwfile}",
                "--no-locale",
                "-E",
                "UTF8",
            ],
            check=True,
        )
        ctl = [bins / "pg_ctl", "-D", db, "-w"]
        subprocess.run(
            [*ctl, "-o", f"-p {port} -h 127.0.0.1 -c unix_socket_directories=", "start"],
            check=True,
        )
        try:
            run(port, password)
        finally:
            subprocess.run([*ctl, "stop"], check=True)
