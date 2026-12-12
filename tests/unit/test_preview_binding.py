import pytest
from fastapi.testclient import TestClient

from gateway.preview import unbound_preview


@pytest.mark.parametrize(
    "binding",
    ["", "sqlite:///tmp", "postgresql://private-fixture@host:bad/db", "postgresql://host"],
)
def test_unbound_preview_without_demo_mode(monkeypatch, binding):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.delenv("CONTROLPLANE_DEMO_FIXTURE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://other/db")
    monkeypatch.setenv("CONTROLPLANE_DATABASE_URL", binding)
    for service, path in [
        ("console-api", "/api/platform/me"),
        ("controlplane-gateway", "/healthz"),
    ]:
        with TestClient(unbound_preview(service)) as client:
            response = client.get(path)
            assert response.status_code == 503
            assert response.json()["code"] == "preview_database_unconfigured"
            assert "private-fixture" not in response.text
            assert "no-store" in response.headers["cache-control"]


def test_explicit_preview_connection(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv(
        "CONTROLPLANE_DATABASE_URL", "postgresql://localhost:5432/test?sslmode=require"
    )
    assert unbound_preview("console-api") is None


@pytest.mark.parametrize("invalid", ["bad-format!", "YWJj"])
def test_invalid_signing_configuration_is_unavailable(monkeypatch, tmp_path, invalid):
    from console.backend.main import create_app
    from ledger.receipt import sign_receipt
    from tests.integration.test_gateway_roundtrip import _sqlite_engine

    monkeypatch.setenv("CONTROLPLANE_RECEIPT_SIGNING_KEY", invalid)
    with TestClient(create_app(engine=_sqlite_engine(tmp_path / "test.db"))) as client:
        response = client.get("/api/receipt-public-key")
        assert response.status_code == 503
        assert response.json() == {"detail": "Receipt signing unavailable."}
    assert sign_receipt(None) is None
