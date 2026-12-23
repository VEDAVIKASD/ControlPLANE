"""Real local TLS, separate PostgreSQL grants and synthetic ledger records only."""

import asyncio
import base64
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from console.ops import core
from tests.integration.test_lifecycle import CHANGE, create, directory
from tests.integration.test_ops import ROOT, enroll
from tests.ops_lab import HEAD, JUST, ORIGIN

pytest_plugins = ["tests.integration.test_lifecycle"]
pytestmark = pytest.mark.skipif(not os.getenv("OPS_TEST_PG_PORT"), reason="local PostgreSQL only")
MON = ROOT + "monitor"
INC = ROOT + "incidents"
OK = {"reference": "OPS-51", "confirm": True}


def read(cl, **scope):
    return (
        cl.post(MON, json={"action": "workspace_metrics" if scope else "overview", **scope})
        .raise_for_status()
        .json()["snapshot"]
    )


def test_metrics(env, live, monkeypatch):
    cl = env.client
    assert read(cl)["requests"] == 0
    north = cl.post(CHANGE, json=create("north")).json()
    south = cl.post(
        CHANGE,
        json={
            **create("south", "south@example.test"),
            "organization": "South",
            "workspace": "East",
        },
    ).json()
    assert len(directory(cl, "East")) == 1

    def scope(r):
        return {k: r[k] for k in ["workspace", "account"]}

    assert (
        cl.post(
            MON,
            json={
                "action": "workspace_metrics",
                "account": north["account"],
                "workspace": south["workspace"],
            },
        ).status_code
        == 409
    )
    assert cl.post(MON, json={"action": "overview", "extra": "hidden"}).status_code == 422
    live.sql(
        """UPDATE platform_workspaces SET provider_secret='do-not-export' WHERE id=$1""",
        north["workspace"],
    )
    live.sql(
        """INSERT INTO audit_events(request_id,tenant_id,policy_name,decision,latency_ms,claim_text,action,hash,prev_hash)
    SELECT 'req-'||n,$1,'private-policy',CASE WHEN n=1 THEN 'ERROR' WHEN n=2 THEN 'BLOCK' WHEN n=3 THEN 'MODIFY' WHEN n<=6 THEN 'ESCALATE' ELSE 'ALLOW' END,
    n,'do-not-export',jsonb_build_object('http_dispatches',1,'failed_dispatches',CASE WHEN n=1 THEN 1 ELSE 0 END,
    'provider_ms',n,'error_code',CASE WHEN n=1 THEN 'provider_read_timeout' END,
    'upstream_diagnostics','do-not-export','usage','{"total_tokens":4}'::jsonb,
    'governance','{"input_ms":1,"retrieval_ms":0,"deterministic_ms":3,"output_ms":2,"tokens":5,"evaluator_dispatches":2,"failed_evaluator_dispatches":0,"stages":[{"name":"Receipt availability","state":"available"}],"findings":[]}'::jsonb),
    lpad(n::text,64,'0'),'broken' FROM generate_series(1,100) n""",
        north["workspace"],
    )
    live.sql(
        """INSERT INTO audit_events(kind,request_id,tenant_id,policy_name,decision,action,hash,prev_hash) VALUES
      ('human_review','r1',$1,'x','ALLOW','{"reviewed_request_id":"req-4","agree":true}','r1','broken'),
      ('human_review','r2',$2,'x','ALLOW','{"reviewed_request_id":"req-5","agree":false}','r2','broken'),
      ('request','r3',$2,'x','ALLOW','{}','r3','broken')""",
        north["workspace"],
        south["workspace"],
    )
    a = read(cl, **scope(north))
    assert a["requests"] == 100 and a["pending"] == 2 and a["connected"] == 1
    assert a["handler"] == {"samples": 100, "p50": 50, "p95": 95, "p99": 99}
    assert a["governance"]["p95"] == 6 and a["signing"] == 100
    assert (a["generation"], a["evaluations"], a["generation_tokens"], a["evaluator_tokens"]) == (
        100,
        200,
        400,
        500,
    )
    assert a["timeouts"] == a["generation_failed"] == a["errors"] == 1
    assert a["trend"][-1]["interventions"] == 5 and len(a["trend"]) == 7
    assert a["history"][0]["action"] == "provision"
    b = read(cl, **scope(south))
    assert b["requests"] == 1 and b["pending"] == 0 and b["handler"]["p50"] is None
    overview = read(cl)
    assert overview["organizations"] == overview["workspaces"] == overview["onboarding"] == 2
    assert overview["linked"] is False and overview["generation_tokens"] is None
    for sentinel in [
        "do-not-export",
        "private-policy",
        "example.test",
        "req-4",
        "upstream_diagnostics",
    ]:
        assert sentinel not in str([a, b, overview])
    monkeypatch.setenv("OPS_THRESHOLD_TIMEOUTS", "1")
    for _ in range(2):
        items = cl.post(INC + "/scan", json=OK).raise_for_status().json()
        assert sorted(i["rule"] for i in items) == ["broken_link", "timeouts"]
    item = next(i for i in items if i["rule"] == "timeouts")
    for action, reason in [("acknowledge", "investigating"), ("resolve", "verified_recovery")]:
        item = (
            cl.post(
                INC + "/change",
                json={
                    **OK,
                    "action": action,
                    "reason": reason,
                    "incident": item["id"],
                    "revision": item["revision"],
                },
            )
            .raise_for_status()
            .json()[0]
        )
    for limit, count in [(1, 2), (2, 2), (1, 3)]:
        monkeypatch.setenv("OPS_THRESHOLD_TIMEOUTS", str(limit))
        assert len(cl.post(INC + "/scan", json=OK).raise_for_status().json()) == count
    monkeypatch.setenv("OPS_LIFECYCLE_PORT", "1")
    assert read(cl) is None
    assert cl.post(INC + "/scan", json=OK).status_code == 503
    assert len(cl.get(INC).json()["incidents"]) == 3


