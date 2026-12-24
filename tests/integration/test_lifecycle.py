import base64
import os
import secrets
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from console.lifecycle_contract import PATH, REASONS, Directory, Envelope, signing_input
from console.ops import core
from ledger.audit import verify_chain
from ledger.models import AuditEvent
from tests.integration.test_ops import ROOT, enroll
from tests.integration.test_platform import CSRF, PASSWORD
from tests.lifecycle_lab import service
from tests.ops_lab import HEAD, JUST, ORIGIN, lab

pytestmark = pytest.mark.skipif(
    not os.getenv("OPS_TEST_PG_PORT"), reason="disposable PostgreSQL required"
)
CHANGE = ROOT + "customers/change"
SEARCH = ROOT + "customers/search"
BASE = "/api/platform/"
EMAIL = "client@example.test"


@pytest.fixture
def env(tmp_path, monkeypatch):
    yield from lab(tmp_path, monkeypatch)


@pytest.fixture
def live(env, monkeypatch):
    enroll(env)
    with service(monkeypatch, env) as svc:
        yield svc


def change(action, customer=None, **extra):
    data = dict(
        action=action,
        operation=str(uuid4()),
        reference="OPS-123",
        reason=REASONS[action],
        confirm=True,
        **extra,
    )
    if customer:
        data.update(account=customer["id"], revision=customer["revision"])
    if "digest" in data:
        data["verified"] = True
    return data


def create(code, email=EMAIL):
    return change(
        "provision", email=email, organization="North", workspace="Core", digest=core.digest(code)
    )


def directory(client, search=""):
    response = client.post(SEARCH, json={"action": "directory", "search": search})
    assert response.status_code == 200, response.text
    return response.json()["customers"]


def test_lifecycle(env, live):
    cl = env.client
    browser = live.customer
    token = secrets.token_urlsafe(32)
    body = create(token)
    assert not directory(cl)

    def post(body):
        r = cl.post(CHANGE, json=body)
        assert r.status_code == 200, r.text
        return r.json()

    first = post(body)
    assert post(body) == first
    assert cl.post(CHANGE, json={**body, "workspace": "Changed"}).status_code == 409
    assert len(directory(cl, "north")) == 1
    assert directory(cl, "other") == []

    def current():
        return directory(cl, EMAIL)[0]

    row = current()
    assert row["state"] == "pending" and token not in str(row) and body["digest"] not in str(row)
    old = token
    token = secrets.token_urlsafe(32)
    post(change("reissue", row, digest=core.digest(token)))

    def activate(code):
        return browser.post(
            BASE + "activate", json={"email": EMAIL, "password": PASSWORD, "activation_code": code}
        )

    assert activate(old).status_code == 401
    recovery = activate(token).raise_for_status().json()["recovery_code"]
    assert activate(token).status_code == 401

    def login():
        return browser.post(BASE + "login", json={"email": EMAIL, "password": PASSWORD})

    login().raise_for_status()
    assert current()["state"] == "active"
    org = post(change("organization", current(), organization="East", workspace="Desk"))
    assert org["workspace"] != first["workspace"]
    wid = first["workspace"]
    row = current()
    assert (
        cl.post(
            CHANGE, json=change("workspace", row, workspace="Wrong", organization_id=str(uuid4()))
        ).status_code
        == 409
    )
    post(
        change(
            "workspace", row, organization_id=row["spaces"][0]["organization_id"], workspace="Lab"
        )
    )
    assert len(browser.get(BASE + "workspaces").json()) == 3
    url = BASE + f"workspaces/{wid}/keys"
    key = (
        browser.post(url, json={"name": "App", "scope": "inference"})
        .raise_for_status()
        .json()["key"]
    )
    live.sql("UPDATE platform_workspaces SET provider_secret='opaque-test-marker' WHERE id=$1", wid)
    assert "opaque-test-marker" not in str(directory(cl)) and key not in str(directory(cl))
    assert cl.post(CHANGE, json=change("suspend", row)).status_code == 409
    post(change("suspend", current()))
    assert browser.get(BASE + "me").status_code == login().status_code == 401
    assert (
        browser.post(
            BASE + "recover", json={"email": EMAIL, "password": PASSWORD, "recovery_code": recovery}
        ).status_code
        == 401
    )
    post(change("reactivate", current()))
    login().raise_for_status()
    assert browser.get(url).json()[0]["revoked"]
    fresh = secrets.token_urlsafe(32)
    post(change("recover", current(), digest=core.digest(fresh)))
    assert current()["state"] == "recovering"
    assert login().status_code == 401
    assert (
        browser.post(
            BASE + "recover", json={"email": EMAIL, "password": PASSWORD, "recovery_code": recovery}
        ).status_code
        == 401
    )
    activate(fresh).raise_for_status()
    login().raise_for_status()
    post(change("offboard", current()))
    assert current()["state"] == "offboarded" and login().status_code == 401
    assert cl.post(CHANGE, json=change("reactivate", current())).status_code == 409
    assert not live.sql(
        "SELECT id FROM platform_workspaces WHERE id=$1 AND provider_secret IS NOT NULL", wid
    )
    audit = env.sql("SELECT * FROM ops.audit ORDER BY seq")
    assert sum(r["action"] == "customer.provision" for r in audit) == 1
    assert sum(r["action"] == "reconciled.provision" for r in audit) == 1
    assert core.verify(audit) and body["digest"] not in str(audit)

    async def verify():
        async with live.app.state.sessionmaker() as db:
            events = (await db.scalars(select(AuditEvent).order_by(AuditEvent.id))).all()
            assert verify_chain(events)
            assert sum(e.request_id == body["operation"] for e in events) == 1

    browser.portal.call(verify)


