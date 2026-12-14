"""Private, database-operator-only bootstrap and identity-verified reset."""

import argparse
import asyncio
import os
from pathlib import Path

from . import core


async def execute(args):
    bootstrap = args.command == "bootstrap"
    if not args.confirm or (not bootstrap and not args.identity_verified):
        raise ValueError("Confirmation required")
    reason = core.Change(
        confirm=True,
        reason="approved_hire" if bootstrap else "verified_recovery",
        reference=args.reference,
    )
    db = await core.connect()
    try:
        # Exclusive private file. Never print credentials, including on failure.
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w") as out:
                async with core.transaction(db):
                    token = await core.provision(
                        db,
                        args.email.lower(),
                        core.ADMIN,
                        await db.fetchval("SELECT session_user"),
                        reason.justification(),
                        bootstrap=bootstrap,
                        recover=not bootstrap,
                    )
                    out.write(token + "\n")
                    out.flush()
                    os.fsync(out.fileno())
        except BaseException:
            args.output.unlink(missing_ok=True)
            raise
    finally:
        await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["bootstrap", "recover"])
    parser.add_argument("email")
    parser.add_argument("reference")
    parser.add_argument("output", type=Path)
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--identity-verified", action="store_true")
    try:
        asyncio.run(execute(parser.parse_args()))
    except Exception:  # noqa: BLE001 - never emit database or enrollment details
        raise SystemExit(
            "Operation failed. Check configuration, account state and private output path."
        ) from None
