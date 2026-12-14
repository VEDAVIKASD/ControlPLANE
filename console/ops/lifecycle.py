"""Local-only signed command client. No database or browser credentials cross this socket."""

import asyncio
import base64
import os
import ssl
import time
from uuid import uuid4

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from console.lifecycle_contract import PATH, Directory, Envelope, Page, Result


async def send(user, command):
    if "VERCEL" in os.environ or "VERCEL_ENV" in os.environ:
        raise RuntimeError("Local only")
    seed = bytes.fromhex(os.environ["OPS_LIFECYCLE_SIGNING_KEY"])
    if seed == base64.urlsafe_b64decode(os.environ["OPS_MFA_KEY"]):
        raise ValueError("Independent service identity required")
    key = Ed25519PrivateKey.from_private_bytes(seed)
    envelope = Envelope(
        audience="cp.customer.lifecycle.v1",
        issued=int(time.time()),
        nonce=uuid4(),
        actor=user["id"],
        role=user["role"],
        command=command,
    )
    raw = envelope.model_dump_json().encode()
    headers = {"x-cp-signature": base64.b64encode(key.sign(raw)).decode()}
    port = int(os.environ["OPS_LIFECYCLE_PORT"])
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid local port")
    context = ssl.create_default_context(cafile=os.environ["OPS_LIFECYCLE_CA"])
    async with (
        asyncio.timeout(5),
        httpx.AsyncClient(verify=context, trust_env=False, timeout=4) as client,
    ):
        response = await client.post(
            f"https://127.0.0.1:{port}" + PATH, content=raw, headers=headers
        )
    if response.status_code == 409:
        return None
    response.raise_for_status()
    if isinstance(command, Directory):
        return Page.model_validate_json(response.content)
    result = Result.model_validate_json(response.content)
    if result.operation != command.operation or (
        command.account and result.account != command.account
    ):
        raise ValueError("Uncorrelated response")
    return result