def test_private_boundary(env, live):
    assert live.customer.post(PATH).status_code == 404
    assert env.client.post(PATH).status_code == 404
    now = int(time.time())
    envelope = Envelope(
        audience="cp.customer.lifecycle.v1",
        actor=uuid4(),
        role="support",
        issued=now,
        nonce=uuid4(),
        command=Directory(action="directory"),
    )
    with TestClient(live.private) as private:

        def send(data, extra=None, alter=False):
            raw = data.model_dump_json().encode()
            sig = base64.b64encode(
                live.signing.sign(signing_input("https://testserver", raw))
            ).decode()
            return private.post(
                PATH,
                content=raw + (b" " if alter else b""),
                headers={"x-cp-signature": sig, **(extra or {})},
            )

        assert private.post(PATH, json={}).status_code == 403
        assert send(envelope, {"host": "other.invalid"}).status_code == 403
        assert send(envelope, alter=True).status_code == 403
        assert send(envelope, {"origin": ORIGIN}).status_code == 403
        assert send(envelope.model_copy(update={"issued": now - 40})).status_code == 403
        assert send(envelope.model_copy(update={"audience": "other"})).status_code == 403
        from console.lifecycle_contract import Change

        assert (
            send(
                envelope.model_copy(
                    update={
                        "command": Change.model_validate(
                            create(secrets.token_urlsafe(32)), strict=False
                        )
                    }
                )
            ).status_code
            == 403
        )
        assert send(envelope).status_code == 200
        assert send(envelope).status_code == 409
        assert private.post(PATH, content=b"a" * 8193).status_code == 413
    for bad in (
        {"confirm": False},
        {"confirm": 1},
        {"verified": False},
        {"reason": "general"},
        {"role": "security_admin"},
        {"reference": "bad"},
        {"prompt": "no"},
        {"digest": "abc"},
    ):
        assert env.client.post(CHANGE, json={**create("x"), **bad}).status_code == 422
    assert (
        env.client.post(
            SEARCH, headers={"Origin": "https://evil.invalid"}, json={"action": "directory"}
        ).status_code
        == 403
    )
    assert (
        env.client.post(
            SEARCH, headers={"Authorization": "Bearer invalid"}, json={"action": "directory"}
        ).status_code
        == 403
    )


