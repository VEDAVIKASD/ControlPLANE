"""Out-of-band private operator. Only the SHA-256 digest crosses the handoff."""

import argparse
import asyncio
import getpass

from . import core, preflight


async def execute(args):
    bootstrap = args.command == "bootstrap"
    if (
        preflight.QA_ONLY
        and args.email.lower() != preflight.QA_ADMIN
        and (bootstrap or args.email.lower() not in core.QA)
    ):
        raise ValueError("Synthetic accounts only")
    if not args.confirm or (not bootstrap and not args.identity_verified):
        raise ValueError("Confirmation required")
    reason = core.Change(
        confirm=True,
        reason="approved_hire" if bootstrap else "verified_recovery",
        reference=args.reference,
    )
    db = await core.connect(operator=True)
    try:
        async with core.transaction(db):
            preflight.require(
                await db.fetchval(
                    "SELECT current_database()=$1 AND current_user=$2 AND session_user=$2",
                    preflight.DATABASE,
                    preflight.OPERATOR,
                )
            )
            await core.provision(
                db,
                args.email.lower(),
                core.ADMIN,
                preflight.OPERATOR,
                reason.justification(),
                bootstrap=bootstrap,
                recover=not bootstrap,
                ticket_digest=args.digest,
            )
    finally:
        await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["bootstrap", "recover"])
    parser.add_argument("email")
    parser.add_argument("reference")
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--identity-verified", action="store_true")
    args = parser.parse_args()
    try:
        args.digest = getpass.getpass("Browser-generated digest only: ")
        asyncio.run(execute(args))
    except Exception:  # noqa: BLE001 - no connection details
        raise SystemExit(
            "Provisioning failed. Check the operator, digest and account state."
        ) from None
    print("Digest registered. Complete activation within 15 minutes.")
