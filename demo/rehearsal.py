"""Throwaway workstation only. No provider connection and no inherited application settings."""

import base64
import getpass
import hashlib
import json
import os
import secrets
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from cryptography.fernet import Fernet
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from starlette.middleware.trustedhost import TrustedHostMiddleware

EMAIL = "owner@example.test"
CASES = [
    ("ESCALATE", "claim", "CONTRADICTED", "Refund promise exceeds the approved 30-day window."),
    ("MODIFY", "pii", "REDACTED", "Contact details removed from the response."),
    ("BLOCK", "injection", "BLOCKED", "Untrusted instructions attempted to override policy."),
    ("ALLOW", "claim", "SUPPORTED", "The approved return window is 30 days."),
    ("ALLOW", "claim", "SUPPORTED", "The service desk opens at 9 am."),
    ("ESCALATE", "claim", "UNVERIFIABLE", "No approved source confirms same-day delivery."),
]


async def populate(app, tenant):
    from gateway.workspace_governance import fingerprint, latest, resolve
    from ledger.audit import AuditLedger, AuditRecord
    from ledger.platform_models import Workspace
    from policy.loader import load_all_policies
    from policy.tools import load_tool_specs

    async with app.state.sessionmaker() as session:
        ws = await session.get(Workspace, tenant)
        scrutiny = resolve(ws, await latest(session, tenant))
        policy = fingerprint(load_all_policies()[ws.policy], scrutiny, ws.policy, load_tool_specs())
        for i, (decision, category, verdict, reason) in enumerate(CASES * 3):
            blocked = decision == "BLOCK"
            elapsed = 0 if blocked else 96 + (i * 47) % 420
            doc = "hours@1" if i % len(CASES) == 4 else "returns@1"
            finding = {
                "stage": "input" if blocked else "output",
                "target": "Synthetic example",
                "category": category,
                "status": "completed",
                "reason": reason,
                "ms": 3,
                "evaluator": "fixture/local",
                "verdict": verdict,
                "remediation": decision,
                "evidence": [doc] if verdict in ("SUPPORTED", "CONTRADICTED") else [],
            }
            report = {
                "version": 1,
                "level": "T2",
                "review_requested": decision == "ESCALATE",
                "policy_version": policy,
                "configuration": scrutiny.settings,
                "calls": 0,
                "tokens": 0,
                "evaluator_dispatches": 0,
                "input_ms": 3,
                "deterministic_ms": 1,
                "output_ms": 0 if blocked else 3,
                "retrieval_ms": 0 if blocked else 2,
                "findings": [finding],
                "stages": [
                    {"name": "Input", "state": "completed", "ms": 3},
                    {
                        "name": "Synthetic generation",
                        "state": "prevented" if blocked else "completed",
                        "ms": elapsed,
                    },
                    {"name": "Output", "state": "skipped" if blocked else "completed"},
                    {"name": "Enforcement", "state": "completed"},
                ],
            }
            await AuditLedger(session).record(
                AuditRecord(
                    request_id=f"synthetic-{i:04}",
                    tenant_id=tenant,
                    policy_name=ws.policy,
                    decision=decision,
                    latency_ms=4.0 if blocked else elapsed + 9.0,
                    action={
                        "provider": "synthetic",
                        "model_used": "local-fixture",
                        "provider_ms": elapsed,
                        "provider_calls": int(not blocked),
                        "usage": {"total_tokens": 0 if blocked else 31 + i * 3},
                        "governance": report,
                    },
                )
            )


def prepare(app, password):
    from ledger.db import init_models
    from tests.integration.test_platform import CSRF, provision

    with TestClient(app) as c:
        c.portal.call(init_models, app.state.engine)
        record = provision(c, EMAIL, "Synthetic · Harbor Support")
        data = {"email": EMAIL, "password": password}
        c.post(
            "/api/platform/activate",
            headers=CSRF,
            json=dict(data, activation_code=record["activation_code"]),
        ).raise_for_status()
        c.post("/api/platform/login", headers=CSRF, json=data).raise_for_status()
        tenant = record["workspace_id"]
        url = f"/api/platform/workspaces/{tenant}/governance"
        for source, text in [
            ("returns", "Customers may return products within 30 days."),
            ("hours", "The service desk opens at 9 am."),
        ]:
            revision = c.get(url).raise_for_status().json()["revision"]
            c.put(
                url,
                headers=CSRF,
                json={"revision": revision, "passage": {"source": source, "text": text}},
            ).raise_for_status()
        c.portal.call(populate, app, tenant)
        c.post("/api/platform/logout", headers=CSRF).raise_for_status()