@pytest.mark.parametrize("role", ["support", "viewer", "provisioning_admin"])
def test_staff_permissions(env, live, role):
    ticket = env.client.post(
        ROOT + "staff", json={**JUST, "role": role, "email": "other@example.test"}
    ).json()["ticket"]
    with TestClient(env.app, base_url=ORIGIN, headers=HEAD) as other:
        assert other.post(SEARCH, json={"action": "directory"}).status_code == 401
        enroll(env, other, ticket)
        assert other.post(SEARCH, json={"action": "directory"}).status_code == (
            403 if role == "viewer" else 200
        )
        assert other.post(CHANGE, json=create("private")).status_code == (
            200 if role == "provisioning_admin" else 403
        )
        for action in ("suspend", "reactivate", "offboard", "recover", "reissue"):
            data = {"digest": core.digest("x")} if action in ("recover", "reissue") else {}
            assert (
                other.post(
                    CHANGE, json=change(action, {"id": str(uuid4()), "revision": 1}, **data)
                ).status_code
                == 403
            )
    assert core.verify(env.sql("SELECT * FROM ops.audit ORDER BY seq"))


def test_collaborators_and_isolation(env, live):
    from fastapi import HTTPException

    from gateway.platform_access import key_workspace
    from tests.integration.test_platform import onboard

    cl = env.client
    one = live.customer
    two = TestClient(live.app, headers=CSRF)
    wid, _ = onboard(one, EMAIL, "North")
    second, _ = onboard(two, "other@example.test", "South")
    path = BASE + "workspaces/" + wid
    invite = one.post(path + "/invitations", json={"role": "developer"}).json()["invitation_code"]
    two.post(BASE + "invitations/redeem", json={"code": invite}).raise_for_status()

    def key(w):
        return (
            two.post(BASE + "workspaces/" + w + "/keys", json={"name": "key", "scope": "inference"})
            .raise_for_status()
            .json()["key"]
        )

    a, b = key(wid), key(second)

    async def check(token):
        async with live.app.state.sessionmaker() as db:
            return (await key_workspace(db, token, "inference")).id

    assert one.portal.call(check, a) == wid
    row = directory(cl, EMAIL)[0]
    org = directory(cl, "south")[0]["spaces"][0]["organization_id"]
    assert (
        cl.post(
            CHANGE, json=change("workspace", row, organization_id=org, workspace="Wrong")
        ).status_code
        == 409
    )
    cl.post(CHANGE, json=change("suspend", row)).raise_for_status()
    assert two.get(path + "/settings").status_code == 403
    assert len(two.get(BASE + "workspaces").json()) == 1
    assert one.portal.call(check, b) == second
    with pytest.raises(HTTPException):
        one.portal.call(check, a)
    cl.post(CHANGE, json=change("reactivate", directory(cl, EMAIL)[0])).raise_for_status()
    assert two.get(path + "/settings").status_code == 200
    with pytest.raises(HTTPException):
        one.portal.call(check, a)
    cl.post(CHANGE, json=change("offboard", directory(cl, EMAIL)[0])).raise_for_status()
    assert two.get(path + "/settings").status_code == 403
    assert one.portal.call(check, b) == second


