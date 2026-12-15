"""Owner-scheduled bounded cleanup. No audit, membership or credential deletion."""

from sqlalchemy import text


async def prune(sessions, days=35):
    if type(days) is not int or not 32 <= days <= 365:
        raise ValueError("Retention must cover the maximum monitoring window")
    async with sessions.begin() as db:
        await db.execute(text("SET LOCAL statement_timeout='5s'"))
        await db.execute(text("SELECT pg_advisory_xact_lock(515553)"))
        counts = {}
        for table, col in [
            ("cp_admissions", "started"),
            ("cp_failures", "hour"),
            ("cp_integrity_checks", "checked_at"),
        ]:
            result = await db.execute(
                text(f"""DELETE FROM {table} WHERE ctid IN (
                SELECT ctid FROM {table} WHERE {col}<now()-make_interval(days=>:days)
                ORDER BY {col} LIMIT 1000)"""),
                {"days": days},
            )
            counts[table] = result.rowcount
        return counts
