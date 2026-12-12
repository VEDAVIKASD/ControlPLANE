type Signal = {
  severity?: string; stage: string; target: string; category: string; status: string; reason: string;
  evaluator: string; verdict: string; remediation: string; evidence: string[];
  uncertain?: boolean; ms?: number; tokens?: number | null;
};
export type Report = {
  version: number; decision: string; level: string; calls: number; tokens: number | null;
  input_ms: number; output_ms: number; deterministic_ms: number; retrieval_ms: number;
  findings: Signal[]; review_requested: boolean;
};

export function Signals({items}: {items: Signal[]}) {
  return <ul style={{overflowWrap:"anywhere", fontSize:14, lineHeight:1.6}}>
    {items.map((item,i) => <li key={i} style={{marginTop:10, borderLeft:"2px solid #478f9d", paddingLeft:12}}>
      <strong>{item.stage} · {item.target} · {item.category === "none" ? item.status : item.category}</strong>
      {item.status === "completed" && <> → {item.remediation}</>}
      {item.verdict !== "NOT_EVALUATED" && <> · {item.verdict}</>}
      {item.severity && ` · ${item.severity}`}{item.uncertain && " · uncertain"}
      <div>{item.evaluator} · {item.status} · {item.reason}</div>
      {item.evidence.length > 0 && <div>Sources · {item.evidence.join(", ")}</div>}
      {!!item.ms && <div>{item.ms} ms · {item.tokens ?? "unknown"} tokens</div>}
    </li>)}
  </ul>;
}

export function Governance({report}: {report?: Report}) {
  if (!report) return null;
  if (report.version !== 1) return <p>Unsupported governance record version</p>;
  return <section aria-label="Governance assessment" style={{margin:"16px 0", overflowWrap:"anywhere",lineHeight:1.7}}>
    <strong>{report.decision} · {report.level} scrutiny</strong>
    {report.review_requested && <p>Withheld for review. No automatic release.</p>}
    <p>Governance · {report.calls} external calls · {report.tokens ?? "unknown"} tokens</p>
    <p>Deterministic {report.deterministic_ms} ms · Input {report.input_ms} ms · Retrieval {report.retrieval_ms} ms · Output {report.output_ms} ms</p>
    <Signals items={report.findings}/>
    <p style={{fontSize:12, marginTop:12}}>Receipt verification checks record integrity. Claim accuracy requires independent review.</p>
  </section>;
}
