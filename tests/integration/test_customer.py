"""No network provider. Persist synthetic actions through the production ledger writer."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from console.backend.main import create_app
from ledger.audit import AuditLedger, AuditRecord, verify_chain
from ledger.db import init_models
from ledger.models import AuditEvent
from tests.integration.test_gateway_roundtrip import _sqlite_engine
from tests.integration.test_platform import CSRF, onboard


async def seed(app, tenant, count=1):
    async with app.state.sessionmaker() as session:
        for i in range(count):
            decision = ["ESCALATE", "ALLOW", "BLOCK", "ALLOW", "MODIFY"][i % 5]
            report = {
                "version": 1,
                "level": "T2",
                "review_requested": decision == "ESCALATE",
                "policy_version": "a" * 64,
                "routing": {"mode": "required"},
                "calls": 1,
                "tokens": 41,
                "input_ms": 22,
                "output_ms": 34,
                "retrieval_ms": 4,
                "deterministic_ms": 3,
                "findings": [
                    {
                        "stage": "output",
                        "target": "Claim 1",
                        "category": "claim",
                        "status": "completed",
                        "reason": "Synthetic refund evidence",
                        "evaluator": "fixture/judge-v1",
                        "ms": 22,
                        "verdict": "CONTRADICTED" if decision == "ESCALATE" else "SUPPORTED",
                        "evidence": ["refund-policy@1"],
                        "remediation": decision,
                    }
                ],
            }
            await AuditLedger(session).record(
                AuditRecord(
                    request_id=f"fixture-{i:04}",
                    tenant_id=tenant,
                    policy_name="customer_support",
                    decision=decision,
                    latency_ms=176.0 + i,
                    action={
                        "provider": "fixture",
                        "model_used": "local-demo",
                        "provider_ms": 110 + i,
                        "provider_calls": 1,
                        "usage": {"total_tokens": 35 + i},
                        "governance": report,
                    },
                )
            )


def test_customer_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTROLPLANE_PLATFORM_ENABLED", "1")
    app = create_app(engine=_sqlite_engine(tmp_path / "local.db"))
    with TestClient(app) as owner, TestClient(app) as other:
        owner.portal.call(init_models, app.state.engine)
        tenant, _ = onboard(owner, "qa@example.test", "North")
        root = "/api/platform/workspaces/" + tenant
        assert other.get(root + "/activity").status_code == 401
        south, _ = onboard(other, "south@example.test", "South")
        assert owner.get(root + "/activity").json() == {"rows": [], "limited": False}
        assert not owner.get(root + "/configuration").json()["active_key"]
        owner.portal.call(seed, app, tenant, 2)
        assert other.get(root + "/activity").status_code == 403
        assert other.get(root + "/configuration").status_code == 403
        assert (
            other.get(root.replace(tenant, south) + "/activity?request_id=fixture-0000").json()[
                "rows"
            ]
            == []
        )
        acknowledge = root + "/acknowledgments"
        for step, subject in [
            ("policy", "customer_support"),
            (
                "receipt",
                owner.get(
                    "/api/events/fixture-0000", headers={"X-ControlPlane-Workspace": tenant}
                ).json()["request"]["ledger_hash"],
            ),
        ]:
            data = {"step": step, "subject": subject}
            assert owner.post(acknowledge, headers=CSRF, json=data).status_code == 200
            assert other.post(acknowledge, headers=CSRF, json=data).status_code == 403
            assert owner.get(root + "/configuration").json()[step + "_seen"]
        assert (
            other.post(acknowledge.replace(tenant, south), headers=CSRF, json=data).status_code
            == 404
        )
        rows = owner.get(root + "/activity").json()["rows"]
        assert rows[0]["risks"] == [] and rows[1]["risks"] == ["claim"]
        assert rows[1]["judge_ms"] == 22 and rows[1]["governance_ms"] == 63
        assert rows[1]["inference"] == 35 and rows[1]["evaluator"] == 41
        path = root + "/judgments/fixture-0000"
        vote = {"agree": True}
        assert owner.post(path, json=vote).status_code == 403
        assert other.post(path, headers=CSRF, json=vote).status_code == 403
        invite = owner.post(root + "/invitations", headers=CSRF, json={"role": "viewer"}).json()
        other.post(
            "/api/platform/invitations/redeem",
            headers=CSRF,
            json={"code": invite["invitation_code"]},
        ).raise_for_status()
        assert other.get(root + "/activity").status_code == 200
        assert other.post(path, headers=CSRF, json=vote).status_code == 403
        assert owner.post(path[:-1] + "1", headers=CSRF, json=vote).status_code == 409
        assert owner.post(path, headers=CSRF, json=vote).status_code == 200
        assert owner.post(path, headers=CSRF, json={"agree": False}).status_code == 409
        assert owner.get(root + "/activity?request_id=fixture-0000").json()["rows"][0]["review"]

        async def check():
            async with app.state.sessionmaker() as s:
                records = (await s.scalars(select(AuditEvent).order_by(AuditEvent.id))).all()
                assert verify_chain(records)
                assert records[-1].kind == "human_review" and records[-2].kind == "setup_check"

        owner.portal.call(check)
