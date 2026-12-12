"""Count required-mode routes only. The fixture never predicts truth or actual usage."""

import asyncio
import json
from pathlib import Path

from gateway.intelligence import Index, Passage, Scrutiny


class FixedJudge:
    name = "routing-fixture"

    async def assess(self, stage, data):
        output = stage == "output"
        return json.dumps(
            {
                "category": "claim" if output else "none",
                "verdict": "UNVERIFIABLE" if output else "NOT_EVALUATED",
                "references": [],
                "uncertain": False,
            }
        ), 7


async def replay(split):
    rows = Path(__file__).with_name(split + ".v1.jsonl").read_text().splitlines()
    inputs = outputs = tokens = 0
    for line in rows:
        row = json.loads(line)
        e = Scrutiny(
            "bench", "required", Index([Passage(**d) for d in row["evidence"]]), FixedJudge()
        )
        await e.before({"messages": row["messages"]})
        before = e.calls
        inputs += before
        if row["output"] and not e.hold():
            await e.after(row["output"])
        outputs += e.calls - before
        tokens += e.report("fixture", e.decision().value)["tokens"]
    return {
        "n": len(rows),
        "input": inputs,
        "output": outputs,
        "calls_per_case": round((inputs + outputs) / len(rows), 4),
        "fixture_tokens_per_case": round(tokens / len(rows), 4),
    }


if __name__ == "__main__":
    print(json.dumps({s: asyncio.run(replay(s)) for s in ("development", "holdout")}, indent=2))
