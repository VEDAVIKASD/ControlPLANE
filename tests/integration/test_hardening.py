"""Disposable test tenants only. No external inference or production keys."""

import asyncio
import base64
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException
from fastapi.testclient import TestClient

from gateway import resources
from gateway.main import create_app
from gateway.platform_access import digest
from ledger import checkpoint, receipt
from tests.integration.test_gateway_roundtrip import (
    FAKE_UPSTREAM_RESPONSE,
    FakeProvider,
    _sqlite_engine,
)
from tests.integration.test_platform import BODY, CSRF, console_app, onboard

pytest_plugins = ["tests.integration.test_lifecycle"]
pg = pytest.mark.skipif(not os.getenv("OPS_TEST_PG_PORT"), reason="isolated PostgreSQL required")
PATH = "/v1/chat/completions"


def signing(mp):
    key = Ed25519PrivateKey.generate()
    mp.setenv(
        "CONTROLPLANE_RECEIPT_SIGNING_KEY", base64.b64encode(key.private_bytes_raw()).decode()
    )
    return key.public_key()


def test_rotation(monkeypatch):
    old = signing(monkeypatch)
    e = SimpleNamespace(
        tenant_id="one", request_id="id", decision="BLOCK", policy_name="a", hash="a" * 64
    )
    proof = receipt.sign_receipt(e)
    new = signing(monkeypatch)
    monkeypatch.setenv(
        "CP_RECEIPT_HISTORY", json.dumps([base64.b64encode(old.public_bytes_raw()).decode()])
    )
    pins = receipt.pinset(list(receipt.public_keys().values()))
    assert receipt.verifies(proof, e, pins)
    assert not receipt.verifies(dict(proof, kid=receipt.kid(new)), e, pins)
    proof.pop("kid")
    assert receipt.verifies(proof, e, pins)
    e.tenant_id = "two"
    assert not receipt.verifies(proof, e, pins)