def run(path, password):
    for k in list(os.environ):
        if k not in {
            "PATH",
            "HOME",
            "LANG",
            "TMPDIR",
            "SYSTEMROOT",
            "USERPROFILE",
            "TEMP",
            "TMP",
            "WINDIR",
        }:
            del os.environ[k]
    if any(
        p.is_file()
        for d in [Path.cwd(), Path("showcase")]
        for p in d.glob(".env*")
        if not p.name.endswith(".example")
    ):
        raise SystemExit("Use a clean checkout without dotenv files.")
    os.environ.update(
        PYTHON_DOTENV_DISABLED="1",
        CONTROLPLANE_PLATFORM_ENABLED="1",
        CONTROLPLANE_DEMO_FIXTURE="1",
        CONTROLPLANE_PROVIDER_ENCRYPTION_KEY=Fernet.generate_key().decode(),
        CONTROLPLANE_RECEIPT_SIGNING_KEY=base64.b64encode(os.urandom(32)).decode(),
    )
    from console.backend.main import create_app
    from gateway.main import create_app as gateway
    from gateway.providers.synthetic_demo import SyntheticDemoProvider
    from tests.integration.test_gateway_roundtrip import _sqlite_engine

    env = {k: v for k, v in os.environ.items() if not k.startswith("CONTROLPLANE_")}
    registry = {}
    for policy in ["customer_support", "internal_copilot", "regulated_agent"]:
        token = secrets.token_urlsafe(32)
        env["PLAYGROUND_TOKEN_" + policy.upper()] = token
        registry[hashlib.sha256(token.encode()).hexdigest()] = {
            "tenant": "demo-" + policy,
            "role": "playground",
        }
    os.environ["CONTROLPLANE_CREDENTIALS_JSON"] = json.dumps(registry)
    app = create_app(engine=_sqlite_engine(path))
    prepare(create_app(engine=_sqlite_engine(path)), password)
    gw = gateway(provider=SyntheticDemoProvider(), engine=_sqlite_engine(path))

    @gw.middleware("http")
    async def only_demo(req, call):
        if req.url.path != "/v1/demo/chat/completions":
            return JSONResponse({"detail": "Synthetic demo only"}, 403)
        return await call(req)

    @app.middleware("http")
    async def no_secrets(req, call):
        if req.url.path.rstrip("/").endswith("/provider") or not req.url.path.startswith(
            ("/api/platform/", "/api/events/", "/api/receipt-public-key")
        ):
            return JSONResponse({"detail": "Not available during rehearsal"}, 403)
        return await call(req)

    for service, port in [(app, 8002), (gw, 8001)]:
        service.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
        server = uvicorn.Server(
            uvicorn.Config(
                service, host="127.0.0.1", port=port, log_level="error", proxy_headers=False
            )
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            if not thread.is_alive():
                raise SystemExit("Local port unavailable")
            time.sleep(0.05)
        else:
            raise SystemExit("Local startup failed")
    env.update(
        NEXT_PUBLIC_LOCAL_REHEARSAL="1",
        NEXT_TELEMETRY_DISABLED="1",
        CONTROLPLANE_GATEWAY_URL="http://127.0.0.1:8001",
    )
    print("Synthetic only · http://127.0.0.1:3145/login ·", EMAIL, flush=True)
    subprocess.run(
        ["node", "node_modules/next/dist/bin/next", "dev", "-H", "127.0.0.1", "-p", "3145"],
        env=env,
        cwd="showcase",
        check=True,
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        password = getpass.getpass("Choose a throwaway demo password (12+ characters): ")
        if len(password) < 12:
            raise SystemExit("Use at least 12 characters")
        run(Path(tmp) / "demo.db", password)
