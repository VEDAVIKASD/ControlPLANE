"""No hosted credentials or network needed."""

import base64
import os
import secrets
import subprocess
import sys
from uuid import uuid4

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from console.backend import lifecycle_preview as receiver
from console.lifecycle_contract import BRANCH, PATH, SERVICE, STAFF, Directory, signing_input
from console.ops import lifecycle
from lifecycle_service.stage import stage


@pytest.fixture
def identity(monkeypatch):
    for k in list(os.environ):
        if (
            k.startswith(
                (
                    "VERCEL",
                    "OPS_",
                    "LIFECYCLE_",
                    "PG",
                    "CONTROLPLANE_",
                    "POSTGRES_",
                    "OPENAI_",
                    "GEMINI_",
                    "ANTHROPIC_",
                    "AI_GATEWAY_",
                )
            )
            or k == "DATABASE_URL"
        ):
            monkeypatch.delenv(k)
    key = Ed25519PrivateKey.generate()
    for k, v in {
        "VERCEL": "1",
        "OPS_ORIGIN": STAFF,
        "VERCEL_PROJECT_ID": "prj_E4jx1PJzPvupD8qeqDC56l7BRjRk",
        "VERCEL_ENV": "preview",
        "VERCEL_GIT_COMMIT_REF": BRANCH,
        "VERCEL_GIT_COMMIT_SHA": "1" * 40,
        "VERCEL_BRANCH_URL": STAFF[8:],
        "OPS_LIFECYCLE_ORIGIN": SERVICE,
        "OPS_LIFECYCLE_SIGNING_KEY": key.private_bytes_raw().hex(),
        "OPS_MFA_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
    }.items():
        monkeypatch.setenv(k, v)
    return key


@pytest.mark.parametrize(
    "bad",
    [
        "http://localhost",
        SERVICE + "/",
        SERVICE + ".other",
        SERVICE + "@evil.test",
        SERVICE + ":443",
        SERVICE + "?x",
        SERVICE + "#other",
    ],
)
def test_wrong_destination(identity, monkeypatch, bad):
    monkeypatch.setenv("OPS_LIFECYCLE_ORIGIN", bad)
    with pytest.raises(RuntimeError):
        lifecycle.transport()


@pytest.mark.parametrize(
    "field",
    [
        "VERCEL_PROJECT_ID",
        "OPS_ORIGIN",
        "VERCEL_ENV",
        "VERCEL_GIT_COMMIT_REF",
        "VERCEL_BRANCH_URL",
        "VERCEL_GIT_COMMIT_SHA",
        "OPS_LIFECYCLE_PORT",
        "VERCEL_AUTOMATION_BYPASS_SECRET",
        "LIFECYCLE_DATABASE_URL",
    ],
)
def test_mixed_configuration(identity, monkeypatch, field):
    monkeypatch.setenv(field, "wrong")
    with pytest.raises(RuntimeError):
        lifecycle.transport()


async def test_preview_transport(identity, monkeypatch):
    seen = []

    def check(request):
        assert str(request.url) == SERVICE + PATH
        assert request.headers["x-vercel-trusted-oidc-idp-token"] == "fake.test.token"
        assert "cookie" not in request.headers and "authorization" not in request.headers
        sig = base64.b64decode(request.headers["x-cp-signature"])
        identity.public_key().verify(sig, signing_input(SERVICE, request.content))
        from cryptography.exceptions import InvalidSignature

        with pytest.raises(InvalidSignature):
            identity.public_key().verify(sig, signing_input(STAFF, request.content))
        seen.append(True)
        if len(seen) == 1:
            return httpx.Response(307, headers={"location": "https://wrong.invalid"})
        return httpx.Response(200, json={"customers": [], "more": False})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(check), **kwargs),
    )
    args = ({"id": uuid4(), "role": "support"}, Directory(action="directory"))
    for tokens in [[], ["fake.test.token"] * 2, ["malformed"]]:
        with pytest.raises(ValueError):
            await lifecycle.send(*args, tokens)
    with pytest.raises(httpx.HTTPStatusError):
        await lifecycle.send(*args, ["fake.test.token"])
    assert not (await lifecycle.send(*args, ["fake.test.token"])).customers
    assert len(seen) == 2