def test_recovery_invite(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    engine = _sqlite_engine(tmp_path / "accounts.db")
    with (
        TestClient(create_app(engine=engine, provider=FakeProvider(), run_migrations=True)),
        TestClient(console_app(engine=engine)) as a,
        TestClient(console_app(engine=engine)) as b,
    ):
        ws, code = onboard(a, "a@example.test", "AA")
        onboard(b, "b@example.test", "BB")
        invitation = (
            a.post(
                f"/api/platform/workspaces/{ws}/invitations", headers=CSRF, json={"role": "admin"}
            )
            .raise_for_status()
            .json()
        )
        a.post(
            "/api/platform/recover",
            headers=CSRF,
            json={
                "email": "a@example.test",
                "recovery_code": code,
                "password": "new-credential-over-15",
            },
        ).raise_for_status()
        assert (
            b.post(
                "/api/platform/invitations/redeem",
                headers=CSRF,
                json={"code": invitation["invitation_code"]},
            ).status_code
            == 404
        )


def test_bounded(tmp_path):
    provider = FakeProvider()
    with TestClient(
        create_app(
            engine=_sqlite_engine(tmp_path / "test.db"), provider=provider, run_migrations=True
        )
    ) as c:
        assert c.post(PATH, content=b"x" * 131073).status_code == 413
        assert c.post(PATH, content=b'{"messages":[],"messages":[]}').status_code == 400
        assert (
            c.post(
                PATH, json=BODY, headers={"idempotency-key": "one", "x-request-id": "two"}
            ).status_code
            == 400
        )
        assert provider.last_payload is None


@pg
def test_admission(live, monkeypatch):
    sessions = live.app.state.sessionmaker
    policy = SimpleNamespace(window_seconds=60, enabled=False)

    async def one(i):
        try:
            async with sessions.begin() as db:
                await resources.reserve(
                    db,
                    workspace="w" + str(i),
                    rid=str(i),
                    account="shared",
                    credential="k" + str(i),
                    provider="fake",
                    generation=100,
                    evaluator=50,
                    policy=policy,
                )
            return 200
        except HTTPException as exc:
            return exc.status_code

    async def burst():
        t = time.monotonic()
        outcomes = await asyncio.gather(*(one(i) for i in range(24)))
        print("24 independent TLS connections, ms", round((time.monotonic() - t) * 1000))
        assert outcomes.count(200) == 4 and outcomes.count(429) == 20
        async with sessions.begin() as db:
            from sqlalchemy import text

            await db.execute(text("UPDATE cp_admissions SET finished=now(),outcome='ok'"))
        monkeypatch.setenv("CP_EVALUATOR_BUDGET", "249")
        assert await one(25) == 429
        monkeypatch.setenv("CP_EVALUATOR_BUDGET", "250")
        monkeypatch.setenv("CP_GENERATION_BUDGET", "499")
        assert await one(26) == 429
        monkeypatch.setenv("CP_GENERATION_BUDGET", "500")
        assert await one(27) == 200

    asyncio.run(burst())


@pg
def test_gateway_postgres(live, monkeypatch):
    import copy

    from gateway.providers.base import ProviderError

    pub = signing(monkeypatch)
    monkeypatch.setenv(
        "CONTROLPLANE_CREDENTIALS_JSON",
        json.dumps({digest("fixture"): {"role": "gateway", "tenant": "customer_support"}}),
    )

    class Fake:
        count = 0

        async def chat_completion(self, payload):
            self.count += 1
            if self.count > 1:
                raise ProviderError("private sentinel")
            return copy.deepcopy(FAKE_UPSTREAM_RESPONSE)

    fake = Fake()
    with TestClient(
        create_app(engine=live.app.state.engine, provider=fake),
        headers={"Authorization": "Bearer fixture"},
    ) as c:
        assert c.get("/readyz").status_code == 200

        def send(_):
            return c.post(PATH, headers={"Idempotency-Key": "same"}, json=BODY).status_code

        with ThreadPoolExecutor(4) as pool:
            assert sorted(pool.map(send, range(4))) == [200, 409, 409, 409]
        assert fake.count == 1
        monkeypatch.setenv("CP_FAILURES", "1")
        assert c.post(PATH, json=BODY).status_code == 502
        assert c.post(PATH, json=BODY).status_code == 503
        assert fake.count == 2
    assert live.sql("SELECT sum(total) n FROM cp_failures WHERE status>$1", 0)[0]["n"] == 4
    monkeypatch.setenv(
        "CONTROLPLANE_CREDENTIALS_JSON",
        json.dumps({digest("fixture"): {"role": "operator", "tenant": "customer_support"}}),
    )
    headers = {"Authorization": "Bearer fixture"}
    route = "/api/events/same/verification"
    before = live.customer.get(route, headers=headers).raise_for_status().json()
    assert before["signed_receipt"]["kid"] == receipt.kid(pub)
    signing(monkeypatch)
    assert live.customer.get(route, headers=headers).json()["chain"] == "failed"
    monkeypatch.setenv(
        "CP_RECEIPT_HISTORY", json.dumps([base64.b64encode(pub.public_bytes_raw()).decode()])
    )
    assert live.customer.get(route, headers=headers).json() == before
    seal = Ed25519PrivateKey.generate()

    def measure(**kw):
        return asyncio.run(checkpoint.measure(live.verifier, "lab", **kw))

    claim = measure(receipts={receipt.kid(pub): pub})
    anchor = checkpoint.sign(claim, seal)
    pins = {receipt.kid(seal.public_key()): seal.public_key()}
    assert measure(anchor=anchor, anchors=pins) == claim
    live.sql(
        "DELETE FROM cp_signed_receipts WHERE event_id=(SELECT max(event_id) FROM cp_signed_receipts)"
    )
    with pytest.raises(ValueError):
        measure(receipts={receipt.kid(pub): pub})
    live.sql("DELETE FROM audit_events WHERE id=(SELECT max(id) FROM audit_events)")
    with pytest.raises(ValueError):
        measure(anchor=anchor, anchors=pins)
    live.sql("DELETE FROM cp_signed_receipts")
    missing = live.customer.get(route, headers=headers).json()
    assert missing["chain"] == "failed" and "signed_receipt" not in missing
    live.sql("UPDATE audit_events SET decision='damaged'")
    with pytest.raises(ValueError):
        measure()


@pg
def test_tick(live, env, monkeypatch):
    from console.ops.schedule import tick

    monkeypatch.setenv("CP_LOCAL_SCAN", "1")

    async def pair():
        return await asyncio.gather(tick(), tick())

    assert sorted(asyncio.run(pair())) == [False, True]
    assert asyncio.run(tick()) is False


def test_revoked_during_inference(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet

    from gateway.providers.gemini import GeminiProvider

    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    monkeypatch.setenv("CONTROLPLANE_PROVIDER_ENCRYPTION_KEY", Fernet.generate_key().decode())
    engine = _sqlite_engine(tmp_path / "race.db")
    with (
        TestClient(
            create_app(engine=engine, provider=FakeProvider(), run_migrations=True)
        ) as gateway,
        TestClient(console_app(engine=engine)) as owner,
    ):
        wid, _ = onboard(owner, "owner@example.test", "North")
        path = "/api/platform/workspaces/" + wid
        owner.put(
            path + "/provider", headers=CSRF, json={"api_key": "fixture-provider-key-12345"}
        ).raise_for_status()
        key = (
            owner.post(path + "/keys", headers=CSRF, json={"name": "One", "scope": "inference"})
            .raise_for_status()
            .json()
        )

        async def upstream(self, payload):
            owner.post(path + "/keys/" + key["id"] + "/revoke", headers=CSRF).raise_for_status()
            return {"choices": [{"message": {"role": "assistant", "content": "private-sentinel"}}]}

        monkeypatch.setattr(GeminiProvider, "chat_completion", upstream)
        result = gateway.post(PATH, json=BODY, headers={"Authorization": "Bearer " + key["key"]})
        assert result.status_code == 401 and "private-sentinel" not in result.text


@pg
def test_limits_and_outage(live, monkeypatch):
    signing(monkeypatch)
    monkeypatch.setenv("CP_KEY_RPM", "1")
    from sqlalchemy import text

    from ledger.retention import prune

    async def cleanup():
        with pytest.raises(ValueError):
            await prune(live.app.state.sessionmaker, 2)
        assert sum((await prune(live.maintenance)).values()) == 1
        async with live.app.state.sessionmaker() as db:
            assert await db.scalar(text("SELECT count(*) FROM request_reservations")) == 1

    with TestClient(
        create_app(
            engine=live.app.state.engine, provider=FakeProvider(FAKE_UPSTREAM_RESPONSE.copy())
        )
    ) as c:
        assert c.post(PATH, json=BODY).status_code == 200
        assert c.post(PATH, json=BODY).status_code == 429
        with monkeypatch.context() as m:
            m.delenv("CONTROLPLANE_RECEIPT_SIGNING_KEY")
            assert c.post(PATH, json=BODY).status_code == 503
        live.sql("UPDATE cp_admissions SET started=now()-interval '40 days'")
        asyncio.run(cleanup())
        live.sql("ALTER TABLE cp_admissions RENAME TO missing_control")
        assert c.get("/readyz").status_code == 503
        assert c.post(PATH, json=BODY).status_code == 503


@pg
def test_fixed_budget_and_privilege_drift(live, monkeypatch):
    signing(monkeypatch)
    fixed = FakeProvider(FAKE_UPSTREAM_RESPONSE.copy())
    fixed._max_total_tokens = 1024
    engine = live.app.state.engine
    with TestClient(create_app(engine=engine, provider=fixed)) as c:
        assert c.get("/readyz").status_code == 200
        monkeypatch.setenv("CP_GENERATION_BUDGET", "1023")
        assert c.post(PATH, json={**BODY, "max_tokens": 1}).status_code == 429
        monkeypatch.setenv("CP_GENERATION_BUDGET", "5000")
        for grant in ("UPDATE(evaluator) ON cp_admissions", "DELETE ON cp_failures"):
            live.sql(f"GRANT {grant} TO PUBLIC")
            assert c.get("/readyz").status_code == 503
            assert c.post(PATH, json=BODY).status_code == 503
            live.sql(f"REVOKE {grant} FROM PUBLIC")
        assert fixed.last_payload is None
        assert c.get("/readyz").status_code == 200
        assert c.post(PATH, json={**BODY, "max_tokens": 1}).status_code == 200
        assert (
            live.sql("SELECT generation FROM cp_admissions WHERE generation>$1", 0)[0]["generation"]
            >= 1024
        )


def test_static_operator_cannot_replace_workspace_authority(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    engine = _sqlite_engine(tmp_path / "static.db")
    with (
        TestClient(
            create_app(engine=engine, provider=FakeProvider(), run_migrations=True)
        ) as gateway,
        TestClient(console_app(engine=engine)) as owner,
    ):
        wid, _ = onboard(owner, "owner@example.test", "North")
        monkeypatch.setenv(
            "CONTROLPLANE_CREDENTIALS_JSON",
            json.dumps({digest("fixture"): {"role": "operator", "tenant": wid}}),
        )
        headers = {"Authorization": "Bearer fixture"}
        owner.cookies.clear()
        assert owner.get("/api/events", headers=headers).status_code == 403
        assert owner.get("/api/tenants", headers=headers).status_code == 403
        assert gateway.post(PATH, json=BODY, headers=headers).status_code == 403
