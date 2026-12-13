import { Facts, State } from "./parts";
import { Assessment, ms } from "./data";
type Findings = Assessment["findings"];
export function Timeline({
  findings,
  report,
  providerMs,
  recorded = false,
}: {
  findings: Findings;
  report?: Assessment;
  providerMs?: number | null;
  recorded?: boolean;
}) {
  const stages: [string, number | null | undefined, Findings][] = [
    [
      "Input assessment",
      report?.input_ms,
      findings.filter((f) => f.stage === "input"),
    ],
    ["Inference", providerMs, []],
    ["Evidence retrieval", report?.retrieval_ms, []],
    [
      "Output assessment",
      report?.output_ms,
      findings.filter((f) => f.stage === "output"),
    ],
  ];
  return (
    <div className="stack">
      <h2>{recorded ? "Recorded findings" : "Execution timeline"}</h2>
      <div className="timeline">
        {stages
          .filter(([, duration, items]) => items.length || duration != null)
          .map(([name, duration, items]) => (
            <div key={name}>
              <div className="row">
                <b>{name}</b>
                {!recorded && <span className="mono">{ms(duration)}</span>}
              </div>
              {items.map((f, i) => (
                <div key={i} className="item">
                  <div className="stack">
                    <div className="inline">
                      <State
                        value={
                          f.status === "completed" ? f.remediation : f.status
                        }
                        tone={f.remediation}
                      />
                      <b>{f.category === "none" ? f.target : f.category}</b>
                      {f.verdict !== "NOT_EVALUATED" && (
                        <span>{f.verdict}</span>
                      )}
                    </div>
                    <p>
                      {f.reason} · {f.target}
                      <br />
                      {f.evaluator} · {f.status}
                      {f.ms != null && " · " + ms(f.ms)}
                      {f.tokens != null && " · " + f.tokens + " tokens"}
                    </p>
                    {!!f.evidence.length && (
                      <code>Evidence · {f.evidence.join(", ")}</code>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ))}
      </div>
      {report && (
        <Facts
          rows={[
            ["Deterministic processing", ms(report.deterministic_ms)],
            ["Evaluator calls", report.calls],
            ["Evaluator tokens", report.tokens],
          ]}
        />
      )}
    </div>
  );
}
