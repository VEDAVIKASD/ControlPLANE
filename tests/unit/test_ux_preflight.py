import ssl
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.engine import URL

from gateway import preview_preflight as guard


def test_preview_scope(monkeypatch):
    url = URL.create("postgresql", database=guard.DATABASE)
    monkeypatch.setenv("VERCEL_GIT_COMMIT_REF", guard.BRANCH)
    monkeypatch.setenv("VERCEL_ENV", "production")
    assert not guard.applies(url)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert guard.applies(url)
    monkeypatch.delenv("VERCEL_GIT_COMMIT_REF")
    assert guard.applies(url)
    assert not guard.applies(url.set(database="other"))


@pytest.mark.parametrize(
    "defect", ["no_certificate", "plaintext", "mismatch", "unchecked", "untrusted", None]
)
def test_transport(defect):
    driver = MagicMock()
    tls = driver._transport.get_extra_info.return_value
    tls.context.verify_mode = ssl.CERT_NONE if defect == "untrusted" else ssl.CERT_REQUIRED
    tls.context.check_hostname = defect != "unchecked"
    tls.server_hostname = "wrong" if defect == "mismatch" else "fixture"
    tls.getpeercert.return_value = {} if defect == "no_certificate" else {"subject": "fixture"}
    if defect == "plaintext":
        driver._transport.get_extra_info.return_value = None
    assert guard.verified_tls(driver, "fixture") is (defect is None)


@pytest.mark.parametrize(
    "defect", ["shared", "role", "database", "grants", "driver", "weak_ssl", None]
)
async def test_startup_guard(monkeypatch, defect):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("VERCEL_GIT_COMMIT_REF", guard.BRANCH)
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_SHARED_INFERENCE", "1" if defect == "shared" else "0")
    monkeypatch.setattr(guard, "provider_fernet", lambda: None)
    monkeypatch.setattr(guard, "verified_tls", lambda *_: True)
    engine = MagicMock()
    engine.url = URL.create(
        "postgresql",
        database="other" if defect == "database" else guard.DATABASE,
        username="other" if defect == "role" else guard.ROLE,
        query={"ssl": "require" if defect == "weak_ssl" else "verify-full"},
    )
    conn = engine.connect.return_value.__aenter__.return_value
    conn.get_raw_connection = AsyncMock(return_value=SimpleNamespace(driver_connection=None))
    conn.scalar = AsyncMock(return_value=defect != "grants")
    if defect == "driver":
        conn.scalar.side_effect = ValueError("sensitive diagnostic fixture")
    if defect:
        with pytest.raises(RuntimeError, match="UX Preview preflight failed") as failure:
            await guard.check_preview(engine)
        assert "sensitive" not in str(failure.value)
    else:
        await guard.check_preview(engine)
        conn.scalar.assert_awaited_once()
