import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import asyncpg
import pyotp
import pytest
from fastapi.testclient import TestClient

from console.ops import core
from console.ops.api import COOKIE
from tests.integration.test_platform import onboard
from tests.ops_lab import ADMIN, HEAD, JUST, ORIGIN, lab

pytestmark = pytest.mark.skipif(
    not os.getenv("OPS_TEST_PG_PORT"), reason="requires disposable PostgreSQL"
)
ROOT = "/api/ops/"
PASS = secrets.token_urlsafe(24)


@pytest.fixture
def env(tmp_path, monkeypatch):
    yield from lab(tmp_path, monkeypatch)


def begin(client, ticket):
    return client.post(ROOT + "enroll", json={"ticket": ticket, "password": PASS})


def verify(client, setup, t):
    return client.post(
        ROOT + "verify",
        json={"challenge": setup["challenge"], "code": pyotp.TOTP(setup["secret"]).at(t)},
    )


def enroll(env, client=None, ticket=None):
    cl = client or env.client
    setup = begin(cl, ticket or env.issue()).raise_for_status().json()
    verify(cl, setup, env.clock[0]).raise_for_status()
    return setup["secret"]


def login(env, key, password=PASS):
    return env.client.post(
        ROOT + "login",
        json={"email": ADMIN, "password": password, "code": pyotp.TOTP(key).at(env.clock[0])},
    )


def test_boundary(env, monkeypatch):
    cl = env.client
    assert cl.get(ROOT + "me").status_code == 401
    tenant, _ = onboard(cl, "customer@example.test", "Tenant")
    token = cl.post(
        f"/api/platform/workspaces/{tenant}/keys",
        headers={"x-controlplane-csrf": "1"},
        json={"name": "Customer", "scope": "audit:read"},
    ).json()["key"]
    assert cl.get(ROOT + "staff").status_code == 401
    assert cl.get(ROOT + "me", headers={"authorization": "Bearer " + token}).status_code == 403
    cl.cookies.clear()
    enroll(env)
    for tenant_id in [tenant, str(uuid4())]:
        assert (
            cl.get("/api/events", headers={"x-controlplane-workspace": tenant_id}).status_code
            == 401
        )
        assert cl.get(f"/api/platform/workspaces/{tenant_id}/governance").status_code == 401
    for headers in [
        {"origin": "https://foreign.test"},
        {"sec-fetch-site": "cross-site"},
        {"x-cp-ops": ""},
        {"host": "foreign.test"},
    ]:
        r = cl.post(ROOT + "logout", json={}, headers=headers)
        assert r.status_code == 403 and "access-control-allow-origin" not in r.headers
    assert cl.get(ROOT + "me").is_success
    monkeypatch.delenv("OPS_MFA_KEY")
    assert cl.get(ROOT + "me").status_code == 503


def test_enrollment(env):
    cl = env.client
    ticket = env.issue()
    with pytest.raises(ValueError):
        env.issue()
    cl.cookies.set(COOKIE, "fixed", domain="ops.example.test", path="/")
    setup = begin(cl, ticket).raise_for_status().json()
    assert begin(cl, ticket).status_code == 401
    assert cl.get(ROOT + "me").status_code == 401
    assert login(env, setup["secret"]).status_code == 401
    assert (
        cl.post(
            ROOT + "verify", json={"challenge": setup["challenge"], "code": "xxxxxx"}
        ).status_code
        == 401
    )
    r = verify(cl, setup, env.clock[0])
    assert r.is_success
    assert all(
        x in r.headers["set-cookie"] for x in ("HttpOnly", "Secure", "SameSite=strict", "Path=/")
    )
    assert cl.cookies.get(COOKIE) != "fixed"
    assert verify(cl, setup, env.clock[0]).status_code == 401
    assert login(env, setup["secret"]).status_code == 401
    env.clock[0] += 30
    assert login(env, setup["secret"], "incorrect").status_code == 401
    assert login(env, setup["secret"]).is_success
    token = cl.cookies.get(COOKIE)
    assert cl.post(ROOT + "logout", json={}).is_success
    assert cl.get(ROOT + "me", headers={"cookie": COOKIE + "=" + token}).status_code == 401
    env.clock[0] += 301
    assert login(env, setup["secret"]).is_success
    env.clock[0] += core.IDLE
    assert cl.get(ROOT + "me").status_code == 401
    assert login(env, setup["secret"]).is_success
    for _ in range(35):
        env.clock[0] += 800
        assert cl.get(ROOT + "me").is_success
    env.clock[0] += 800
    assert cl.get(ROOT + "me").status_code == 401


