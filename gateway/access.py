"""Tenant-scoped service credentials. Store SHA-256 digests of random bearer tokens."""

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass

from fastapi import HTTPException, Request


def hosted():
    return os.getenv("VERCEL_ENV") in {"preview", "production"} or os.getenv("CONTROLPLANE_ENV") == "production" or os.getenv("RENDER") == "true"


@dataclass(frozen=True)
class Principal:
    tenant: str
    role: str


def principal(request: Request) -> Principal | None:
    registry = os.getenv("CONTROLPLANE_CREDENTIALS_JSON")
    if not registry and not hosted() and os.getenv("CONTROLPLANE_PLATFORM_ENABLED") != "1":
        return None
    # Only a presented service credential needs the registry.
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token or any(c.isspace() for c in token):
        raise HTTPException(401, "Authentication required.", headers={"WWW-Authenticate": "Bearer"})
    if not registry:
        raise HTTPException(503, "Authentication unavailable.")
    try:
        digest = hashlib.sha256(token.encode()).hexdigest()
        entry = json.loads(registry).get(digest)
        if entry is None and os.getenv("VERCEL_ENV") == "preview":
            readers = json.loads(os.getenv("CONTROLPLANE_PREVIEW_READERS_JSON") or "{}")
            candidate = readers.get(digest)
            if (candidate and candidate.get("role") == "reader"
                    and type(candidate.get("expires_at")) is int and time.time() < candidate["expires_at"]):
                entry = candidate
        if entry and entry["role"] in {"reader", "operator", "gateway", "playground"} and isinstance(entry["tenant"], str) and entry["tenant"]:
            # Static principals cannot carry workspace authority across lifecycle changes.
            if os.getenv("CONTROLPLANE_PLATFORM_ENABLED") == "1" and re.fullmatch(
                r"[a-fA-F0-9-]{36}", entry["tenant"]
            ):
                raise HTTPException(403, "Workspace authorization required")
            return Principal(entry["tenant"], entry["role"])
    except (AttributeError, KeyError, TypeError, ValueError):
        raise HTTPException(503, "Authentication unavailable.") from None
    raise HTTPException(401, "Authentication required.", headers={"WWW-Authenticate": "Bearer"})


def tenant_scope(request: Request, requested: str | None = None, *, write=False):
    identity = principal(request)
    if identity is None:
        return requested
    if identity.role == "playground" and (not identity.tenant.startswith("demo-") or request.scope["route"].path != "/api/events/{request_id}/verification"):
        raise HTTPException(403, "Playground credentials can only verify a receipt")
    if write and identity.role != "operator":
        raise HTTPException(403, "Operator credential required")
    if identity.role == "gateway" or (requested and requested != identity.tenant):
        raise HTTPException(403, "Tenant access denied")
    return identity.tenant
