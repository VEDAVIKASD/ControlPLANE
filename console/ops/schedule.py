"""Run every minute from a local supervisor. No HTTP endpoint or user impersonation."""

import asyncio
import os
from types import SimpleNamespace
from uuid import UUID

from console.lifecycle_contract import Monitor

from . import core, incidents, lifecycle

SCANNER = UUID("bb8cbf85-91da-4a6b-9755-0e730dff7445")


async def tick():
    if "VERCEL" in os.environ or "VERCEL_ENV" in os.environ or os.getenv("CP_LOCAL_SCAN") != "1":
        raise RuntimeError("Local scheduler disabled")
    db = await core.connect()
    try:
        if not await db.fetchval("SELECT pg_try_advisory_lock(515551)"):
            return False
        minute = await db.fetchval("SELECT floor(extract(epoch from now())/60)::bigint")
        reference = f"AUTO-{minute}"
        if await db.fetchval(
            "SELECT EXISTS(SELECT FROM ops.audit WHERE action='threshold.scan' AND actor=$1 AND subject=$2)",
            str(SCANNER),
            reference,
        ):
            return False
        actor = {"id": SCANNER, "role": "viewer"}
        async with core.transaction(db):
            await core.audit(db, SCANNER, "intent.scheduled_scan", reference)
        metrics = await lifecycle.send(actor, Monitor(action="overview"))
        async with core.transaction(db):
            await incidents.scan(
                SimpleNamespace(state=SimpleNamespace(db=db, user=actor)),
                metrics,
                incidents.Approval(confirm=True, reference=reference),
            )
        return True
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(tick())