def test_recovery(env):
    cl = env.client
    ticket = env.issue()
    env.clock[0] += 901
    assert begin(cl, ticket).status_code == 401
    with pytest.raises(ValueError):
        env.issue("recover", verified=False)
    enroll(env, ticket=env.issue("recover"))
    ticket = env.issue("recover")
    assert cl.get(ROOT + "me").status_code == 401
    setup = begin(cl, ticket).json()
    env.clock[0] += 901
    assert verify(cl, setup, env.clock[0]).status_code == 401
    enroll(env, ticket=env.issue("recover"))


@pytest.mark.parametrize("role", ["viewer", "support", "provisioning_admin"])
def test_roles(env, role):
    cl = env.client
    enroll(env)
    body = {"email": "new@example.test", "role": role}
    assert cl.post(ROOT + "staff", json=body).status_code == 422
    assert cl.post(ROOT + "staff", json={**body, **JUST, "confirm": False}).status_code == 422
    ticket = cl.post(ROOT + "staff", json={**body, **JUST}).json()["ticket"]
    other = TestClient(env.app, base_url=ORIGIN, headers=HEAD)
    enroll(env, other, ticket)
    u = other.get(ROOT + "me").json()
    assert u["role"] == role
    assert other.get(ROOT + "audit").status_code == other.get(ROOT + "staff").status_code == 403
    url = ROOT + "staff/" + u["id"]
    update = dict(**JUST, action="role", role="security_admin", revision=u["revision"])
    assert other.post(url, json=update).status_code == 403
    assert (
        cl.post(ROOT + "staff/" + cl.get(ROOT + "me").json()["id"], json=update).status_code == 403
    )
    assert (
        other.post(ROOT + "sessions/" + cl.get(ROOT + "me").json()["sid"], json=JUST).status_code
        == 404
    )
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: cl.post(url, json={**update, "action": "suspend"}).status_code, range(2)
            )
        )
    assert sorted(results) == [200, 409]
    assert other.get(ROOT + "me").status_code == 401
    assert cl.post(
        url, json={**JUST, "action": "restore", "revision": u["revision"] + 1}
    ).is_success
    assert other.get(ROOT + "me").status_code == 401
    enroll(env, other, env.issue("recover", body["email"]))
    update["revision"] = other.get(ROOT + "me").json()["revision"]
    assert cl.post(url, json=update).is_success
    assert other.get(ROOT + "me").status_code == 401


def test_audit_and_throttle(env):
    cl = env.client
    key = enroll(env)
    for _ in range(5):
        assert login(env, key, "incorrect").status_code == 401
    assert login(env, key).status_code == 429
    assert login(env, key).status_code == 429
    res = cl.post(ROOT + "staff", json={"password": PASS})
    assert res.status_code == 422 and PASS not in res.text
    history = cl.get(ROOT + "audit")
    assert "no-store" in history.headers["cache-control"]
    rows = history.json()[::-1]
    assert core.verify(rows) and not core.verify(rows[1:])
    rows[1]["reason"] = "changed"
    assert not core.verify(rows)
    for s in [key, PASS, cl.cookies.get(COOKIE), "factor", "password_hash", "ticket"]:
        assert s not in history.text + cl.get(ROOT + "staff").text
    for op in ["DELETE FROM ops.audit", "UPDATE ops.audit SET reason='test'", "TRUNCATE ops.audit"]:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            env.sql(op)
    env.clock[0] += 301
    assert login(env, key).is_success


def test_concurrent_totp_and_session_revocation(env):
    cl = env.client
    secret = enroll(env)
    env.clock[0] += 30
    clients = [TestClient(env.app, base_url=ORIGIN, headers=HEAD) for _ in range(2)]
    data = {"email": ADMIN, "password": PASS, "code": pyotp.TOTP(secret).at(env.clock[0])}
    with ThreadPoolExecutor(2) as pool:
        status = list(
            pool.map(lambda other: other.post(ROOT + "login", json=data).status_code, clients)
        )
    assert sorted(status) == [200, 401]
    other = clients[status.index(200)]
    sid = other.get(ROOT + "me").json()["sid"]
    assert cl.post(ROOT + "sessions/" + sid, json=JUST).is_success
    assert other.get(ROOT + "me").status_code == 401
    assert cl.get(ROOT + "me").is_success


def test_fail_closed(env, monkeypatch):
    cl = env.client
    enroll(env)

    @env.app.get(ROOT + "accidental")
    async def accidental():
        return {"granted": True}

    assert cl.get(ROOT + "accidental").status_code == 404
    assert cl.post(ROOT + "logout", json={"dummy": "A" * 9000}).status_code == 413

    async def unavailable(*args):
        raise RuntimeError("private-error-marker")

    monkeypatch.setattr(core, "audit", unavailable)
    response = cl.post(
        ROOT + "staff", json={**JUST, "role": "support", "email": "pending@example.test"}
    )
    assert response.status_code == 503 and "private-error-marker" not in response.text
    assert len(cl.get(ROOT + "staff").json()) == 1
    assert cl.post(ROOT + "logout", json={}).status_code == 503
    assert cl.get(ROOT + "me").is_success