def test_incident_access(env, live):
    cl = env.client
    cmd = {
        **OK,
        "action": "open",
        "severity": "high",
        "service": "gateway",
        "reason": "service_disruption",
    }
    with TestClient(env.app, base_url=ORIGIN, headers=HEAD) as other:
        assert (
            other.get(INC).status_code
            == other.post(MON, json={"action": "overview"}).status_code
            == 401
        )
        ticket = cl.post(
            ROOT + "staff", json={**JUST, "role": "viewer", "email": "viewer@example.test"}
        ).json()["ticket"]
        enroll(env, other, ticket)
        assert read(other)["workspaces"] == 0
        assert (
            other.post(
                MON,
                json={
                    "action": "workspace_metrics",
                    "account": str(uuid4()),
                    "workspace": str(uuid4()),
                },
            ).status_code
            == 403
        )
        for path, body in [("scan", OK), ("change", cmd)]:
            assert other.post(INC + "/" + path, json=body).status_code == 403

    def post(body):
        return cl.post(INC + "/change", json=body)

    assert post({**cmd, "confirm": False}).status_code == 422
    item = post(cmd).raise_for_status().json()[0]
    assert post(cmd).status_code == 409
    ack = {
        **OK,
        "action": "acknowledge",
        "incident": item["id"],
        "revision": item["revision"],
        "reason": "investigating",
    }
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(post, [ack, ack]))
    assert sorted(r.status_code for r in results) == [200, 409]
    rev = cl.get(INC).json()["incidents"][0]["revision"]
    closed = post(
        {**ack, "action": "resolve", "revision": rev, "reason": "verified_recovery"}
    ).json()[0]
    assert closed["status"] == "resolved" and len(closed["history"]) == 3
    assert core.verify(env.sql("SELECT * FROM ops.audit ORDER BY seq"))


def test_integrity(env, live, monkeypatch):
    import hashlib
    from types import SimpleNamespace

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from ledger.audit import GENESIS_HASH, AuditRecord, _canonical_payload
    from ledger.integrity import check
    from ledger.receipt import sign_receipt

    record = AuditRecord(request_id="rc", tenant_id=str(uuid4()), policy_name="x", decision="BLOCK")
    digest = hashlib.sha256(_canonical_payload(record, GENESIS_HASH).encode()).hexdigest()
    live.sql(
        """INSERT INTO audit_events(request_id,tenant_id,policy_name,decision,hash,prev_hash)
      VALUES ('rc',$1,'x','BLOCK',$2,$3)""",
        record.tenant_id,
        digest,
        GENESIS_HASH,
    )
    key = Ed25519PrivateKey.generate()
    monkeypatch.setenv(
        "CONTROLPLANE_RECEIPT_SIGNING_KEY", base64.b64encode(key.private_bytes_raw()).decode()
    )
    receipt = sign_receipt(SimpleNamespace(**vars(record), hash=digest))
    monkeypatch.delenv("CONTROLPLANE_RECEIPT_SIGNING_KEY")
    assert read(env.client)["integrity"] is None
    for sig, expected in [(receipt, 1), ({**receipt, "signature": "AA=="}, 0)]:
        asyncio.run(check(live.verifier, key.public_key(), [sig]))
        report = read(env.client)["integrity"]
        assert report["valid_chain"] and report["matched"] == expected
        assert "rc" not in str(report)
    items = env.client.post(INC + "/scan", json=OK).raise_for_status().json()
    assert [i["rule"] for i in items] == ["receipt_mismatch"]


def test_telemetry_failures(env, live):
    cl = env.client
    wid = cl.post(CHANGE, json=create("north")).json()["workspace"]
    live.sql(
        """INSERT INTO audit_events(request_id,tenant_id,policy_name,decision,action,hash,prev_hash,created_at)
      SELECT n::text,$1,'test','ERROR',
        '{"http_status":429,"http_dispatches":1,"failed_dispatches":1,"governance":{"failed_evaluator_dispatches":1,"stages":[{"name":"Evidence retrieval","state":"failed"},{"name":"Receipt availability","state":"unavailable"}],"findings":[{"verdict":"EVALUATION_FAILED"}]}}'::jsonb,
        n::text,'broken',now()-CASE WHEN n=1 THEN interval '0' ELSE interval '8 days' END
        FROM generate_series(1,2) n""",
        wid,
    )
    s = read(cl)
    assert s["requests"] == s["limited"] == s["provider_errors"] == s["assessment_failed"] == 1
    assert s["enforcement_failed"] == s["unsigned"] == s["eval_failed"] == 1
    assert s["evaluator_tokens"] is None and s["generation_tokens"] is None
    assert {i["rule"] for i in cl.post(INC + "/scan", json=OK).raise_for_status().json()} == {
        "enforcement_failed",
        "unsigned",
        "broken_link",
    }


def test_monitor_forwards_preview_identity(env, live, monkeypatch):
    from console.ops import lifecycle

    original = lifecycle.send
    observed = []

    async def observe(actor, command, tokens=()):
        observed.append(list(tokens))
        return await original(actor, command, tokens)

    monkeypatch.setattr(lifecycle, "send", observe)
    response = env.client.post(
        MON, json={"action": "overview"}, headers={"x-vercel-oidc-token": "fixture.test.only"}
    ).raise_for_status()
    assert observed == [["fixture.test.only"]]
    assert response.json()["snapshot"]["requests"] == 0
    assert "fixture.test.only" not in response.text
