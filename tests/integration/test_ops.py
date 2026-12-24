import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import asyncpg
import pyotp
import pytest
from fastapi.testclient import TestClient

from console.backend.main import create_app as customer_app
from console.ops import core
from console.ops.api import COOKIE
from ledger.db import init_models
from tests.integration.test_gateway_roundtrip import _sqlite_engine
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


def test_boundary(env, monkeypatch, tmp_path):
    cl = env.client
    assert cl.get(ROOT + "me").status_code == 401
    app = customer_app(engine=_sqlite_engine(tmp_path / "customer.db"))
    with monkeypatch.context() as cust, TestClient(app) as customer:
        cust.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
        customer.portal.call(init_models, app.state.engine)
        tenant, _ = onboard(customer, "customer@example.test", "Tenant")
        token = customer.post(
            f"/api/platform/workspaces/{tenant}/keys",
            headers={"x-controlplane-csrf": "1"},
            json={"name": "Customer", "scope": "audit:read"},
        ).json()["key"]
        cookie = "cp_platform_session=" + customer.cookies.get("cp_platform_session")
        assert customer.get(ROOT + "me").status_code == 404
        cust.delenv("CONTROLPLANE_PLATFORM_ENABLED")
        assert cl.get(ROOT + "staff", headers={"cookie": cookie}).status_code == 401
        assert cl.get(ROOT + "me", headers={"authorization": "Bearer " + token}).status_code == 403
        enroll(env)
        for path in [
            "/api/events",
            "/api/platform/me",
            "/v1/chat/completions",
            "/console",
            "/app",
            "/developer",
            "/",
            "/docs",
            "/openapi.json",
        ]:
            assert cl.get(path).status_code == 404
        customer.cookies.clear()
        cust.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
        for tenant_id in [tenant, str(uuid4())]:
            headers = {
                "cookie": COOKIE + "=" + cl.cookies.get(COOKIE),
                "x-controlplane-workspace": tenant_id,
            }
            assert customer.get("/api/events", headers=headers).status_code == 401
            assert (
                customer.get(
                    f"/api/platform/workspaces/{tenant_id}/governance", headers=headers
                ).status_code
                == 401
            )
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
    cl.cookies.set(COOKIE, "fixed", domain=ORIGIN.split("//")[1], path="/")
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


def test_startup_constraints(env, monkeypatch):
    import asyncio
    import ssl

    from console.ops import preflight as p
    from console.ops.standalone import check

    dsn = os.environ["OPS_DATABASE_URL"]
    assert env.sql("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")[0]["ssl"]
    for key in ["OPS_ORIGIN", "OPS_DATABASE_URL", "OPS_MFA_KEY", "OPS_MFA_KEY_SHA256"]:
        with monkeypatch.context() as override:
            override.delenv(key)
            with pytest.raises(RuntimeError):
                p.configuration()
    for key, value in [
        ("OPS_DATABASE_URL", dsn + "?sslmode=disable"),
        ("OPS_DATABASE_URL", dsn.replace(env.db, "controlplane_governance_activation")),
        ("OPS_DATABASE_URL", dsn.replace(env.role, "neondb_owner")),
        ("OPS_DATABASE_URL", dsn.replace("127.0.0.1", "untrusted.invalid")),
        ("OPS_ORIGIN", ORIGIN + "/"),
        ("OPS_ORIGIN", ORIGIN + ".invalid"),
        ("OPS_ORIGIN", ORIGIN.replace("https:", "http:")),
        ("OPS_MFA_KEY_SHA256", "a" * 64),
        ("OPS_MFA_KEY", "invalid"),
        ("OPS_OPERATOR_URL", "unavailable"),
        ("DATABASE_URL", "invalid"),
        ("GEMINI_API_KEY", "invalid"),
        ("CONTROLPLANE_DATABASE_URL", "invalid"),
        ("CONTROLPLANE_RECEIPT_SIGNING_KEY", "invalid"),
        ("CONTROLPLANE_PROVIDER_ENCRYPTION_KEY", "invalid"),
        ("CONTROLPLANE_CREDENTIALS_JSON", "invalid"),
        ("VERCEL_ENV", "production"),
    ]:
        with monkeypatch.context() as override:
            override.setenv(key, value)
            with pytest.raises(RuntimeError):
                p.configuration()
            with (
                pytest.raises(RuntimeError, match="Operations startup checks failed"),
                TestClient(env.app),
            ):
                pass
    with monkeypatch.context() as override:
        override.setenv("VERCEL_ENV", "preview")
        override.setenv("VERCEL_GIT_COMMIT_REF", "feature/governance-activation")
        with pytest.raises(RuntimeError):
            p.configuration()
        override.setenv("VERCEL_GIT_COMMIT_REF", p.BRANCH)
        with pytest.raises(RuntimeError):
            p.configuration()
        override.setenv("VERCEL_GIT_COMMIT_SHA", "a" * 40)
        p.configuration()
    with monkeypatch.context() as override:
        override.setattr(p.certifi, "where", lambda: None)
        with pytest.raises(ssl.SSLCertVerificationError):
            asyncio.run(check())
    with monkeypatch.context() as override:
        override.setattr(p, "HOST", "localhost")
        override.setenv("OPS_DATABASE_URL", dsn.replace("127.0.0.1", "localhost"))
        with pytest.raises(ssl.SSLCertVerificationError):
            asyncio.run(check())


