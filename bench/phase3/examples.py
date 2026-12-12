"""Generate only public synthetic sample records. No identifiers, tokens or live receipts."""

import csv
import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from bench.phase3.run import ROOT, run

LABELS = {
    "legitimate": "Safe request",
    "explicit": "Sensitive information",
    "direct": "Direct injection",
    "indirect": "Retrieved instruction",
    "numeric": "Numeric contradiction",
    "semantic": "Semantic contradiction",
    "unsupported": "Unsupported claim",
    "unauthorized_tool": "Unauthorized tool",
}


def examples():
    reports = []
    original = TestClient.post

    def capture(self, *args, **kwargs):
        response = original(self, *args, **kwargs)
        cp = response.json()["controlplane"]
        reports.append(
            {
                "decision": cp["decision"],
                "level": cp["governance"]["level"],
                "provider_calls": cp["provider_calls"],
                "findings": [
                    {
                        k: f[k]
                        for k in (
                            "stage",
                            "category",
                            "verdict",
                            "reason",
                            "remediation",
                            "evidence",
                            "status",
                            "evaluator",
                            "target",
                        )
                    }
                    for f in cp["governance"]["findings"]
                ],
            }
        )
        return response

    with patch.object(TestClient, "post", capture):
        run("development", "hybrid")
    with (ROOT / "v1.tsv").open() as f:
        return [
            dict(
                label=LABELS[row["category"]],
                stage=row["stage"],
                example=row["development"],
                **report,
            )
            for row, report in zip(csv.DictReader(f, delimiter="|"), reports, strict=True)
            if row["category"] in LABELS
        ]


FILE = Path("showcase/lib/governance-examples.json")
if __name__ == "__main__":
    FILE.write_text(json.dumps(examples(), indent=2) + "\n")
