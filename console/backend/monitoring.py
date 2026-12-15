"""Private aggregate read model. Never fetch event payloads or credential columns."""

import os

from fastapi import HTTPException
from sqlalchemy import text

from console.lifecycle_contract import Snapshot


# Seven UTC calendar days including today. Pending work and lifecycle are current.
async def snapshot(db, cmd):
    days = int(os.getenv("CP_MONITOR_DAYS", "7"))
    if not 1 <= days <= 31:
        raise ValueError("Invalid monitoring window")
    scope = {
        "span": days - 1,
        "wid": str(cmd.workspace) if cmd.workspace else None,
        "uid": str(cmd.account) if cmd.account else None,
    }

    async def rows(sql):
        return (await db.execute(text(sql), scope)).mappings().all()

    await db.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    if cmd.workspace and not await rows("""
        SELECT 1 FROM platform_workspaces w JOIN platform_organizations o ON o.id=w.organization_id
        WHERE w.id=:wid AND o.owner_id=:uid"""):
        raise HTTPException(409)
    (info,) = await rows("""
      WITH owners AS (
        SELECT DISTINCT a.id, CASE WHEN a.lifecycle='active' AND x.account_id IS NOT NULL THEN 'pending'
        ELSE a.lifecycle END AS state FROM platform_accounts a
        JOIN platform_organizations o ON o.owner_id=a.id
        LEFT JOIN platform_activations x ON x.account_id=a.id
        WHERE CAST(:uid AS text) IS NULL OR a.id=:uid
      )
      SELECT extract(epoch from now())::bigint as_of,
      (SELECT count(*) FROM platform_organizations WHERE CAST(:uid AS text) IS NULL OR owner_id=:uid) organizations,
      count(*) FILTER(WHERE state='active') active,
      count(*) FILTER(WHERE state='offboarded') offboarded,
      count(*) FILTER(WHERE state='suspended') suspended,
      count(*) FILTER(WHERE state IN ('pending','recovering')) onboarding
      FROM owners""")
    (bindings,) = await rows("""
      SELECT count(*) workspaces,count(*) FILTER(WHERE connected) connected,
      coalesce(sum(active_keys),0)::bigint active_keys, coalesce(sum(revoked_keys),0)::bigint revoked_keys
      FROM cp_workspace_status WHERE CAST(:wid AS text) IS NULL OR id=:wid""")
    where = " WHERE (CAST(:wid AS text) IS NULL OR tenant_id=:wid) AND created_at<=now()"
    recent = where + " AND created_at>=current_date - CAST(:span AS integer)"
    (pending,) = await rows(
        "SELECT count(*) FILTER(WHERE pending) pending, extract(epoch from max(created_at))::bigint last_request FROM cp_request_metrics"
        + where
    )
    fields = [
        "generation",
        "generation_failed",
        "generation_tokens",
        "evaluations",
        "eval_failed",
        "evaluator_tokens",
    ]
    sums = ",".join(
        f"CASE WHEN count({k})=count(*) THEN sum({k})::bigint END AS {k}" for k in fields
    )
    (metrics,) = await rows(
        """
      SELECT count(*) requests,
      count(*) FILTER(WHERE decision='ALLOW') allowed,
      count(*) FILTER(WHERE decision='MODIFY') modified,
      count(*) FILTER(WHERE decision='BLOCK') blocked,
      count(*) FILTER(WHERE decision='ESCALATE') escalated,
      count(*) FILTER(WHERE decision='ERROR') errors,
      count(*) FILTER(WHERE decision='UNKNOWN') unknown,
      count(*) FILTER(WHERE fault='timeout') timeouts,
      count(*) FILTER(WHERE fault='limited') limited,
      count(*) FILTER(WHERE fault IS NOT NULL) provider_errors,
      count(assessment_failed) assessed,count(*) FILTER(WHERE assessment_failed) assessment_failed,
      count(enforcement_failed) instrumented,count(*) FILTER(WHERE enforcement_failed) enforcement_failed,
      count(*) FILTER(WHERE signing) signing,count(*) FILTER(WHERE NOT signing) unsigned,
      percentile_disc(ARRAY[0.5,0.95,0.99]) WITHIN GROUP(ORDER BY latency_ms) handler,
      count(latency_ms) handler_n,
      percentile_disc(ARRAY[0.5,0.95,0.99]) WITHIN GROUP(ORDER BY provider_ms) provider,
      count(provider_ms) provider_n,
      percentile_disc(ARRAY[0.5,0.95,0.99]) WITHIN GROUP(ORDER BY governance_ms) governance,
      count(governance_ms) governance_n,
      """
        + sums
        + " FROM cp_request_metrics"
        + recent
    )
    values = dict(metrics)
    for key in ("handler", "provider", "governance"):
        n = values.pop(key + "_n")
        series = values[key]
        values[key] = {
            "samples": n,
            "p50": series[0] if n >= 2 else None,
            "p95": series[1] if n >= 20 else None,
            "p99": series[2] if n >= 100 else None,
        }
    trend = await rows(
        """WITH daily AS (
      SELECT created_at::date AS d,count(*) requests,
      count(*) FILTER(WHERE decision IN ('BLOCK','MODIFY','ESCALATE')) interventions
      FROM cp_request_metrics """
        + recent
        + """ GROUP BY 1)
      SELECT to_char(current_date-i,'YYYY-MM-DD') AS day,
      coalesce(requests,0) requests,coalesce(interventions,0) interventions
      FROM generate_series(CAST(:span AS integer),0,-1) i LEFT JOIN daily ON d=current_date-i ORDER BY i DESC"""
    )
    history = (
        await rows("""SELECT action,recorded::bigint FROM platform_lifecycle_events
         WHERE account_id=:uid AND workspace_id=:wid ORDER BY revision DESC LIMIT 10""")
        if cmd.workspace
        else []
    )
    linked = None if cmd.workspace else await db.scalar(text("SELECT linked FROM cp_ledger_health"))
    checks = (
        []
        if cmd.workspace
        else await rows("""SELECT extract(epoch from checked_at)::bigint checked,events,valid_chain,samples,matched
       FROM cp_integrity_checks ORDER BY checked_at DESC LIMIT 1""")
    )
    faults = None
    if not cmd.workspace:
        faults = await db.scalar(
            text(
                "SELECT coalesce(sum(total),0)::bigint FROM cp_failures WHERE hour>=current_date - CAST(:span AS integer)"
            ),
            scope,
        )
    return Snapshot(
        preledger=faults,
        integrity=dict(checks[0]) if checks else None,
        **info,
        **bindings,
        **pending,
        **values,
        account=cmd.account,
        workspace=cmd.workspace,
        history=list(map(dict, history)),
        trend=list(map(dict, trend)),
        linked=linked,
    )
