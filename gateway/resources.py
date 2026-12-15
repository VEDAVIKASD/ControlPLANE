"""Postgres admission in the same transaction as the permanent request tombstone."""

import asyncio
import logging
import os

from fastapi import HTTPException
from sqlalchemy import text

log = logging.getLogger(__name__)


def limit(name, default):
    try:
        value = int(os.getenv("CP_" + name, str(default)))
        if 0 < value <= 1000000000:
            return value
    except ValueError:
        pass
    raise HTTPException(503, "Invalid admission configuration")


def config():
    return {
        k: limit(k, n)
        for k, n in {
            "WORKSPACE_RPM": 60,
            "ACCOUNT_RPM": 60,
            "KEY_RPM": 30,
            "CONCURRENCY": 4,
            "GENERATION_BUDGET": 250000,
            "EVALUATOR_BUDGET": 120000,
            "OUTPUT_CAP": 4096,
            "FAILURES": 5,
        }.items()
    }


async def reserve(
    db, *, workspace, rid, account, credential, provider, generation, evaluator, policy
):
    limits = config()
    # A global lock order prevents deadlock even with shared creators. Only held during admission.
    scopes = {"workspace": workspace, "account": account, "credential": credential}
    await db.execute(text("SET LOCAL lock_timeout='2s'"))
    await db.execute(text("SET LOCAL statement_timeout='4s'"))
    for name, value in sorted(scopes.items()):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,515))"),
            {"scope": name + ":" + value},
        )
    for name, value in scopes.items():
        # Only hard-coded column names. Take the clock after acquiring all locks.
        row = (
            await db.execute(
                text(f"""WITH tick AS (SELECT clock_timestamp() AS t)
        SELECT count(*) FILTER(WHERE started>t-interval '60 seconds') rpm,
        count(*) FILTER(WHERE finished IS NULL AND started>t-interval '60 seconds') active,
        coalesce(sum(generation) FILTER(WHERE started>t-interval '60 seconds'),0) gen,
        coalesce(sum(evaluator) FILTER(WHERE started>t-interval '60 seconds'),0) ev,
        count(*) FILTER(WHERE started>t-:span*interval '1 second') calls,
        coalesce(sum(generation) FILTER(WHERE started>t-:span*interval '1 second'),0) cost,
        count(*) FILTER(WHERE provider=:provider AND outcome='failed' AND finished>t-interval '30 seconds') failures
        FROM cp_admissions CROSS JOIN tick WHERE {name}=:value
        AND started>t-:lookback*interval '1 second'"""),
                {
                    "value": value,
                    "span": policy.window_seconds,
                    "lookback": max(90, policy.window_seconds),
                    "provider": provider,
                },
            )
        ).one()
        if name == "workspace" and row.failures >= limits["FAILURES"]:
            raise HTTPException(503, "Provider cooling down", headers={"Retry-After": "30"})
        rpm = limits[("KEY" if name == "credential" else name.upper()) + "_RPM"]
        if (
            row.rpm >= rpm
            or row.active >= limits["CONCURRENCY"]
            or row.gen + generation > limits["GENERATION_BUDGET"]
            or row.ev + evaluator > limits["EVALUATOR_BUDGET"]
            or (
                name == "workspace"
                and policy.enabled
                and (
                    row.calls >= policy.max_requests_per_window
                    or row.cost + generation > policy.max_tokens_per_window
                )
            )
        ):
            raise HTTPException(429, "Request budget exhausted", headers={"Retry-After": "60"})
    await db.execute(
        text("""INSERT INTO cp_admissions(workspace,rid,account,credential,provider,generation,evaluator)
    VALUES(:workspace,:rid,:account,:credential,:provider,:generation,:evaluator)"""),
        dict(**scopes, rid=rid, provider=provider, generation=generation, evaluator=evaluator),
    )


async def finish(db, workspace, rid, outcome):
    result = await db.execute(
        text("""UPDATE cp_admissions SET outcome=:result,finished=clock_timestamp()
    WHERE workspace=:ws AND rid=:rid AND finished IS NULL"""),
        {"ws": workspace, "rid": rid, "result": outcome},
    )
    if result.rowcount != 1:
        raise HTTPException(503, "Reservation lost")


async def failure(request, rid, status):
    # Storage loss must not mask the original failure. No request fields in fallback logs.
    if getattr(request.state, "committed", False):
        return
    try:
        if request.app.state.engine.dialect.name != "postgresql":
            return
        async with asyncio.timeout(1), request.app.state.sessionmaker.begin() as db:
            ws = getattr(request.state, "admitted", None)
            if ws:
                await finish(db, ws, rid, "interrupted")
            await db.execute(
                text("""INSERT INTO cp_failures(hour,status) VALUES(date_trunc('hour',now()),:s)
             ON CONFLICT(hour,status) DO UPDATE SET total=cp_failures.total+1"""),
                {"s": status},
            )
    except Exception:  # noqa: BLE001 - preserve original status
        log.warning("gateway_failure_telemetry_unavailable status=%d", status)


async def ready(sessions):
    from ledger.receipt import public_keys, verification_key

    config()
    if not verification_key() or not public_keys():
        return False
    async with sessions() as db:
        if db.get_bind().dialect.name != "postgresql":
            return False
        return await db.scalar(
            text("""SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls OR rolreplication)
        AND current_setting('transaction_isolation')='read committed'
        AND NOT has_database_privilege(current_database(),'CREATE,TEMP')
        AND (SELECT count(*)=1 FROM cp_receipt_cutover)
        AND NOT has_table_privilege('cp_receipt_cutover','DELETE,TRUNCATE,TRIGGER')
        AND NOT has_any_column_privilege('cp_receipt_cutover','INSERT,UPDATE')
        AND has_sequence_privilege('audit_events_id_seq','USAGE')
        AND NOT EXISTS (SELECT FROM unnest(ARRAY['cp_admissions','cp_failures','cp_signed_receipts',
          'audit_events','request_reservations']) t WHERE NOT has_table_privilege(t,'SELECT')
          OR has_table_privilege(t,'DELETE,TRUNCATE,TRIGGER'))
        AND NOT EXISTS (
          SELECT FROM pg_attribute WHERE attnum>0 AND NOT attisdropped
          AND ((attrelid='cp_admissions'::regclass AND attname NOT IN ('finished','outcome'))
            OR (attrelid='cp_failures'::regclass AND attname<>'total'))
          AND has_column_privilege(attrelid,attnum,'UPDATE'))
        AND NOT has_schema_privilege('public','CREATE')
        AND has_table_privilege('cp_admissions','INSERT') AND has_table_privilege('cp_admissions','SELECT')
        AND has_column_privilege('cp_admissions','finished','UPDATE') AND has_column_privilege('cp_admissions','outcome','UPDATE')
        AND NOT has_column_privilege('cp_admissions','generation','UPDATE')
        AND has_table_privilege('cp_failures','INSERT') AND has_column_privilege('cp_failures','total','UPDATE')
        AND has_table_privilege('request_reservations','INSERT') AND has_table_privilege('audit_events','INSERT')
        AND has_table_privilege('cp_signed_receipts','INSERT')
        AND NOT EXISTS (SELECT FROM unnest(ARRAY['cp_signed_receipts','audit_events','request_reservations']) t
          WHERE has_table_privilege(t,'UPDATE,DELETE,TRUNCATE') OR has_any_column_privilege(t,'UPDATE'))
        FROM pg_roles WHERE rolname=current_user""")
        )