def test_isolated_service(identity, monkeypatch, tmp_path):
    for k in list(os.environ):
        if k.startswith("OPS_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("VERCEL_PROJECT_ID", "prj_eSF0zfLs9dgLkyX1Bsqatehw4mKw")
    monkeypatch.setenv("LIFECYCLE_ORIGIN", SERVICE)
    monkeypatch.setenv("VERCEL_BRANCH_URL", SERVICE[8:])
    monkeypatch.setenv("LIFECYCLE_PUBLIC_KEY", identity.public_key().public_bytes_raw().hex())
    dsn = f"postgresql+asyncpg://{receiver.ROLE}:synthetic@{receiver.HOST}:5432/{receiver.DATABASE}"
    monkeypatch.setenv("LIFECYCLE_DATABASE_URL", dsn)
    out = tmp_path / "service"
    stage(out)
    assert len([p for p in out.rglob("*") if p.is_file()]) == 13
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            """
import sys
from index import app
import index
assert not hasattr(index, "application")
from fastapi.testclient import TestClient
assert [r.path for r in app.routes]==['/internal/v1/lifecycle']
assert not any(k.startswith(('console.ops','console.backend.platform','gateway','ledger.db')) for k in sys.modules)
with TestClient(app,base_url='https://cp-lifecycle-git-local-mvp-v1-rc-tle-error.vercel.app') as client:
    assert client.get('/ops').status_code==404
    assert client.post('/internal/v1/lifecycle').status_code==403
""",
        ],
        cwd=out,
        check=True,
    )
    for bad in (
        dsn + "?sslmode=disable",
        dsn.replace(receiver.ROLE, "neondb_owner"),
        dsn.replace(receiver.HOST, "localhost"),
        dsn.replace(receiver.DATABASE, "neondb"),
    ):
        monkeypatch.setenv("LIFECYCLE_DATABASE_URL", bad)
        with TestClient(receiver.application()) as client:
            r = client.post(PATH)
            assert r.status_code == 503 and "synthetic" not in r.text


def test_customer_preview_rejects_target_drift(identity, monkeypatch):
    from sqlalchemy.engine import URL

    from gateway import lifecycle_preflight as web
    from gateway import preview_preflight as shared
    from ledger.db import get_engine

    for name in list(os.environ):
        if name.startswith(("OPS_", "UPSTREAM_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv(
        "CONTROLPLANE_RECEIPT_SIGNING_KEY", base64.b64encode(secrets.token_bytes(32)).decode()
    )
    url = URL.create(
        "postgresql+asyncpg",
        username=web.ROLE,
        password="fixture",
        host=web.HOST,
        port=5432,
        database=web.DATABASE,
        query={"ssl": "verify-full"},
    )
    assert shared.applies(url)
    web.validate(url)
    assert get_engine(url.render_as_string(hide_password=False)).url == url
    for bad in [
        url.set(database="controlplane_governance_activation"),
        url.set(host="localhost"),
        url.set(username=receiver.ROLE),
        url.set(query={"ssl": "require"}),
    ]:
        with pytest.raises(ValueError):
            web.validate(bad)
    monkeypatch.setenv("VERCEL_ENV", "production")
    with pytest.raises(ValueError):
        web.validate(url)


def test_mvp_branch_and_origin_pins(identity, monkeypatch):
    from console.lifecycle_contract import preview
    from gateway import lifecycle_preflight as web

    assert BRANCH == web.BRANCH == "local/mvp-v1-rc"
    assert STAFF == "https://cp-ops-git-local-mvp-v1-rc-tle-error.vercel.app"
    assert SERVICE == "https://cp-lifecycle-git-local-mvp-v1-rc-tle-error.vercel.app"
    preview(STAFF)
    monkeypatch.setenv("VERCEL_GIT_COMMIT_REF", "feature/customer-lifecycle")
    with pytest.raises(RuntimeError):
        preview(STAFF)

def test_direct_upload_requires_project_and_exact_bound_domain(identity, monkeypatch):
    from console.lifecycle_contract import preview

    monkeypatch.delenv("VERCEL_BRANCH_URL")
    preview(STAFF)
    for key, bad in [("VERCEL_PROJECT_ID", "prj_eSF0zfLs9dgLkyX1Bsqatehw4mKw"),
                     ("OPS_ORIGIN", STAFF + ".example.invalid"),
                     ("VERCEL_BRANCH_URL", "wrong.vercel.app")]:
        with monkeypatch.context() as override:
            override.setenv(key, bad)
            with pytest.raises(RuntimeError):
                preview(STAFF)
