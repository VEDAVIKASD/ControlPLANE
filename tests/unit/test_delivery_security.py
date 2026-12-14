"""No network, mail delivery or real credentials."""

import ssl

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from console.backend import main
from ledger.db import get_engine


def test_lead_delivery(tmp_path, monkeypatch, capsys, caplog):
    monkeypatch.chdir(tmp_path)
    for key in ("SMTP_PASSWORD", "SMTP_USER", "RESEND_API_KEY", "DEMO_NOTIFICATION_EMAIL"):
        monkeypatch.delenv(key, raising=False)
    lead = {
        "name": "Lead",
        "company": "Company",
        "primary_concern": "Privacy",
        "work_email": "private-sentinel@example.test",
    }
    route = "/api/demo-request"
    with TestClient(main.create_app(engine=create_async_engine("sqlite+aiosqlite://"))) as c:
        malformed = c.post(route, json={"work_email": "private-sentinel"})
        assert malformed.status_code == 422 and "sentinel" not in malformed.text
        assert c.post(route, json=lead).status_code == 503
        monkeypatch.setenv("DEMO_NOTIFICATION_EMAIL", "internal@example.test")
        assert c.post(route, json=lead).status_code == 502
        calls = []

        class Mail:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def starttls(self, context):
                assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
                calls.append("verified")

            def login(self, *args):
                assert calls[-1] == "verified"

            def send_message(self, msg):
                calls.append("sent")

        monkeypatch.setattr(main.smtplib, "SMTP", Mail)
        monkeypatch.setenv("SMTP_USER", "fixture@example.test")
        monkeypatch.setenv("SMTP_PASSWORD", "local-fixture")
        assert c.post(route, json=lead).status_code == 201
        assert calls == ["verified", "sent"] * 2
    assert not list(tmp_path.iterdir())
    assert "private-sentinel" not in str(capsys.readouterr()) + caplog.text


def test_remote_tls(monkeypatch):
    from ledger import db

    monkeypatch.setattr(db, "create_async_engine", lambda url, **kw: kw)
    opts = get_engine("postgresql+asyncpg://remote.invalid/test?ssl=require")
    tls = opts["connect_args"]["ssl"]
    assert tls.check_hostname and tls.verify_mode == ssl.CERT_REQUIRED
    assert tls.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert opts["hide_parameters"]
