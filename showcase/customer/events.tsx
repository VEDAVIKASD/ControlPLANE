import { useState, useEffect } from "react";
import { Signals } from "@/components/Governance";
import { api, useLoad } from "./client";
import { Modal, Panel, useAction, useSpace, Wait } from "./ui";
import {
  Activity,
  Detail,
  ms,
  pending,
  recent,
  RecordList,
  time,
} from "./data";
import { ReceiptView } from "./receipts";
export function Badge({ value }: { value: string }) {
  return <b className={"badge " + value}>{value}</b>;
}
function Inspect({ id, refresh }: { id: string; refresh: () => void }) {
  const { ws, root, manager } = useSpace(),
    q = useLoad<Detail>("/api/events/" + encodeURIComponent(id), ws.id),
    a = useAction();
  if (!q.data) return <Wait {...q} />;
  const { request: r, claims, reviews } = q.data,
    action = r.action,
    g = action?.governance,
    vote = reviews.find((x) => !x.reviewed_claim_id);
  return (
    <>
      <code>{r.request_id}</code>
      <div className="row">
        <Badge value={r.decision} />
        <p>{time(r.created_at)}</p>
      </div>
      <p>
        {action?.provider || "Provider unavailable"} ·{" "}
        {action?.model_used || "No model recorded"} · {ms(action?.provider_ms)}{" "}
        · {action?.usage?.total_tokens ?? "—"} inference tokens
      </p>
      <h2>Policy and routing</h2>
      <p>
        {r.policy} · {g?.routing?.mode || "No scrutiny mode recorded"}{" "}
        {action?.rerouted && "· Rerouted"}
      </p>
      {g?.policy_version && <code>{g.policy_version}</code>}
      {g?.version === 1 ? (
        <>
          <p>
            {g.level} · {g.calls} evaluator calls · {g.tokens ?? "—"} evaluator
            tokens
            <br />
            Input {ms(g.input_ms)} · Retrieval {ms(g.retrieval_ms)} · Output{" "}
            {ms(g.output_ms)} · Deterministic {ms(g.deterministic_ms)}
          </p>
          {["input", "output"].map((stage) => {
            const items = g.findings.filter((x) => x.stage === stage);
            return (
              <section key={stage}>
                <h2>
                  {stage === "input"
                    ? "Input assessment"
                    : "Output and evidence"}
                </h2>
                {items.length ? (
                  <Signals items={items} />
                ) : (
                  <p>No findings recorded.</p>
                )}
              </section>
            );
          })}
        </>
      ) : (
        <p>No supported scrutiny report on this event.</p>
      )}
      {claims.length > 0 && (
        <section>
          <h2>Claim verification</h2>
          {claims.map((c, i) => (
            <p key={i}>
              {c.claim_id} · {c.verdict} · {c.remediation}
            </p>
          ))}
        </section>
      )}
      {r.decision === "ESCALATE" && (
        <section className="stack">
          <h2>Human review</h2>
          <p>
            {vote
              ? (vote.agree ? "Agreed" : "Disagreed") +
                " · " +
                time(vote.created_at)
              : "Pending review"}
            . Recording a judgment never releases withheld content.
          </p>
          {!vote && manager && (
            <div className="row">
              {["Agree", "Disagree"].map((label, i) => (
                <button
                  key={label}
                  disabled={a.busy}
                  onClick={() =>
                    a.ask(
                      label + " with escalation? This judgment is permanent.",
                      async () => {
                        await api(
                          root + "/judgments/" + encodeURIComponent(id),
                          "POST",
                          { agree: !i },
                        );
                        refresh();
                        q.reload();
                      },
                    )
                  }
                >
                  {label}
                </button>
              ))}
            </div>
          )}
          {a.feedback}
        </section>
      )}
      <ReceiptView event={r} />
      <details>
        <summary>Inspect structured governance JSON</summary>
        <pre>
          {JSON.stringify(
            {
              policy: r.policy,
              decision: r.decision,
              governance: g,
              usage: action?.usage,
            },
            null,
            2,
          )}
        </pre>
      </details>
    </>
  );
}
export function Table({
  rows,
  refresh,
}: {
  rows: Activity[];
  refresh: () => void;
}) {
  const [id, I] = useState("");
  useEffect(() => {
    I(new URLSearchParams(location.search).get("request") || "");
  }, []);
  return (
    <>
      {!rows.length ? (
        <p>
          No matching requests. Adjust filters or submit a governed request to
          this workspace.
        </p>
      ) : (
        <div
          className="scroll"
          tabIndex={0}
          role="region"
          aria-label="Requests"
        >
          <table>
            <thead>
              <tr>
                {[
                  "Request",
                  "Decision",
                  "Risk",
                  "Model",
                  "Latency",
                  "Time",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.request_id}>
                  <td>
                    <button
                      title={r.request_id}
                      aria-label={"Inspect " + r.request_id}
                      onClick={() => I(r.request_id)}
                    >
                      {r.request_id.slice(0, 12)}
                    </button>
                  </td>
                  <td>
                    <Badge value={r.decision} />
                    {r.decision === "ESCALATE" && (
                      <p>{pending(r) ? "Pending" : "Reviewed"}</p>
                    )}
                  </td>
                  <td>{r.risks.join(", ") || "—"}</td>
                  <td>{r.input_only ? "Input only" : r.model || "—"}</td>
                  <td>{ms(r.latency)}</td>
                  <td>{time(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {id && (
        <Modal title="Governance event" close={() => I("")}>
          <Inspect id={id} refresh={refresh} />
        </Modal>
      )}
    </>
  );
}
export function Period({
  value,
  set,
}: {
  value: string;
  set: (v: string) => void;
}) {
  return (
    <select
      aria-label="Date range"
      value={value}
      onChange={(e) => set(e.target.value)}
    >
      {[
        ["0", "All available"],
        ["1", "Last 24 hours"],
        ["7", "Last 7 days"],
        ["30", "Last 30 days"],
        ["90", "Last 90 days"],
      ].map(([v, t]) => (
        <option key={v} value={v}>
          {t}
        </option>
      ))}
    </select>
  );
}
export function Explorer({ mode }: { mode: string }) {
  const { root } = useSpace(),
    [exact, X] = useState(""),
    q = useLoad<RecordList>(
      root +
        "/activity" +
        (exact ? "?request_id=" + encodeURIComponent(exact) : ""),
    );
  const [filters, F] = useState<Record<string, string>>({}),
    [page, P] = useState(0);
  function set(k: string, v: string) {
    F({ ...filters, [k]: v });
    P(0);
  }
  if (!q.data) return <Wait {...q} />;
  const rows = q.data.rows.filter(
    (r) => mode !== "reviews" || r.decision === "ESCALATE",
  );
  const fields = ["decision", "provider", "model", "risks"] as const;
  const filtered = rows.filter(
    (r) =>
      recent(r, filters.days) &&
      fields.every(
        (k) =>
          !filters[k] ||
          (k === "risks" ? r.risks.includes(filters[k]) : r[k] === filters[k]),
      ) &&
      (!filters.search ||
        r.request_id.toLowerCase().includes(filters.search.toLowerCase())) &&
      (mode !== "reviews" ||
        filters.queue === "All" ||
        (filters.queue === "Reviewed" ? !pending(r) : pending(r))),
  );
  if (filters.order === "Oldest") filtered.reverse();
  if (filters.order === "Slowest")
    filtered.sort((a, b) => (b.latency ?? 0) - (a.latency ?? 0));
  const start =
    Math.min(page, Math.max(0, Math.ceil(filtered.length / 15) - 1)) * 15;
  return (
    <Panel
      title={
        mode === "reviews"
          ? "Escalations"
          : mode === "receipts"
            ? "Inspect a request to verify its receipt"
            : "Request history"
      }
    >
      <div className="filters">
        <label>
          Request ID
          <input
            type="search"
            value={filters.search || ""}
            onChange={(e) => {
              set("search", e.target.value);
              X("");
            }}
          />
        </label>
        {fields.map((k) => (
          <label key={k}>
            {k === "risks" ? "Risk" : k[0].toUpperCase() + k.slice(1)}
            <select
              value={filters[k] || ""}
              onChange={(e) => set(k, e.target.value)}
            >
              <option value="">All</option>
              {Array.from(new Set(rows.flatMap((r) => r[k] || []))).map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        ))}
        <label>
          Period
          <Period value={filters.days || "0"} set={(v) => set("days", v)} />
        </label>
        <label>
          Order
          <select
            value={filters.order}
            onChange={(e) => set("order", e.target.value)}
          >
            <option>Newest</option>
            <option>Oldest</option>
            <option>Slowest</option>
          </select>
        </label>
        {mode === "reviews" && (
          <label>
            Queue
            <select
              value={filters.queue}
              onChange={(e) => set("queue", e.target.value)}
            >
              <option>Pending</option>
              <option>Reviewed</option>
              <option>All</option>
            </select>
          </label>
        )}
      </div>
      <div className="row">
        <p>
          {filtered.length} matches · Manual refresh
          {q.data.limited && " · Latest 1,000 only"}
        </p>
        {filters.search && (
          <button onClick={() => X(filters.search.trim())}>
            Find exact ID in ledger
          </button>
        )}
        <button
          onClick={() => {
            F({});
            P(0);
            X("");
          }}
        >
          Reset
        </button>
        <button onClick={q.reload}>Refresh</button>
      </div>
      <Table rows={filtered.slice(start, start + 15)} refresh={q.reload} />
      <div className="row">
        <button disabled={!start} onClick={() => P(start / 15 - 1)}>
          Previous
        </button>
        Page {1 + start / 15}
        <button
          disabled={start + 15 >= filtered.length}
          onClick={() => P(start / 15 + 1)}
        >
          Next
        </button>
      </div>
    </Panel>
  );
}
