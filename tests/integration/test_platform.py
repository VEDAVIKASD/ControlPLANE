"""Exercise browser identities and API keys across the real gateway and console."""
import json
import os
import secrets
import time
from unittest.mock import patch

import httpx
from gateway.platform_access import digest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from console.backend.main import create_app as console_app
from gateway.main import create_app as gateway_app
from gateway.providers.gemini import MODEL, GeminiProvider
from tests.integration.test_gateway_roundtrip import _sqlite_engine

CSRF = {"X-ControlPlane-CSRF": "1"}
PASSWORD = "example-only-strong-password"
BODY = {"messages": [{"role": "user", "content": "What is an AI governance gateway?"}]}


def provision(browser, email, name, **fields):
    token = "cp_staff_" + secrets.token_urlsafe(32)
    registry = {digest(token): {"actor": "qa", "expires_at": int(time.time()) + 60}}
    with patch.dict(os.environ, {"CONTROLPLANE_PROVISIONERS": json.dumps(registry)}):
        response = browser.post("/api/platform/provision",
            headers={**CSRF, "Authorization": f"Bearer {token}"},
            json={"email": email, "workspace": name, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def onboard(browser, email, name):
    record = provision(browser, email, name)
    data = {"email": email, "password": PASSWORD, "activation_code": record["activation_code"]}
    response = browser.post("/api/platform/activate", headers=CSRF, json=data)
    assert response.status_code == 200
    recovery = response.json()["recovery_code"]
    assert browser.post("/api/platform/login", headers=CSRF,
                        json={"email": email, "password": PASSWORD}).status_code == 200
    return record["workspace_id"], recovery


def test_workspace_onboarding_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    monkeypatch.setenv("CONTROLPLANE_PROVIDER_ENCRYPTION_KEY", Fernet.generate_key().decode())
    calls = []

    async def post(url, headers, body, timeout):
        calls.append(headers["x-goog-api-key"])
        return httpx.Response(200, json={"status": "completed", "model": MODEL, "steps": [
            {"type": "model_output", "content": [{"type": "text", "text": "A gateway applies policy."}]}
        ]})

    monkeypatch.setattr("gateway.providers.gemini.post_completion", post)
    path = tmp_path / "platform.db"
    gateway = gateway_app(provider=GeminiProvider(), engine=_sqlite_engine(path), run_migrations=True)
    console = console_app(engine=_sqlite_engine(path))
    with TestClient(gateway) as inference, TestClient(console) as owner, TestClient(console) as outsider:
        a, recovery = onboard(owner, "owner@example.test", "North")
        b, _ = onboard(outsider, "other@example.test", "South")
        a_header = {"X-ControlPlane-Workspace": a}
        b_header = {"X-ControlPlane-Workspace": b}
        ep = f"/api/platform/workspaces/{a}"
        assert owner.post(f"{ep}/keys", json={"name": "missing CSRF", "scope": "inference"}).status_code == 403
        credential = "AQ." + secrets.token_urlsafe(180)
        with patch.dict(os.environ, {"CONTROLPLANE_PROVIDER_ENCRYPTION_KEY": "invalid"}):
            unavailable = owner.put(f"{ep}/provider", headers=CSRF,
                                    json={"api_key": "AQ." + "a" * 40})
            assert unavailable.status_code == 503
        assert not owner.get(f"{ep}/settings").json()["credential_configured"]
        for sample in ("fixture-provider-key-12345", "AQ." + "a" * 40):
            assert owner.put(f"{ep}/provider", headers=CSRF,
                             json={"api_key": sample}).status_code == 200
        saved = owner.put(f"{ep}/provider", headers=CSRF,
                          json={"api_key": f"  {credential}\n"})
        assert saved.status_code == 200 and saved.json() == {"credential_configured": True}
        settings = owner.get(f"{ep}/settings")
        assert settings.json()["credential_configured"] and credential not in settings.text
        for invalid in (" ", "too-short", credential + " space", credential + "\r\nheader",
                        "AQ." + "a" * 2046):
            rejected = owner.put(f"{ep}/provider", headers=CSRF, json={"api_key": invalid})
            assert rejected.status_code == 400 and credential not in rejected.text
        assert outsider.put(f"{ep}/provider", headers=CSRF,
                            json={"api_key": credential}).status_code == 403
        assert owner.put(f"{ep}/policy", headers=CSRF, json={"policy": "regulated_agent"}).status_code == 200
        assert outsider.get(f"{ep}/settings").status_code == 403
        assert outsider.get("/api/events", headers=a_header).status_code == 403
        assert outsider.get("/api/events", headers=b_header, params={"tenant": a}).status_code == 403
        assert owner.get("/api/events").status_code in {401, 503}
        key = owner.post(f"{ep}/keys", headers=CSRF, json={"name": "Application", "scope": "inference"}).json()
        audit = owner.post(f"{ep}/keys", headers=CSRF, json={"name": "Audit", "scope": "audit:read"}).json()
        bearer = {"Authorization": f"Bearer {key['key']}"}
        audit_bearer = {"Authorization": f"Bearer {audit['key']}"}
        assert key["key"] not in owner.get(f"{ep}/keys").text
        assert inference.post("/v1/chat/completions", json=BODY, headers=audit_bearer).status_code == 401
        assert inference.post("/v1/chat/completions", json=BODY, headers={
            **bearer, "X-ControlPlane-Tenant": b,
        }).status_code == 403
        result = inference.post("/v1/chat/completions", json=BODY, headers=bearer)
        assert result.status_code == 200, result.text
        assert calls == [credential]
        item = result.json()["controlplane"]
        assert item["tenant_id"] == a and item["provider"] == "google_gemini"
        event = f"/api/events/{item['request_id']}"
        assert owner.get(event, headers=a_header).status_code == 200
        import sqlite3
        with sqlite3.connect(path) as db:
            assert db.execute("SELECT policy_name FROM audit_events WHERE request_id = ? AND kind = 'request'",
                              (item["request_id"],)).fetchone() == ("regulated_agent",)
        assert owner.get(event + "/verification", headers=a_header).json()["chain"] == "verified"
        assert owner.get(event, headers=audit_bearer).status_code == 200
        assert owner.get(event, headers=bearer).status_code == 401
        assert outsider.get(event, headers=b_header).status_code == 404
        assert outsider.get(event + "/verification", headers=b_header).status_code == 404
        assert outsider.get("/api/events", headers=b_header).json() == []
        invite = owner.post(f"{ep}/invitations", headers=CSRF, json={"role": "viewer"}).json()
        assert outsider.post("/api/platform/invitations/redeem", headers=CSRF,
                             json={"code": invite["invitation_code"]}).status_code == 200
        assert outsider.post("/api/platform/invitations/redeem", headers=CSRF,
                             json={"code": invite["invitation_code"]}).status_code == 404
        assert outsider.get(event, headers=a_header).status_code == 200
        assert outsider.post(f"{ep}/keys", headers=CSRF,
                             json={"name": "no", "scope": "inference"}).status_code == 403
        assert outsider.put(f"{ep}/policy", headers=CSRF, json={"policy": "customer_support"}).status_code == 403
        rotated = owner.post(f"{ep}/keys/{key['id']}/rotate", headers=CSRF).json()
        assert inference.post("/v1/chat/completions", json=BODY, headers=bearer).status_code == 401
        assert owner.post(f"{ep}/keys/{rotated['id']}/revoke", headers=CSRF).status_code == 200
        assert inference.post("/v1/chat/completions", json=BODY, headers={
            "Authorization": f"Bearer {rotated['key']}"
        }).status_code == 401
        data = {"email": "owner@example.test", "password": "a-new-secure-password", "recovery_code": recovery}
        assert owner.post("/api/platform/recover", headers=CSRF, json=data).status_code == 200
        assert owner.get("/api/platform/me").status_code == 401
        assert outsider.post("/api/platform/recover", headers=CSRF, json=data).status_code == 401
        assert owner.get(event, headers=audit_bearer).status_code == 401
        assert outsider.post("/api/platform/logout", headers=CSRF).status_code == 204
        assert outsider.get("/api/platform/me").status_code == 401


def test_shared_provider_requires_explicit_workspace(monkeypatch):
    from gateway.platform_access import shared_inference_allowed

    monkeypatch.setenv("CONTROLPLANE_PLATFORM_SHARED_INFERENCE", "1")
    monkeypatch.delenv("CONTROLPLANE_SHARED_WORKSPACES", raising=False)
    assert not shared_inference_allowed("first")
    monkeypatch.setenv("CONTROLPLANE_SHARED_WORKSPACES", "first, second")
    assert shared_inference_allowed("first") and shared_inference_allowed("second")
    assert not shared_inference_allowed("other")
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_SHARED_INFERENCE", "0")
    assert not shared_inference_allowed("first")


def test_signed_receipt_binds_tenant_and_ledger_hash(monkeypatch):
    import base64
    import json
    from types import SimpleNamespace
    import pytest
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from ledger.receipt import sign_receipt

    key = Ed25519PrivateKey.generate()
    monkeypatch.setenv("CONTROLPLANE_RECEIPT_SIGNING_KEY", base64.b64encode(key.private_bytes_raw()).decode())
    event = SimpleNamespace(request_id="request", tenant_id="tenant", policy_name="policy", decision="ALLOW", hash="abc")
    receipt = sign_receipt(event)
    payload = base64.b64decode(receipt["payload"])
    sig = base64.b64decode(receipt["signature"])
    key.public_key().verify(sig, payload)
    assert json.loads(payload)["ledger_hash"] == event.hash
    with pytest.raises(InvalidSignature):
        key.public_key().verify(sig, payload.replace(b"tenant", b"other"))


def test_private_activation(tmp_path, monkeypatch):
    import sqlite3

    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    path = tmp_path / "private.db"
    with TestClient(gateway_app(engine=_sqlite_engine(path), run_migrations=True)), TestClient(
        console_app(engine=_sqlite_engine(path))
    ) as browser:
        email = "qa@example.test"
        login = {"email": email, "password": PASSWORD}
        assert browser.post("/api/platform/register", headers=CSRF, json=login).status_code == 403
        assert browser.post("/api/platform/provision", headers=CSRF,
                            json={"email": email, "workspace": "QA"}).status_code == 403
        code = secrets.token_urlsafe(32)
        record = provision(browser, email, "QA", activation_digest=digest(code))
        assert "activation_code" not in record
        assert browser.post("/api/platform/login", headers=CSRF, json=login).status_code == 401
        data = {**login, "activation_code": code}
        url = "/api/platform/activate"
        assert browser.post(url, headers=CSRF, json={**data, "email": "other@example.test"}).status_code == 401
        assert browser.post(url, headers=CSRF, json=data).status_code == 200
        assert browser.post(url, headers=CSRF, json=data).status_code == 401
        old = provision(browser, "old@example.test", "Expired")
        with sqlite3.connect(path) as db:
            db.execute("UPDATE platform_activations SET expires_at=0")
            actions = db.execute("SELECT kind,action FROM audit_events ORDER BY id").fetchall()
            assert [row[0] for row in actions] == ["provision", "activation", "provision"]
            assert all(secret not in str(actions) for secret in [code, email, PASSWORD, digest(code)])
        assert browser.post(url, headers=CSRF, json={**login, "email": "old@example.test",
                            "activation_code": old["activation_code"]}).status_code == 401
