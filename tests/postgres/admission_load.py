"""Opt-in disposable two-gateway load rehearsal. Run via tests/ops-postgres.sh."""

import asyncio
import copy
import math
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from ledger import checkpoint, receipt
from tests.integration.test_gateway_roundtrip import FAKE_UPSTREAM_RESPONSE
from tests.integration.test_hardening import BODY, PATH, signing

pytest_plugins = ["tests.integration.test_lifecycle"]


@pytest.mark.skipif(not os.getenv("OPS_TEST_PG_PORT"), reason="disposable cluster only")
def test_two_gateways(live, monkeypatch):
    class Local:
        async def chat_completion(self, payload):
            await asyncio.sleep(0.005)
            return copy.deepcopy(FAKE_UPSTREAM_RESPONSE)

    public = signing(monkeypatch)
    monkeypatch.setenv("CP_KEY_RPM", "24")
    monkeypatch.setenv("CP_CONCURRENCY", "8")

    def replica():
        return TestClient(create_app(engine=live.new_gateway_engine(), provider=Local()))

    with replica() as first, replica() as second:

        def submit(i):
            start = time.monotonic()
            res = (first, second)[i % 2].post(
                PATH, json={**BODY, "max_tokens": 128}, headers={"Idempotency-Key": f"load-{i}"}
            )
            return res.status_code, (time.monotonic() - start) * 1000

        start = time.monotonic()
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(submit, range(48)))
        elapsed = time.monotonic() - start
        counts = Counter(status for status, _ in results)
        assert counts == {200: 24, 429: 24}
        winner = next(i for i, (status, _) in enumerate(results) if status == 200)
        assert (
            second.post(
                PATH,
                json={**BODY, "max_tokens": 128},
                headers={"Idempotency-Key": f"load-{winner}"},
            ).status_code
            == 409
        )
        latencies = sorted(ms for status, ms in results if status == 200)
        print(
            "requests",
            len(results),
            "seconds",
            round(elapsed, 2),
            "successful p50/p95 ms",
            [round(latencies[math.ceil(len(latencies) * q) - 1]) for q in (0.50, 0.95)],
        )
    claim = asyncio.run(
        checkpoint.measure(live.verifier, "load", receipts={receipt.kid(public): public})
    )
    assert claim["count"] >= 24
    assert live.sql("SELECT count(*) n FROM cp_signed_receipts WHERE event_id>$1", 0)[0]["n"] == 24
