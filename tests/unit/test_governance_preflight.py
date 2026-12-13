import base64
import hashlib
import socket
import ssl
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy.engine import URL

from gateway import governance_preflight as target
from gateway import preview_preflight as guard
from ledger.db import get_engine


@pytest.fixture
def preview(monkeypatch):
    key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(
        target, "SIGNING_SHA256", hashlib.sha256(key.public_key().public_bytes_raw()).hexdigest()
    )
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("VERCEL_GIT_COMMIT_REF", target.BRANCH)
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_SHARED_INFERENCE", "0")
    monkeypatch.setenv("CONTROLPLANE_PROVIDER_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv(
        "CONTROLPLANE_RECEIPT_SIGNING_KEY", base64.b64encode(key.private_bytes_raw()).decode()
    )
    engine = MagicMock()
    engine.url = URL.create(
        "postgresql+asyncpg",
        host=target.HOST,
        database=target.DATABASE,
        username=target.ROLE,
        query={"ssl": "verify-full"},
    )
    tls = MagicMock()
    tls.context = ssl.create_default_context()
    tls.server_hostname = target.HOST
    driver = MagicMock()
    driver._transport.get_extra_info.return_value = tls
    conn = engine.connect.return_value.__aenter__.return_value
    conn.get_raw_connection = AsyncMock(return_value=SimpleNamespace(driver_connection=driver))
    conn.scalar = AsyncMock(return_value=True)
    return engine, conn, tls


def test_system_trust_store(preview, monkeypatch):
    engine, _, _ = preview
    factory = MagicMock()
    monkeypatch.setattr("ledger.db.create_async_engine", factory)
    get_engine(str(engine.url).replace("ssl=", "sslmode="))
    assert factory.call_args.kwargs["hide_parameters"] is True
    ctx = factory.call_args.kwargs["connect_args"]["ssl"]
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname


@pytest.mark.parametrize(
    "defect",
    [
        "role",
        "host",
        "database",
        "weak_tls",
        "branch",
        "shared",
        "fernet",
        "signing",
        "pin",
    ],
)
async def test_configuration_rejected_before_connect(preview, monkeypatch, defect):
    engine, _, _ = preview
    if defect in {"role", "host", "database"}:
        engine.url = engine.url.set(**{"username" if defect == "role" else defect: "wrong"})
    elif defect == "weak_tls":
        engine.url = engine.url.set(query={"ssl": "require"})
    elif defect == "branch":
        monkeypatch.setenv("VERCEL_GIT_COMMIT_REF", guard.BRANCH)
    elif defect == "shared":
        monkeypatch.setenv("CONTROLPLANE_PLATFORM_SHARED_INFERENCE", "1")
    elif defect == "fernet":
        monkeypatch.setenv("CONTROLPLANE_PROVIDER_ENCRYPTION_KEY", "invalid")
    elif defect == "signing":
        monkeypatch.delenv("CONTROLPLANE_RECEIPT_SIGNING_KEY")
    else:
        monkeypatch.setattr(target, "SIGNING_SHA256", "wrong")
    with pytest.raises(RuntimeError, match="configuration"):
        await guard.check_preview(engine)
    engine.connect.assert_not_called()


@pytest.mark.parametrize(
    "stage", ["tls", "identity_and_grants", "migration_003", "restricted_grants", None]
)
async def test_private_checks(preview, stage):
    engine, conn, tls = preview
    if stage == "tls":
        tls.server_hostname = "mismatch"
    conn.scalar.side_effect = [
        stage != "identity_and_grants",
        stage != "migration_003",
        stage != "restricted_grants",
    ]
    if stage:
        with pytest.raises(RuntimeError, match=f"failed at {stage}$"):
            await guard.check_preview(engine)
    else:
        await guard.check_preview(engine)
        assert [c.args[0] for c in conn.scalar.await_args_list] == [
            guard.CHECK,
            target.MIGRATION,
            target.RESTRICTIONS,
        ]


@pytest.mark.parametrize(
    ("error", "stage"),
    [
        (socket.gaierror, "dns"),
        (ssl.SSLCertVerificationError, "tls_certificate_or_hostname"),
        (ssl.SSLError, "tls_handshake"),
        (TimeoutError, "connection_timeout"),
    ],
)
async def test_sanitized_connection_failure(preview, error, stage):
    engine, _, _ = preview
    engine.connect.return_value.__aenter__.side_effect = error("private detail")
    with pytest.raises(RuntimeError, match=f"^Governance Preview preflight failed at {stage}$"):
        await guard.check_preview(engine)


@pytest.mark.parametrize("service", ["gateway", "console"])
async def test_services_reject_missing_migration(preview, service):
    from console.backend import main as console
    from gateway import main as gateway

    engine, conn, _ = preview
    conn.scalar.side_effect = [True, False]
    app = (gateway if service == "gateway" else console).create_app(engine=engine)
    with pytest.raises(RuntimeError, match="migration_003"):
        async with app.router.lifespan_context(app):
            pytest.fail("Accepted traffic before checking migration 003")


async def test_ux_console_keeps_original_startup(preview, monkeypatch):
    from console.backend.main import create_app

    engine, _, _ = preview
    engine.url = engine.url.set(database=guard.DATABASE, username=guard.ROLE)
    monkeypatch.setenv("VERCEL_GIT_COMMIT_REF", guard.BRANCH)
    engine.dispose = AsyncMock()
    app = create_app(engine=engine)
    async with app.router.lifespan_context(app):
        engine.connect.assert_not_called()