def test_atomicity_and_retry(env, live, monkeypatch):
    cl = env.client
    data = create(secrets.token_urlsafe(32))
    live.sql(f"REVOKE INSERT ON audit_events FROM {live.role}")
    assert cl.post(CHANGE, json=data).status_code == 503
    live.sql(f"GRANT INSERT ON audit_events TO {live.role}")
    assert not directory(cl)
    from console.ops import lifecycle

    send = lifecycle.send

    async def lose_reply(*args):
        await send(*args)
        raise TimeoutError()

    with monkeypatch.context() as mp:
        mp.setattr(lifecycle, "send", lose_reply)
        assert cl.post(CHANGE, json=data).status_code == 503
    cl.post(CHANGE, json=data).raise_for_status()
    assert len(directory(cl)) == 1
    assert (
        len(
            live.sql(
                "SELECT operation FROM platform_lifecycle_events WHERE operation=$1",
                data["operation"],
            )
        )
        == 1
    )
    assert core.verify(env.sql("SELECT * FROM ops.audit ORDER BY seq"))
    assert env.sql("SELECT seq FROM ops.audit WHERE action='unknown.provision'")


def test_expiry_concurrency_and_reuse(env, live):
    from concurrent.futures import ThreadPoolExecutor

    cl = env.client
    code = secrets.token_urlsafe(32)
    record = cl.post(CHANGE, json=create(code)).raise_for_status().json()
    live.sql("UPDATE platform_activations SET expires_at=1 WHERE account_id=$1", record["account"])
    row = directory(cl)[0]
    assert row["state"] == "expired"
    assert (
        live.customer.post(
            BASE + "activate", json={"email": EMAIL, "activation_code": code, "password": PASSWORD}
        ).status_code
        == 401
    )
    with ThreadPoolExecutor(2) as pool:
        requests = [
            change("reissue", row, digest=core.digest(secrets.token_urlsafe(32))) for _ in range(2)
        ]
        assert sorted(pool.map(lambda body: cl.post(CHANGE, json=body).status_code, requests)) == [
            200,
            409,
        ]
    row = directory(cl)[0]
    assert cl.post(CHANGE, json=change("reissue", row, digest=core.digest(code))).status_code == 409
    cl.post(CHANGE, json=change("suspend", row)).raise_for_status()
    cl.post(CHANGE, json=change("reactivate", directory(cl)[0])).raise_for_status()
    assert directory(cl)[0]["state"] == "expired"
    assert core.verify(env.sql("SELECT * FROM ops.audit ORDER BY seq"))


def test_service_identity_fail_closed(env, live, monkeypatch):
    from console.ops import lifecycle

    for setting, value in (
        ("OPS_LIFECYCLE_SIGNING_KEY", secrets.token_hex(32)),
        ("OPS_LIFECYCLE_SIGNING_KEY", base64.urlsafe_b64decode(os.environ["OPS_MFA_KEY"]).hex()),
        ("OPS_LIFECYCLE_CA", lifecycle.ssl.get_default_verify_paths().cafile or "/invalid"),
        ("OPS_LIFECYCLE_PORT", "443"),
    ):
        with monkeypatch.context() as mp:
            mp.setenv(setting, value)
            assert env.client.post(CHANGE, json=create("secret")).status_code == 503
    assert directory(env.client) == []
    assert core.verify(env.sql("SELECT * FROM ops.audit ORDER BY seq"))


def test_permission_drift_and_late_rollback(env, live):
    cl = env.client
    payload = create(secrets.token_urlsafe(32))
    live.sql(f"GRANT SELECT(provider_secret) ON platform_workspaces TO {live.role}")
    assert cl.post(CHANGE, json=payload).status_code == 503
    live.sql(f"REVOKE SELECT(provider_secret) ON platform_workspaces FROM {live.role}")
    live.sql("ALTER TABLE audit_events ADD CONSTRAINT reject_qa CHECK (kind <> 'lifecycle')")
    assert cl.post(CHANGE, json=payload).status_code == 409
    assert not directory(cl)
    assert not live.sql(
        "SELECT operation FROM platform_lifecycle_events WHERE operation=$1", payload["operation"]
    )
    live.sql("ALTER TABLE audit_events DROP CONSTRAINT reject_qa")
    assert cl.post(CHANGE, json=payload).status_code == 200


