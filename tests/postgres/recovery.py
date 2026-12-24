"""Offline, isolated cluster cold backup, interrupted migration and restore rehearsal."""

import asyncio
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import asyncpg


async def exercise(port, password, *, restore=False):
    db = await asyncpg.connect(
        host="127.0.0.1", port=port, user="fixture", database="postgres", password=password
    )
    try:
        if not restore:
            await db.execute(Path("ledger/schema.sql").read_text())
            for file in sorted(Path("ledger/migrations").glob("00[1-5]*sql")):
                await db.execute(file.read_text())
            await db.execute("INSERT INTO request_reservations VALUES ('fixture','kept')")
            sql = Path("ledger/migrations/006_hardening.sql").read_text()
            await db.execute(sql.split("COMMIT;")[0])
            await db.execute("ROLLBACK")
            assert not await db.fetchval("SELECT to_regclass('cp_admissions')")
            await db.execute(sql)
            await db.execute("""INSERT INTO cp_admissions(workspace,rid,account,credential,provider,generation,evaluator)
            SELECT n::text,n::text,n::text,n::text,'local',100,50 FROM generate_series(1,10000) n""")
        await db.execute("ANALYZE cp_admissions")
        assert await db.fetchval("SELECT count(*) FROM cp_admissions") == 10000
        assert await db.fetchval("SELECT request_id FROM request_reservations") == "kept"
        plan = await db.fetch(
            "EXPLAIN (ANALYZE,BUFFERS) SELECT count(*) FROM cp_admissions WHERE account='23' AND started>now()-interval '60 seconds'"
        )
        assert any("cp_admit_actor" in r[0] for r in plan)
        print("restored" if restore else "original", plan[-1][0])
    finally:
        await db.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        password = secrets.token_urlsafe(32)
        root = Path(directory)
        (root / "private").write_text(password + "\n")
        bins = Path(os.environ["PG_BIN"])
        db = root / "original"
        subprocess.run(
            [
                bins / "initdb",
                "-D",
                db,
                "-U",
                "fixture",
                "-A",
                "scram-sha-256",
                f"--pwfile={root / 'private'}",
                "--no-locale",
                "-E",
                "UTF8",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        for restore in (False, True):
            if restore:
                db = shutil.copytree(db, root / "restored")
            ctl = [bins / "pg_ctl", "-D", db, "-w"]
            subprocess.run(
                [
                    *ctl,
                    "-l",
                    root / "local.log",
                    "-o",
                    f"-p {port} -h 127.0.0.1 -c unix_socket_directories=",
                    "start",
                ],
                check=True,
            )
            try:
                asyncio.run(exercise(port, password, restore=restore))
            finally:
                subprocess.run([*ctl, "stop"], check=True)
