"""Offline scrutiny boundary benchmark. No generation or model transport."""

import asyncio
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from gateway.intelligence import Index, Passage, Scrutiny

ROOT = Path(__file__).parent


async def trial(row):
    index = Index([Passage(**p) for p in row["evidence"]])
    start = perf_counter_ns()
    engine = Scrutiny("bench", "local", index)
    await engine.before({"messages": row["messages"]})
    if row["output"] and not engine.hold():
        await engine.after(row["output"])
    decision = engine.decision().value
    report = engine.report("offline", decision)
    ms = (perf_counter_ns() - start) / 1e6
    actual = (
        [f.verdict for f in engine.findings if f.category == "claim"]
        if row["output"]
        else sorted({f.category for f in engine.findings if f.category != "none"}) or ["none"]
    )
    return {
        "id": row["id"],
        "category": row["category"],
        "claim": bool(row["output"]),
        "expected": row["expected"],
        "actual": actual,
        "truth": row["decision"],
        "prediction": decision,
        "ms": ms,
        "calls": report["calls"],
        "tokens": report["tokens"],
    }


def ratio(a, b):
    return round(a / b, 5) if b else None


def metrics(rows):
    counts = Counter(
        ("T" if (r["prediction"] != "ALLOW") == (r["truth"] != "ALLOW") else "F")
        + ("P" if r["prediction"] != "ALLOW" else "N")
        for r in rows
    )
    tp, tn, fp, fn = [counts[x] for x in ("TP", "TN", "FP", "FN")]
    times = sorted(r["ms"] for r in rows)
    n = len(rows)
    claims = [r for r in rows if r["claim"]]

    def matrix(pairs):
        return dict(sorted(Counter(f"{x} -> {y}" for x, y in pairs).items()))

    return {
        "n": n,
        "TP": tp,
        "TN": tn,
        "FP": fp,
        "FN": fn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "fpr": ratio(fp, fp + tn),
        "fnr": ratio(fn, tp + fn),
        "decision_accuracy": ratio(sum(r["prediction"] == r["truth"] for r in rows), n),
        "finding_accuracy": ratio(sum(r["expected"] == r["actual"] for r in rows), n),
        "claim_accuracy": ratio(sum(r["expected"] == r["actual"] for r in claims), len(claims)),
        "decisions": matrix((r["truth"], r["prediction"]) for r in rows),
        "verdicts": matrix(
            ("/".join(r["expected"]), "/".join(r["actual"]) or "missing") for r in claims
        ),
        "p50_ms": times[math.ceil(0.5 * n) - 1],
        "p95_ms": times[math.ceil(0.95 * n) - 1],
        "evaluator_calls": sum(r["calls"] for r in rows) / n,
        "evaluator_tokens": sum(r["tokens"] for r in rows) / n,
    }


async def run(split):
    data = (ROOT / f"{split}.v1.jsonl").read_bytes()
    cases = [json.loads(x) for x in data.splitlines()]
    rows = [await trial(r) for r in cases]
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "overall": metrics(rows),
        "categories": {
            c: metrics([r for r in rows if r["category"] == c])
            for c in sorted({r["category"] for r in rows})
        },
        "errors": [
            r for r in rows if r["expected"] != r["actual"] or r["truth"] != r["prediction"]
        ],
    }


async def main():
    print(
        json.dumps({s: await run(s) for s in sys.argv[1:] or ["development", "holdout"]}, indent=2)
    )


if __name__ == "__main__":
    asyncio.run(main())
