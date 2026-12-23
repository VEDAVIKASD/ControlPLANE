"""Destination-bound signed command client. No database or browser credentials cross this socket."""

import asyncio
import base64
import os
import re
import ssl
import time
from uuid import uuid4

import certifi
import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from console.lifecycle_contract import (
    PATH,
    SERVICE,
    STAFF,
    Directory,
    Envelope,
    Monitor,
    Page,
    Result,
    Snapshot,
    preview,
    signing_input,
)


def transport():
    if "VERCEL" in os.environ or "VERCEL_ENV" in os.environ:
        preview(STAFF)
        if (
            os.getenv("OPS_LIFECYCLE_ORIGIN") != SERVICE
            or any(
                k in os.environ
                for k in ("OPS_LIFECYCLE_CA", "OPS_LIFECYCLE_PORT", "OPS_OPERATOR_URL")
            )
            or any(k.startswith("LIFECYCLE_") for k in os.environ)
        ):
            raise RuntimeError("Invalid lifecycle configuration")
        return SERVICE, ssl.create_default_context(cafile=certifi.where())
    if "OPS_LIFECYCLE_ORIGIN" in os.environ:
        raise RuntimeError("Preview required")
    port = int(os.environ["OPS_LIFECYCLE_PORT"])
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid local port")
    return f"https://127.0.0.1:{port}", ssl.create_default_context(
        cafile=os.environ["OPS_LIFECYCLE_CA"]
    )


def signer():
    seed = bytes.fromhex(os.environ["OPS_LIFECYCLE_SIGNING_KEY"])
    if seed == base64.urlsafe_b64decode(os.environ["OPS_MFA_KEY"]):
        raise ValueError("Independent service identity required")
    if len(set(seed)) < 16:
        raise ValueError("Invalid signing seed")
    return Ed25519PrivateKey.from_private_bytes(seed)


async def send(user, command, tokens=()):
    origin, context = transport()
    key = signer()
    envelope = Envelope(
        audience="cp.customer.lifecycle.v1",
        issued=int(time.time()),
        nonce=uuid4(),
        actor=user["id"],
        role=user["role"],
        command=command,
    )
    raw = envelope.model_dump_json().encode()
    headers = {"x-cp-signature": base64.b64encode(key.sign(signing_input(origin, raw))).decode()}
    if origin == SERVICE:
        if len(tokens) != 1 or not re.fullmatch(
            r"[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+){2}", tokens[0]
        ):
            raise ValueError("Missing workload identity")
        headers["x-vercel-trusted-oidc-idp-token"] = tokens[0]
    async with (
        asyncio.timeout(5),
        httpx.AsyncClient(
            verify=context, trust_env=False, timeout=4, follow_redirects=False
        ) as client,
    ):
        response = await client.post(origin + PATH, content=raw, headers=headers)
    if response.status_code == 409 and response.json() == {"detail": "Command unavailable."}:
        return None
    response.raise_for_status()
    if isinstance(command, Monitor):
        result = Snapshot.model_validate_json(response.content)
        if (result.workspace, result.account) != (command.workspace, command.account) or abs(
            time.time() - result.as_of
        ) > 60:
            raise ValueError("Uncorrelated or stale monitoring response")
        return result
    if isinstance(command, Directory):
        return Page.model_validate_json(response.content)
    result = Result.model_validate_json(response.content)
    if result.operation != command.operation or (
        command.account and result.account != command.account
    ):
        raise ValueError("Uncorrelated response")
    return result


async def health():
    """Optional local gateway liveness check. Only return an enum."""
    if "OPS_GATEWAY_PORT" not in os.environ or "VERCEL" in os.environ or "VERCEL_ENV" in os.environ:
        return "unavailable"
    try:
        port = int(os.environ["OPS_GATEWAY_PORT"])
        if not 1024 <= port <= 65535:
            return "unavailable"
        context = ssl.create_default_context(cafile=os.environ["OPS_LIFECYCLE_CA"])
        async with (
            asyncio.timeout(2),
            httpx.AsyncClient(verify=context, trust_env=False, timeout=1.5) as client,
        ):
            r = await client.get(f"https://127.0.0.1:{port}/healthz")
            if (
                r.status_code == 200
                and r.json().get("service") == "controlplane-gateway"
                and r.json().get("status") == "ok"
            ):
                return "responding"
    except Exception:  # noqa: BLE001 - sanitize probe errors
        return "probe failed"
    return "probe failed"