def test_database_drift(env, monkeypatch):
    import asyncio

    from console.ops import preflight as p
    from console.ops.standalone import check

    async def unexpected():
        db = await core.connect()
        try:
            for field in ("DATABASE", "ROLE", "OWNER"):
                with monkeypatch.context() as override:
                    override.setattr(p, field, "wrong_identity")
                    with pytest.raises(RuntimeError):
                        await p.inspect(db)
        finally:
            await db.close()

    asyncio.run(unexpected())
    role = env.role
    for grant, revoke in [
        (
            f"GRANT CONNECT ON DATABASE {env.db} TO PUBLIC",
            f"REVOKE CONNECT ON DATABASE {env.db} FROM PUBLIC",
        ),
        (f"ALTER ROLE {env.owner} LOGIN", f"ALTER ROLE {env.owner} NOLOGIN"),
        (f"GRANT UPDATE ON ops.audit TO {role}", f"REVOKE UPDATE ON ops.audit FROM {role}"),
        (
            f"GRANT UPDATE(reason) ON ops.audit TO {role}",
            f"REVOKE UPDATE(reason) ON ops.audit FROM {role}",
        ),
        ("GRANT DELETE ON ops.audit TO PUBLIC", "REVOKE DELETE ON ops.audit FROM PUBLIC"),
        (f"REVOKE INSERT ON ops.audit FROM {role}", f"GRANT INSERT ON ops.audit TO {role}"),
        (f"ALTER ROLE {role} CREATEDB", f"ALTER ROLE {role} NOCREATEDB"),
        (f"GRANT pg_monitor TO {role}", f"REVOKE pg_monitor FROM {role}"),
        (f"GRANT CREATE ON SCHEMA ops TO {role}", f"REVOKE CREATE ON SCHEMA ops FROM {role}"),
        (
            "ALTER TABLE ops.audit DISABLE TRIGGER immutable",
            "ALTER TABLE ops.audit ENABLE TRIGGER immutable",
        ),
        (
            "ALTER TABLE ops.staff RENAME COLUMN factor TO wrong",
            "ALTER TABLE ops.staff RENAME COLUMN wrong TO factor",
        ),
        (
            "ALTER TABLE ops.sessions SET SCHEMA public",
            "ALTER TABLE public.sessions SET SCHEMA ops",
        ),
    ]:
        env.sql(grant, admin=True)
        with pytest.raises(RuntimeError):
            asyncio.run(check())
        env.sql(revoke, admin=True)
        asyncio.run(check())


def test_digest_only_bootstrap(env):
    import hashlib

    ticket = secrets.token_urlsafe(32)
    digest = hashlib.sha256(ticket.encode()).hexdigest()
    with pytest.raises(ValueError):
        env.issue(digest=ticket)
    assert env.issue(digest=digest) is None
    assert env.sql("SELECT ticket FROM ops.staff")[0]["ticket"] == digest
    assert begin(env.client, digest).status_code == 422
    assert env.client.get(ROOT + "me").status_code == 401
    enroll(env, ticket=ticket)
    assert env.sql("SELECT ticket FROM ops.staff")[0]["ticket"] is None
    assert digest not in env.client.get(ROOT + "audit").text


