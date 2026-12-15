"""Customer-side check of a bounded ledger and independently supplied receipt samples.

Call with an isolated verifier session, independently pinned public key and saved
receipts. Never mount on either HTTP service. No receipt material leaves this job.
"""

import base64
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy import select, text

from ledger.audit import verify_chain
from ledger.models import AuditEvent
from ledger.receipt import kid


def matches(key, receipt, expected):
    try:
        if receipt["algorithm"] != "Ed25519" or receipt.get("kid", kid(key)) != kid(key):
            return False
        payload = base64.b64decode(receipt["payload"], validate=True)
        key.verify(base64.b64decode(receipt["signature"], validate=True), payload)
        return payload in expected
    except (KeyError, ValueError, TypeError, InvalidSignature):
        return False


async def check(sessions, key: Ed25519PublicKey, receipts: list[dict]):
    if not 1 <= len(receipts) <= 100:
        raise ValueError("Supply 1–100 captured receipts")
    async with sessions.begin() as db:
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        await db.execute(text("SET LOCAL statement_timeout = '5s'"))
        events = (await db.scalars(select(AuditEvent).order_by(AuditEvent.id).limit(10001))).all()
        if not events or len(events) > 10000:
            raise ValueError("Requires 1–10000 ledger events")
        expected = {
            json.dumps(
                {
                    "version": 1,
                    "request_id": e.request_id,
                    "workspace_id": e.tenant_id,
                    "policy": e.policy_name,
                    "decision": e.decision,
                    "ledger_hash": e.hash,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            for e in events
            if e.kind == "request"
        }
        results = {
            "events": len(events),
            "valid_chain": verify_chain(events),
            "samples": len(receipts),
            "matched": sum(matches(key, r, expected) for r in receipts),
        }
        await db.execute(
            text("""INSERT INTO cp_integrity_checks(events,valid_chain,samples,matched)
               VALUES (:events,:valid_chain,:samples,:matched)"""),
            results,
        )
        return results
