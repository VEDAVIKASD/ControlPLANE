"""Authentication response contracts for the shared service-credential path."""

import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from ledger.db import init_models
from tests.integration.test_console_backend import _console_client
from tests.integration.test_gateway_roundtrip import FakeProvider, _sqlite_engine

CONSOLE = [
    ("GET", "/api/console/access?tenant=customer_support", None),
    ("GET", "/api/policies", None),
    ("GET", "/api/tenants", None),
    ("GET", "/api/risk-appetite/customer_support", None),
    ("PUT", "/api/risk-appetite/customer_support", {"risk_appetite": 0.5}),
    ("GET", "/api/reviews", None),
    ("POST", "/api/reviews", {"request_id": "missing", "reviewer": "QA", "agree": True}),
    ("GET", "/api/human-agreement/customer_support", None),
    ("GET", "/api/recalibration/customer_support", None),
    ("GET", "/api/summary", None),
    ("GET", "/api/events", None),
    ("GET", "/api/events/missing", None),
    ("GET", "/api/events/missing/verification", None),
]
CHAT = {"messages": [{"role": "user", "content": "Hello"}]}
GATEWAY = [
    ("POST", "/v1/chat/completions", CHAT),
    ("POST", "/v1/demo/chat/completions", CHAT),
    ("POST", "/v1/preview/input-assessment", CHAT),
]


def assert_denied(response, status):
    assert response.status_code == status, response.request.url
    if status == 401:
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.json() == {"detail": "Authentication required."}
    else:
        assert response.json() == {"detail": "Authentication unavailable."}


@pytest.mark.parametrize(
    "authorization,registry,status",
    [
        (None, None, 401),
        (None, "invalid-json", 401),
        ("Basic example", None, 401),
        ("Bearer ", None, 401),
        ("Bearer two parts", None, 401),
        ("Bearer unknown", "{}", 401),
        ("Bearer example", None, 503),
        ("Bearer example", "invalid-json", 503),
    ],
)
def test_shared_auth_responses(tmp_path, monkeypatch, authorization, registry, status):
    path = tmp_path / "auth.db"
    provider = FakeProvider()
    app = create_app(provider=provider, engine=_sqlite_engine(path))
    with _console_client(path) as console, TestClient(app) as gateway:
        monkeypatch.setenv("VERCEL_ENV", "preview")
        monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
        monkeypatch.delenv("CONTROLPLANE_CREDENTIALS_JSON", raising=False)
        if registry is not None:
            monkeypatch.setenv("CONTROLPLANE_CREDENTIALS_JSON", registry)
        headers = {"Authorization": authorization} if authorization else {}
        for client, routes in ((console, CONSOLE), (gateway, GATEWAY)):
            for method, url, body in routes:
                assert_denied(client.request(method, url, json=body, headers=headers), status)
        assert provider.last_payload is None
        assert console.post("/api/demo/seed", headers=headers).status_code == 403

        # Only the explicitly enabled local seeder reaches the shared helper.
        monkeypatch.delenv("VERCEL_ENV")
        monkeypatch.setenv("CONTROLPLANE_DEMO_SEED", "1")
        assert_denied(console.post("/api/demo/seed", headers=headers), status)


def test_local_and_legacy_scope(tmp_path, monkeypatch):
    path = tmp_path / "auth.db"
    reader = {"Authorization": "Bearer fixture-reader"}
    digest = hashlib.sha256(b"fixture-reader").hexdigest()
    registry = {digest: {"tenant": "customer_support", "role": "reader"}}
    with _console_client(path) as console:
        console.portal.call(init_models, console.app.state.engine)
        assert console.get("/api/policies").status_code == 200
        monkeypatch.setenv("VERCEL_ENV", "preview")
        assert_denied(console.get("/api/events"), 401)
        monkeypatch.setenv("CONTROLPLANE_CREDENTIALS_JSON", json.dumps(registry))
        assert console.get("/api/policies", headers=reader).status_code == 200
        for suffix in ("", "/verification"):
            assert console.get("/api/events/missing" + suffix, headers=reader).status_code == 404
        assert console.get("/api/events?tenant=internal_copilot", headers=reader).status_code == 403
        assert (
            console.put(
                "/api/risk-appetite/customer_support", headers=reader, json={"risk_appetite": 0.5}
            ).status_code
            == 403
        )
        monkeypatch.setenv("CONTROLPLANE_CREDENTIALS_JSON", "{}")
        assert_denied(console.get("/api/events", headers=reader), 401)