def test_binding_guard(env, live):
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    cl = env.client
    first, other = [
        cl.post(CHANGE, json=create(secrets.token_urlsafe(32), address)).raise_for_status().json()
        for address in (EMAIL, "second@example.test")
    ]
    live.sql("UPDATE platform_workspaces SET provider_secret='synthetic'")
    grants = live.sql(
        """SELECT
        has_column_privilege($1,'platform_workspaces','provider_secret','SELECT,INSERT,UPDATE'),
        has_function_privilege($1,'public.lifecycle_clear_owned_bindings()','EXECUTE'),
        has_function_privilege($2,'public.lifecycle_clear_owned_bindings()','EXECUTE'),
        (SELECT proowner=$3::regrole AND prosecdef FROM pg_proc
           WHERE oid='public.lifecycle_clear_owned_bindings()'::regprocedure)""",
        live.role,
        live.web,
        live.owner,
    )
    assert tuple(grants[0]) == (False, False, False, True)

    async def denied(engine, stmt):
        with pytest.raises(DBAPIError) as error:
            async with engine.begin() as db:
                await db.execute(text(stmt))
        assert error.value.orig.sqlstate == "42501"

    for value in ("NULL", "'replacement'"):
        asyncio.run(
            denied(live.receiver_engine, f"UPDATE platform_workspaces SET provider_secret={value}")
        )
    for engine in [live.receiver_engine, live.web_engine]:
        asyncio.run(
            denied(
                engine, "UPDATE platform_accounts SET lifecycle='offboarded', revision=revision+1"
            )
        )

    def bound():
        return {
            r["id"]
            for r in live.sql(
                "SELECT id FROM platform_workspaces WHERE provider_secret=$1", "synthetic"
            )
        }

    cl.post(CHANGE, json=change("suspend", directory(cl, EMAIL)[0])).raise_for_status()
    assert bound() == {first["workspace"], other["workspace"]}
    data = change("offboard", directory(cl, EMAIL)[0])
    live.sql(
        "ALTER TABLE platform_workspaces ADD CONSTRAINT keep_qa CHECK(provider_secret IS NOT NULL)"
    )
    assert cl.post(CHANGE, json=data).status_code in (409, 503)
    assert directory(cl, EMAIL)[0]["state"] == "suspended"
    assert bound() == {first["workspace"], other["workspace"]}
    for table, col in (("platform_lifecycle_events", "operation"), ("audit_events", "request_id")):
        assert not live.sql(f"SELECT 1 FROM {table} WHERE {col}=$1", data["operation"])
    live.sql("ALTER TABLE platform_workspaces DROP CONSTRAINT keep_qa")
    for _ in range(2):
        cl.post(CHANGE, json=data).raise_for_status()
    assert bound() == {other["workspace"]}
    assert len(live.sql("SELECT 1 FROM audit_events WHERE request_id=$1", data["operation"])) == 1
    asyncio.run(
        denied(
            live.receiver_engine,
            "UPDATE platform_accounts SET lifecycle='active' WHERE lifecycle='offboarded'",
        )
    )
    assert core.verify(env.sql("SELECT * FROM ops.audit ORDER BY seq"))


def test_terminal_preflight_drift(env, live):
    cl = env.client
    data = create(secrets.token_urlsafe(32))
    live.sql(f"GRANT UPDATE(provider_secret) ON platform_workspaces TO {live.role}")
    assert cl.post(CHANGE, json=data).status_code == 503
    live.sql(f"REVOKE UPDATE(provider_secret) ON platform_workspaces FROM {live.role}")
    live.sql("ALTER TABLE platform_accounts DISABLE TRIGGER lifecycle_clear_owned_bindings")
    assert cl.post(CHANGE, json=data).status_code == 503
    live.sql("ALTER TABLE platform_accounts ENABLE TRIGGER lifecycle_clear_owned_bindings")
    assert not directory(cl)
    live.sql("ALTER FUNCTION public.lifecycle_clear_owned_bindings() RESET search_path")
    assert cl.post(CHANGE, json=data).status_code == 503
