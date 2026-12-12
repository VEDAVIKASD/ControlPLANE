"""Sign verified workspace audit commitments with the deployment's Ed25519 key."""
import base64
import json
import os

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def _configured_key():
    encoded = os.getenv("CONTROLPLANE_RECEIPT_SIGNING_KEY")
    if not encoded:
        return None
    try:
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(encoded, validate=True))
    except ValueError:
        # Preserve the unsigned contract when the deployment cannot sign.
        # Never emit key material, generate a replacement or assert validity.
        return None


def sign_receipt(event):
    key = _configured_key()
    if key is None:
        return None
    claims = {"version": 1, "request_id": event.request_id, "workspace_id": event.tenant_id,
              "policy": event.policy_name, "decision": event.decision, "ledger_hash": event.hash}
    payload = json.dumps(claims, separators=(",", ":"), sort_keys=True).encode()
    return {"algorithm": "Ed25519", "payload": base64.b64encode(payload).decode(),
            "signature": base64.b64encode(key.sign(payload)).decode()}


def verification_key():
    """Only the public half of the configured key, for out-of-band pinning."""
    key = _configured_key()
    if key is None:
        return None
    return base64.b64encode(key.public_key().public_bytes_raw()).decode()
