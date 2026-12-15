"""Exercise the real staff boundary against the disposable SCRAM/TLS lab."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from console.ops import core
from tests.integration.test_ops import ROOT, begin, enroll, verify
from tests.ops_lab import HEAD, JUST, ORIGIN, lab

pytestmark = pytest.mark.skipif(not os.getenv("OPS_TEST_PG_PORT"), reason="local PG only")
RETIRE = {**JUST, "reason": "offboarding"}


@pytest.fixture
def staff(tmp_path, monkeypatch):
    yield from lab(tmp_path, monkeypatch)


def invite(staff, identity=None, role="viewer"):
    cl = staff.client
    email = identity or next(iter(core.QA))
    ticket = (
        cl.post(ROOT + "staff", json={**JUST, "role": role, "email": email})
        .raise_for_status()
        .json()["ticket"]
    )
    row = next(r for r in cl.get(ROOT + "staff").json() if r["email"] == email)
    return ROOT + "staff/" + row["id"], ticket


@pytest.mark.parametrize("phase", ["pending", "enrolling", "active", "suspended"])
def test_terminal(staff, phase):
    cl = staff.client
    enroll(staff)
    me = cl.get(ROOT + "me").json()
    path, ticket = invite(staff)
    with TestClient(staff.app, base_url=ORIGIN, headers=HEAD) as other:
        if phase == "enrolling":
            challenge = begin(other, ticket).raise_for_status().json()
        if phase in {"active", "suspended"}:
            enroll(staff, other, ticket)
        if phase == "suspended":
            cl.post(path, json={**JUST, "revision": 3, "action": "suspend"}).raise_for_status()
            assert staff.sql(
                "SELECT factor IS NOT NULL AND password_hash IS NOT NULL AS kept FROM ops.staff WHERE state='suspended'"
            )[0]["kept"]
        rev = {"pending": 1, "enrolling": 2, "active": 3, "suspended": 4}[phase]
        data = {**RETIRE, "revision": rev}
        endpoint = path + "/retire"
        assert cl.post(endpoint, json={**data, "revision": rev + 1}).status_code == 409
        for bad in [
            {"reason": "access_review"},
            {"confirm": False},
            {"reference": ""},
            {"synthetic": True},
        ]:
            assert cl.post(endpoint, json={**data, **bad}).status_code == 422
        with ThreadPoolExecutor(2) as pool:
            assert list(pool.map(lambda _: cl.post(endpoint, json=data).status_code, range(2))) == [
                200,
                200,
            ]
        assert cl.post(endpoint, json={**data, "reference": "TEST-99"}).status_code == 409
        assert other.get(ROOT + "me").status_code == 401
        if phase == "enrolling":
            assert verify(other, challenge, staff.clock[0]).status_code == 401
        if phase == "pending":
            assert begin(other, ticket).status_code == 401
        for version in (rev, -rev):
            assert cl.post(
                path, json={**JUST, "action": "restore", "revision": version}
            ).status_code in (409, 422)
        with pytest.raises(ValueError):
            staff.issue("recover", next(iter(core.QA)))
    uid = core.QA[next(iter(core.QA))][0]
    assert staff.sql(
        """SELECT state='suspended' AND revision=$2 AND last_step=-1
        AND password_hash IS NULL AND factor IS NULL AND deadline IS NULL AND ticket IS NULL
        AND NOT EXISTS (SELECT FROM ops.sessions WHERE staff_id=$1) AS erased
        FROM ops.staff WHERE id=$1""",
        uid,
        -rev,
    )[0]["erased"]
    events = staff.sql("SELECT * FROM ops.audit ORDER BY seq")
    assert core.verify(events)
    assert [
        (e["actor"], e["subject"], e["reason"]) for e in events if e["action"] == "retire_qa"
    ] == [(me["id"], str(uid), "offboarding QA-123")]
    assert cl.get(ROOT + "me").json() == me


@pytest.mark.parametrize("role", ["viewer", "support", "provisioning_admin"])
def test_retirement_boundary(staff, role):
    cl = staff.client
    enroll(staff)
    path, ticket = invite(staff, "ordinary@example.invalid", role)
    target, _ = invite(staff)
    data = {**RETIRE, "revision": 1}
    with TestClient(staff.app, base_url=ORIGIN, headers=HEAD) as other:
        assert other.post(target + "/retire", json=data).status_code == 401
        enroll(staff, other, ticket)
        assert other.post(target + "/retire", json=data).status_code == 403
        for uid in (cl.get(ROOT + "me").json()["id"], str(uuid4()), path.split("/")[-1]):
            assert (
                cl.post(ROOT + "staff/" + uid + "/retire", json={**data, "revision": 3}).status_code
                == 403
            )
        # Ordinary suspension and restoration remain unchanged.
        cl.post(path, json={**JUST, "action": "suspend", "revision": 3}).raise_for_status()
        cl.post(path, json={**JUST, "action": "restore", "revision": 4}).raise_for_status()
    assert core.verify(staff.sql("SELECT * FROM ops.audit ORDER BY seq"))


def test_rollback(staff, monkeypatch):
    cl = staff.client
    enroll(staff)
    path, ticket = invite(staff)
    with TestClient(staff.app, base_url=ORIGIN, headers=HEAD) as other:
        enroll(staff, other, ticket)
        before = cl.get(ROOT + "staff").json()

        async def fail(*_):
            raise RuntimeError("synthetic audit failure")

        monkeypatch.setattr(core, "audit", fail)
        assert cl.post(path + "/retire", json={**RETIRE, "revision": 3}).status_code == 503
        assert before == cl.get(ROOT + "staff").json()
        assert other.get(ROOT + "me").status_code == 200


def test_six_denials_and_retirement(staff):
    from contextlib import ExitStack

    from console.ops.api import Update

    cl = staff.client
    enroll(staff)
    principal = cl.get(ROOT + "me").json()
    fixtures = []

    def directory():
        return cl.get(ROOT + "staff").raise_for_status().json()

    def audit():
        return staff.sql("SELECT * FROM ops.audit ORDER BY seq")

    with ExitStack() as stack:
        try:
            for email, (uid, role) in core.QA.items():
                path, ticket = invite(staff, email, role)
                client = stack.enter_context(TestClient(staff.app, base_url=ORIGIN, headers=HEAD))
                enroll(staff, client, ticket)
                me = client.get(ROOT + "me").raise_for_status().json()
                assert me["id"] == str(uid) and me["role"] == role and me["id"] != principal["id"]
                fixtures.append((client, me, path))
            before = directory()
            initial = audit()
            assert core.verify(initial)
            for i, (client, me, path) in enumerate(fixtures):
                _, peer, peer_path = fixtures[(i + 1) % len(fixtures)]
                for url, body in [
                    (path, {"action": "role", "role": core.ADMIN, "revision": me["revision"]}),
                    (peer_path, {"action": "suspend", "revision": peer["revision"]}),
                ]:
                    data = {**JUST, **body}
                    Update.model_validate(data)
                    previous = audit()[-1]
                    response = client.post(url, json=data)
                    assert response.status_code == 403 and response.json() == {
                        "detail": "Security administrator required."
                    }
                    event = audit()[-1]
                    assert event["action"] == "access_denied.change" and event["actor"] == me["id"]
                    assert event["previous"] == previous["hash"] and directory() == before
            assert len(audit()) == len(initial) + 6
        finally:
            for client, me, path in fixtures:
                cl.post(
                    path + "/retire", json={**RETIRE, "revision": me["revision"]}
                ).raise_for_status()
                assert client.get(ROOT + "me").status_code == 401
        assert cl.get(ROOT + "me").json() == principal
        events = audit()
        assert core.verify(events)
        assert len([e for e in events if e["action"] == "retire_qa"]) == 3
        print("Local chain", len(events), events[-1]["hash"])


def test_isolated_admin_and_invitations(tmp_path, monkeypatch):
    from console.ops import preflight

    assert preflight.QA_ONLY
    assert preflight.DATABASE == "controlplane_ops_qa"
    for db, role in [
        ("controlplane_internal_operations", "cp_ops_qa_preview"),
        ("controlplane_ops_qa", "cp_ops_preview"),
    ]:
        with pytest.raises(RuntimeError):
            preflight.endpoint(f"postgresql://{role}:example@{preflight.HOST}/{db}", preflight.ROLE)
    for staff in lab(tmp_path, monkeypatch, general=False):
        with pytest.raises(ValueError):
            staff.issue(email="other@example.invalid")
        enroll(staff)
        assert (
            staff.client.post(
                ROOT + "staff",
                json={**JUST, "email": "ordinary@example.invalid", "role": "security_admin"},
            ).status_code
            == 403
        )
        for email, (_, role) in core.QA.items():
            path, _ = invite(staff, email, role)
            staff.client.post(path + "/retire", json={**RETIRE, "revision": 1}).raise_for_status()
        assert core.verify(staff.sql("SELECT * FROM ops.audit ORDER BY seq"))
