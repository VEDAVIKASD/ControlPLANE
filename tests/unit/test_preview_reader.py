import hashlib
import json
import time

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from gateway.access import Principal, principal, tenant_scope


def test_temporary_reader_scope_and_expiry(monkeypatch):
    digest = hashlib.sha256(b"fixture").hexdigest()
    request = Request({"type": "http", "headers": [(b"authorization", b"Bearer fixture")]})
    entry = {"role": "reader", "tenant": "demo-customer_support", "expires_at": int(time.time()) + 60}
    monkeypatch.setenv("CONTROLPLANE_CREDENTIALS_JSON", "{}")
    monkeypatch.setenv("CONTROLPLANE_PREVIEW_READERS_JSON", json.dumps({digest: entry}))
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert principal(request) == Principal("demo-customer_support", "reader")
    for opts in [{"write": True}, {"requested": "demo-internal_copilot"}]:
        with pytest.raises(HTTPException) as exc:
            tenant_scope(request, **opts)
        assert exc.value.status_code == 403
    for env, change in [("production", {}), ("preview", {"expires_at": 0}), ("preview", {"role": "operator"})]:
        monkeypatch.setenv("VERCEL_ENV", env)
        monkeypatch.setenv("CONTROLPLANE_PREVIEW_READERS_JSON", json.dumps({digest: {**entry, **change}}))
        with pytest.raises(HTTPException) as exc:
            principal(request)
        assert exc.value.status_code == 401
