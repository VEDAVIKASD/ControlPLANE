"""Keep v1 signed bytes stable. A key identifier is a lookup hint, never a trust root."""

import base64
import hashlib
import json
import os

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from sqlalchemy import text


def _configured_key():
    encoded = os.getenv("CONTROLPLANE_RECEIPT_SIGNING_KEY")
    if not encoded:
        return None
    try:
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(encoded, validate=True))
    except ValueError:
        return None


def kid(key):
    return hashlib.sha256(key.public_bytes_raw()).hexdigest()


def pinset(encoded):
    if not isinstance(encoded, list) or not 1 <= len(encoded) <= 16:
        raise ValueError("Invalid key set")
    keys = [Ed25519PublicKey.from_public_bytes(base64.b64decode(s, validate=True)) for s in encoded]
    return {kid(k): k for k in keys}


def public_keys():
    keys = (
        pinset(json.loads(os.environ["CP_RECEIPT_HISTORY"]))
        if "CP_RECEIPT_HISTORY" in os.environ
        else {}
    )
    active = _configured_key()
    if active:
        keys[kid(active.public_key())] = active.public_key()
    if len(keys) > 16:
        raise ValueError("Too many active pins")
    return {i: base64.b64encode(k.public_bytes_raw()).decode() for i, k in keys.items()}


def payload(event):
    claims = {
        "version": 1,
        "request_id": event.request_id,
        "workspace_id": event.tenant_id,
        "policy": event.policy_name,
        "decision": event.decision,
        "ledger_hash": event.hash,
    }
    return json.dumps(claims, separators=(",", ":"), sort_keys=True).encode()


def sign_receipt(event):
    key = _configured_key()
    if key is None:
        return None
    raw = payload(event)
    return {
        "algorithm": "Ed25519",
        "kid": kid(key.public_key()),
        "payload": base64.b64encode(raw).decode(),
        "signature": base64.b64encode(key.sign(raw)).decode(),
    }


def verifies(receipt, event, pins):
    try:
        if receipt["algorithm"] != "Ed25519" or base64.b64decode(
            receipt["payload"], validate=True
        ) != payload(event):
            return False
        signature = base64.b64decode(receipt["signature"], validate=True)
        for key in pins.values():
            if "kid" in receipt and receipt["kid"] != kid(key):
                continue
            try:
                key.verify(signature, payload(event))
                return True
            except InvalidSignature:
                pass
    except (TypeError, ValueError, KeyError):
        pass
    return False


async def archive(db, event):
    signed = sign_receipt(event)
    if not signed:
        from fastapi import HTTPException

        raise HTTPException(503, "Receipt signing unavailable")
    await db.execute(
        text("INSERT INTO cp_signed_receipts(event_id,receipt) VALUES(:i,CAST(:r AS jsonb))"),
        {"i": event.id, "r": json.dumps(signed)},
    )


def verification_key():
    key = _configured_key()
    return base64.b64encode(key.public_key().public_bytes_raw()).decode() if key else None


async def original_proof(session, event):
    """Only pre-cutover requests may receive a fresh retrospective signature."""
    if session.get_bind().dialect.name != "postgresql":
        return sign_receipt(event)
    legacy = await session.scalar(
        text("SELECT legacy_through FROM cp_receipt_cutover WHERE singleton")
    )
    if legacy is None:
        raise ValueError("Receipt boundary unavailable")
    if event.id <= legacy:
        return sign_receipt(event)
    stored = await session.scalar(
        text("SELECT receipt FROM cp_signed_receipts WHERE event_id=:i"), {"i": event.id}
    )
    if not isinstance(stored, dict) or not verifies(
        stored, event, pinset(list(public_keys().values()))
    ):
        raise ValueError("Invalid archived proof")
    return {k: stored[k] for k in ("payload", "signature", "algorithm", "kid")}
