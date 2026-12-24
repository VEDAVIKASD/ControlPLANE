"""Offline verifier. Store signed checkpoints externally under independent custody."""

import base64
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from sqlalchemy import select, text

from ledger.audit import GENESIS_HASH, verify_chain
from ledger.models import AuditEvent
from ledger.receipt import kid, verifies


def canonical(claim):
    return json.dumps(claim, sort_keys=True, separators=(",", ":")).encode()


def sign(claim, key):
    return {
        "claim": claim,
        "kid": kid(key.public_key()),
        "signature": base64.b64encode(key.sign(canonical(claim))).decode(),
    }


def authenticate(anchor, pins, stream):
    try:
        claim = anchor["claim"]
        key = pins[anchor["kid"]]
        if (
            kid(key) != anchor["kid"]
            or claim["stream"] != stream
            or claim["version"] != "cp-anchor-1"
            or claim["count"] < 1
        ):
            raise ValueError("Wrong anchor")
        key.verify(base64.b64decode(anchor["signature"], validate=True), canonical(claim))
        return claim
    except (InvalidSignature, KeyError, TypeError) as exc:
        raise ValueError("Invalid checkpoint") from exc


async def measure(sessions, stream, *, anchor=None, anchors=None, receipts=None, archive_start=1):
    """Verify every immutable event in bounded pages under one consistent snapshot."""
    if not stream or archive_start < 1:
        raise ValueError("Invalid stream")
    prior = authenticate(anchor, anchors, stream) if anchor is not None else None
    last = count = 0
    previous = GENESIS_HASH
    sequence = hashlib.sha256()
    async with sessions.begin() as db:
        if db.get_bind().dialect.name == "postgresql":
            await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
            await db.execute(text("SET LOCAL statement_timeout='8s'"))
        while True:
            page = (
                await db.scalars(
                    select(AuditEvent)
                    .where(AuditEvent.id > last)
                    .order_by(AuditEvent.id)
                    .limit(256)
                )
            ).all()
            if not page:
                break
            if not verify_chain(page, previous):
                raise ValueError("Broken event chain")
            saved = {}
            if receipts is not None:
                saved = dict(
                    (
                        await db.execute(
                            text(
                                "SELECT event_id,receipt FROM cp_signed_receipts WHERE event_id>:lo AND event_id<=:hi"
                            ),
                            {"lo": last, "hi": page[-1].id},
                        )
                    ).all()
                )
            for event in page:
                last = event.id
                previous = event.hash
                count += 1
                # Legacy chain hashes omit row IDs and timestamps. Commit both here.
                sequence.update(canonical([last, event.created_at.isoformat(), previous]))
                if (
                    receipts is not None
                    and event.kind == "request"
                    and last >= archive_start
                    and (last not in saved or not verifies(saved[last], event, receipts))
                ):
                    raise ValueError("Missing or invalid archived signature")
                if (
                    prior
                    and count == prior["count"]
                    and (
                        prior["head"] != previous
                        or prior["sequence"] != sequence.hexdigest()
                        or prior["last"] != last
                    )
                ):
                    raise ValueError("Checkpoint mismatch")
    if not count or (prior and count < prior["count"]):
        raise ValueError("Empty or truncated ledger")
    return {
        "version": "cp-anchor-1",
        "stream": stream,
        "count": count,
        "head": previous,
        "last": last,
        "sequence": sequence.hexdigest(),
    }
