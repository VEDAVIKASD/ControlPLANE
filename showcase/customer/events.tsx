import { useState, useEffect } from "react";
import { Timeline } from "./timeline";
import { Segments, State, Blank, Facts } from "./parts";
import { Queue, Searchbar } from "./queues";
import { SlidersHorizontal, RefreshCw } from "lucide-react";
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
  return <State value={value} tone={value} />;
}
function Inspect({
  id,
  refresh,
  mode,
}: {
  id: string;
  refresh: () => void;
  mode: string;
}) {
  const { ws, root, manager } = useSpace(),
    q = useLoad<Detail>("/api/events/" + encodeURIComponent(id), ws.id),
    a = useAction();
  if (!q.data) return <Wait {...q} />;
  const { request: r, claims, reviews } = q.data,
    action = r.action,
    g = action?.governance,
    vote = reviews.find((x) => !x.reviewed_claim_id);
  if (mode === "receipts")
    return (
      <>
        <Facts
          rows={[
            ["Request", r.request_id],
            ["Recorded", time(r.created_at)],
            ["Policy", r.policy],
            ["Decision", <Badge value={r.decision} />],
          ]}
        />
        <ReceiptView event={r} />
        <a href={"/console/events?request=" + encodeURIComponent(id)}>
          Inspect associated request →
        </a>
      </>
    );
  const reasons = g?.findings.filter((f) => f.remediation !== "ALLOW");
  return (
    <>
      <div className="row">
        <Badge value={r.decision} />
        <p>{time(r.created_at)}</p>
      </div>
      <code>{r.request_id}</code>
      {!!reasons?.length && (
        <div className="notice">
          <h3>Enforcement rationale</h3>
          {reasons.map((f, i) => (
            <div key={i}>
              {f.category} · {f.reason} → {f.remediation}
              {f.evidence.length ? " · " + f.evidence.join(", ") : ""}
            </div>
          ))}
        </div>
      )}
      <Facts
        rows={[
          ["Policy", r.policy],
          ["Routing", g?.routing?.mode],
          [
            "Release",
            ["BLOCK", "ESCALATE", "ERROR"].includes(r.decision)
              ? "Withheld"
              : r.decision === "MODIFY"
                ? "Sanitized"
                : "Approved",
          ],
          ["Operational error", action?.error_code],
          ["Provider", action?.provider],
          ["Model", action?.model_used],
          ["Inference tokens", action?.usage?.total_tokens],
          ["Provider latency", ms(action?.provider_ms)],
        ]}
      />
      {g?.policy_version && (
        <details>
          <summary>Effective policy fingerprint</summary>
          <code>{g.policy_version}</code>
        </details>
      )}
      {g?.version === 1 ? (
        <Timeline
          report={g}
          findings={g.findings}
          providerMs={action?.provider_ms}
        />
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
            Acknowledgment records your judgment. The response stays withheld.
          </p>
          <p>
            {vote
              ? (vote.agree ? "Agreed" : "Disagreed") +
                " · " +
                time(vote.created_at)
              : "Pending review"}
            . A judgment is permanent. Withheld responses remain withheld.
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
                  <td>
                    {r.risks.length ? (
                      <State tone="ESCALATE" value={r.risks.join(", ")} />
                    ) : (
                      "—"
                    )}
                  </td>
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
        <Modal drawer title="Request details" close={() => I("")}>
          <Inspect mode="events" id={id} refresh={refresh} />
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
  const [advanced, A] = useState(false),
    [opened, I] = useState("");
  const review = mode === "reviews",
    receipt = mode === "receipts";
  useEffect(() => {
    if (review || receipt)
      I(new URLSearchParams(location.search).get("request") || "");
  }, [review, receipt]);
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
        (filters.queue === "Resolved" ? !pending(r) : pending(r))),
  );
  if (filters.order === "Oldest") filtered.reverse();
  if (filters.order === "Slowest")
    filtered.sort((a, b) => (b.latency ?? 0) - (a.latency ?? 0));
  const start =
    Math.min(page, Math.max(0, Math.ceil(filtered.length / 15) - 1)) * 15;
  const slice = filtered.slice(start, start + 15);
  const count = fields.filter((k) => filters[k]).length;
  return (
    <Panel
      title={
        review
          ? "Review inbox"
          : receipt
            ? "Receipt verification"
            : "Request history"
      }
    >
      {review && (
        <>
          <p>
            Inspect the evidence before submitting a judgment. Resolution never
            releases withheld content.
          </p>
          <Segments
            label="Review queue"
            values={["Pending", "Resolved", "All"]}
            value={filters.queue || "Pending"}
            set={(v) => set("queue", v)}
          />
        </>
      )}
      {receipt && (
        <p>
          Open a request to verify its ledger prefix and inspect its signed
          payload. No verification has been performed for unopened records in
          this view.
        </p>
      )}
      <div className="toolbar">
        <Searchbar
          value={filters.search || ""}
          change={(v) => {
            set("search", v);
            X("");
          }}
        />
        {filters.search && (
          <button onClick={() => X(filters.search.trim())}>Exact lookup</button>
        )}
        <Period value={filters.days || "0"} set={(v) => set("days", v)} />
        {!receipt && !review && (
          <button aria-expanded={advanced} onClick={() => A(!advanced)}>
            <SlidersHorizontal size={15} />
            Filters{count ? " · " + count : ""}
          </button>
        )}
        <select
          aria-label="Order"
          value={filters.order || "Newest"}
          onChange={(e) => set("order", e.target.value)}
        >
          <option>Newest</option>
          <option>Oldest</option>
          <option>Slowest</option>
        </select>
        <button onClick={q.reload}>
          <RefreshCw size={14} />
          Refresh
        </button>
      </div>
      {advanced && (
        <div className="filters">
          {fields.map((k) => (
            <label key={k}>
              {k === "risks"
                ? "Risk category"
                : k[0].toUpperCase() + k.slice(1)}
              <select
                value={filters[k] || ""}
                onChange={(e) => set(k, e.target.value)}
              >
                <option value="">All</option>
                {Array.from(new Set(rows.flatMap((r) => r[k] || []))).map(
                  (v) => (
                    <option key={v}>{v}</option>
                  ),
                )}
              </select>
            </label>
          ))}
        </div>
      )}
      <div className="row">
        <p role="status">
          {filtered.length} matches ·{" "}
          {exact
            ? "Exact ledger lookup"
            : q.data.limited
              ? "Latest 1,000 only"
              : "Manual refresh"}
        </p>
        {Object.values(filters).some(Boolean) && (
          <button
            onClick={() => {
              F({});
              P(0);
              X("");
            }}
          >
            Reset
          </button>
        )}
      </div>
      {review || receipt ? (
        <Queue review={review} rows={slice} open={I} />
      ) : !slice.length ? (
        <Blank
          title="No matching requests"
          href="/console/playground"
          link="Open playground"
        >
          Check the filters or submit a governed request.
        </Blank>
      ) : (
        <Table rows={slice} refresh={q.reload} />
      )}
      {opened && (
        <Modal
          drawer
          title={receipt ? "Audit receipt" : "Review escalation"}
          close={() => I("")}
        >
          <Inspect mode={mode} id={opened} refresh={q.reload} />
        </Modal>
      )}
      {!!filtered.length && (
        <div className="row">
          <button disabled={!start} onClick={() => P(start / 15 - 1)}>
            Previous
          </button>
          Page {1 + start / 15} of {Math.ceil(filtered.length / 15)}
          <button
            disabled={start + 15 >= filtered.length}
            onClick={() => P(start / 15 + 1)}
          >
            Next
          </button>
        </div>
      )}
    </Panel>
  );
}