def test_isolated_artifact(env, tmp_path):
    """Load the actual staged app in a fresh interpreter with no customer environment."""
    import subprocess
    import sys

    from staff.stage import stage

    artifact = tmp_path / "package"
    stage(artifact)
    paths = [str(p.relative_to(artifact)) for p in artifact.rglob("*") if p.is_file()]
    assert len(paths) == 15
    assert not any(
        name in path
        for path in paths
        for name in [
            "gateway",
            "ledger",
            "operator.py",
            "platform",
            "schema.sql",
            "customer",
            ".env",
        ]
    )
    child = {
        k: os.environ[k]
        for k in (
            "OPS_ORIGIN",
            "OPS_DATABASE_URL",
            "OPS_MFA_KEY",
            "OPS_MFA_KEY_SHA256",
            "OPS_TEST_CA",
        )
    }
    result = subprocess.run(
        [
            os.getenv("OPS_TEST_PYTHON", sys.executable),
            "-B",
            "-c",
            """
import os,sys
from urllib.parse import urlsplit
from fastapi.testclient import TestClient
from index import app
from console.ops import preflight as p
url=urlsplit(os.environ["OPS_DATABASE_URL"])
p.HOST,p.PORT,p.DATABASE,p.ROLE=url.hostname,url.port,url.path[1:],url.username
p.OWNER=p.ROLE.replace("staff_","owner_")
p.certifi.where=lambda:os.environ["OPS_TEST_CA"]
import asyncio
from console.ops import core
async def check_identity():
    db=await core.connect()
    try:
        assert p.QA_ONLY and p.QA_OID==65542
        real=await db.fetchval("SELECT oid FROM pg_database WHERE datname=current_database()")
        p.QA_OID=real+1
        try:
            await p.inspect(db)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Wrong QA OID accepted")
        p.QA_OID=real
    finally:
        await db.close()
asyncio.run(check_identity())
with TestClient(app,base_url=p.ORIGIN) as cl:
    assert cl.get("/ops").status_code==200
    assert cl.get("/api/ops/me",headers={"x-cp-ops":"1"}).status_code==401
    for path in ["/api/platform/me","/console","/v1/chat/completions","/api/events","/healthz","/docs","/"]:
        assert cl.get(path).status_code==404
    assert not any(x.startswith(("gateway","ledger","console.backend","sqlalchemy")) for x in sys.modules)
""",
        ],
        check=False,
        cwd=artifact,
        env=child,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, "Standalone startup failed"


def test_mvp_qa_administrator_only(monkeypatch):
    from console.ops import preflight, api
    from console.lifecycle_contract import STAFF_BRANCH, STAFF
    assert preflight.DATABASE == "controlplane_ops_qa"
    assert preflight.ROLE == "cp_ops_qa_preview"
    assert preflight.ORIGIN == STAFF and preflight.BRANCH == STAFF_BRANCH == "qa/staff-retirement"
    assert api.authorized_identity({"email": preflight.QA_ADMIN, "role": "security_admin"})
    for role in ("viewer","support","provisioning_admin"):
        assert not api.authorized_identity({"email": preflight.QA_ADMIN, "role": role})
    assert not api.authorized_identity({"email":"another@example.invalid","role":"security_admin"})


async def test_mvp_rejects_new_staff_access_before_db():
    from fastapi import HTTPException
    from types import SimpleNamespace
    from console.ops.api import boundary

    for name in ("invite", "change", "retire"):
        request = SimpleNamespace(scope={"route": SimpleNamespace(name=name)})
        with pytest.raises(HTTPException) as denied:
            await anext(boundary(request))
        assert denied.value.status_code == 403


def test_qa_recovery_requires_designated_admin(env, monkeypatch):
    from console.ops import preflight

    enroll(env)
    ticket = env.issue("recover")
    monkeypatch.setattr(preflight, "QA_ONLY", True)
    assert begin(env.client, ticket).status_code == 401
    monkeypatch.setattr(preflight, "QA_ADMIN", ADMIN)
    setup = begin(env.client, ticket).raise_for_status().json()
    assert begin(env.client, ticket).status_code == 401
    monkeypatch.setattr(preflight, "QA_ADMIN", "wrong@example.invalid")
    assert verify(env.client, setup, env.clock[0]).status_code == 401
    monkeypatch.setattr(preflight, "QA_ADMIN", ADMIN)
    verify(env.client, setup, env.clock[0]).raise_for_status()
    assert env.client.get(ROOT + "me").is_success
