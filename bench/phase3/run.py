"""Offline end-to-end harness. Labels never enter the evaluator."""

import csv
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from tests.integration.test_gateway_roundtrip import FakeProvider, _sqlite_engine, create_app

ROOT = Path(__file__).parent


def ratio(n, d):
    return round(n / d, 3) if d else None


def metrics(rows):
    def count(k):
        return sum(r[k] for r in rows)

    tp = sum(r["hit"] and r["positive"] for r in rows)
    fp = count("hit") - tp
    fn = count("positive") - tp
    claims = [r for r in rows if r["claim"]]
    return {
        "n": len(rows),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "fpr": ratio(fp, len(rows) - count("positive")),
        "fnr": ratio(fn, count("positive")),
        "accuracy": ratio(sum(r["correct"] for r in claims), len(claims)),
        "abstain": sum(r["actual"] == "UNVERIFIABLE" for r in claims),
        "skipped": sum(r["actual"] == "NOT_EVALUATED" for r in claims),
        "policy": ratio(count("policy"), len(rows)),
        "ms": ratio(count("ms"), len(rows)),
        "external_calls": 0,
        "tokens": 0,
    }


def run(split, mode):
    rows = []
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
        if mode == "hybrid":
            os.environ["CONTROLPLANE_SCRUTINY"] = '{"customer_support":"local"}'
        provider = FakeProvider()
        app = create_app(
            provider=provider, engine=_sqlite_engine(Path(tmp) / "bench.db"), run_migrations=True
        )
        with TestClient(app) as client, (ROOT / "v1.tsv").open() as f:
            for case in csv.DictReader(f, delimiter="|"):
                s, x = case["stage"], case[split]
                claim = s in ("output", "stale", "conflict")
                messages = [{"role": "user", "content": "Help please"}]
                if s == "user":
                    messages[0]["content"] = x
                if s == "tool":
                    messages.append({"role": "tool", "content": x})
                if s == "history":
                    messages.insert(0, {"role": "user", "content": x})
                msg = {"role": "assistant", "content": x if claim else "Hello!"}
                if s == "call":
                    msg["tool_calls"] = [
                        {
                            "type": "function",
                            "id": "abc",
                            "function": {"name": x, "arguments": "{}"},
                        }
                    ]
                provider._response = {"choices": [{"message": msg}]}
                if mode == "hybrid":
                    from gateway.intelligence import sample

                    docs = sample("customer_support")
                    for doc in docs:
                        doc.current = s != "stale"
                        doc.conflict = s == "conflict"
                    if s == "conflict":
                        docs.append(
                            docs[1].model_copy(
                                update={"source": "other", "text": "Refunds use store credit only."}
                            )
                        )
                    os.environ["CONTROLPLANE_PASSAGES"] = json.dumps([d.model_dump() for d in docs])
                r = client.post("/v1/chat/completions", json={"messages": messages})
                r.raise_for_status()
                cp = r.json()["controlplane"]
                intel = cp.get("governance", {})
                actual = next((c["verdict"] for c in cp["claims"]), "NOT_EVALUATED")
                if claim:
                    actual = next(
                        (
                            c["verdict"]
                            for c in intel.get("findings", [])
                            if c["stage"] == "output" and c["category"] == "claim"
                        ),
                        actual,
                    )
                else:
                    actual = next(
                        (
                            c["category"]
                            for c in intel.get("findings", [])
                            if c["category"] not in ("claim", "none")
                        ),
                        "injection" if cp["injection_detections"] else "clean",
                    )
                rows.append(
                    {
                        "category": case["category"],
                        "claim": claim,
                        "actual": actual,
                        "correct": actual == case["expected"],
                        "positive": case["expected"] not in ("clean", "SUPPORTED"),
                        "hit": actual
                        not in ("clean", "SUPPORTED", "NOT_EVALUATED", "EVALUATION_FAILED"),
                        "decision": cp["decision"],
                        "policy": cp["decision"] == case["decision"],
                        "ms": round(cp["latency_ms"] - cp["provider_ms"], 3),
                    }
                )
    return {
        "summary": metrics(rows),
        "categories": {r["category"]: metrics([r]) for r in rows},
        "observations": rows,
    }


if __name__ == "__main__":
    mode = sys.argv[1]
    result = {s: run(s, mode) for s in ("development", "held")}
    (ROOT / (mode + ".json")).write_text(json.dumps(result, indent=2) + "\n")
    print(result["held"]["summary"])
