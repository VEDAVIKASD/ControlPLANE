import { useState } from "react";
import Link from "next/link";
import { CheckCircle2, Circle, ArrowUpRight, RefreshCw } from "lucide-react";
import { useLoad } from "./client";
import { useSpace, Panel, Wait } from "./ui";
import { Activity, RecordList, ms, pending, recent, useConfig } from "./data";
import { Period, Table } from "./events";
function distribution(items: string[]) {
  const counts = new Map<string, number>();
  for (const x of items) counts.set(x, (counts.get(x) || 0) + 1);
  return Array.from(counts).sort((a, b) => b[1] - a[1]);
}
function Bars({ items, title }: { items: string[]; title: string }) {
  return (
    <Panel title={title}>
      {!items.length ? (
        <p>No recorded observations.</p>
      ) : (
        distribution(items).map(([label, n]) => (
          <div key={label}>
            <div className="row">
              <span>{label}</span>
              <b>{n}</b>
            </div>
            <div className="track">
              <div
                className={label}
                style={{ width: (n / items.length) * 100 + "%" }}
              />
            </div>
          </div>
        ))
      )}
    </Panel>
  );
}
function Volume({ rows }: { rows: Activity[] }) {
  const groups = distribution(
    rows.map((r) => new Date(r.created_at).toISOString().slice(0, 10)),
  )
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-14);
  const peak = Math.max(1, ...groups.map((x) => x[1]));
  return (
    <Panel title="Request volume">
      {!groups.length ? (
        <p>No activity in this period.</p>
      ) : (
        <>
          <p>
            {groups.length} active {groups.length === 1 ? "day" : "days"} · UTC
          </p>
          <div className="plot">
            {groups.map(([date, n]) => (
              <div
                key={date}
                tabIndex={0}
                aria-label={date + " · " + n + " requests"}
              >
                <b>{n}</b>
                <div style={{ height: (n / peak) * 115 + "px" }} />
                <small>{date.slice(5)}</small>
              </div>
            ))}
          </div>
        </>
      )}
    </Panel>
  );
}
export function Summary({ usage = false }: { usage?: boolean }) {
  const { root } = useSpace(),
    q = useLoad<RecordList>(root + "/activity"),
    config = useConfig(),
    [days, D] = useState("30");
  if (!q.data) return <Wait {...q} />;
  const all = q.data.rows,
    rows = all.filter((r) => recent(r, days)),
    count = (v: string) => rows.filter((r) => r.decision === v).length;
  const intervention = rows.filter((r) =>
    ["BLOCK", "MODIFY", "ESCALATE"].includes(r.decision),
  ).length;
  function stat(k: keyof Activity, average = false) {
    const values = rows
      .filter((r) => !(k === "provider_ms" && r.attempts === 0))
      .map((r) => r[k])
      .filter((x): x is number => typeof x === "number");
    if (!values.length) return "—";
    const sum = values.reduce((x, y) => x + y, 0);
    return average ? ms(sum / values.length) : sum.toLocaleString();
  }
  const c = config.data;
  const steps = [
    ["Account active", "settings", true],
    ["Workspace provider", "integrations", c?.credential_configured],
    ["Active inference key", "api-keys", c?.active_key],
    ["Review policy", "policies", c?.policy_seen],
    ["First request", "playground", all.length > 0],
    ["Inspect receipt", "receipts", c?.receipt_seen],
  ] as const;
  return (
    <>
      <div className="row">
        <p>
          {q.data.limited ? "Latest 1,000 requests · " : ""}
          {usage
            ? "Totals use reported values only. Missing measurements are excluded."
            : "Workspace ledger · " +
              (c?.credential_configured
                ? "Gemini key stored"
                : c
                  ? "No workspace key"
                  : "Checking configuration")}
        </p>
        <div className="row">
          <Period value={days} set={D} />
          <button onClick={q.reload}>
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>
      </div>
      <div className="metrics">
        {(usage
          ? [
              ["Requests", rows.length],
              ["Inference tokens", stat("inference")],
              ["Evaluator tokens", stat("evaluator")],
              ["Evaluator calls", stat("calls")],
            ]
          : [
              ["Requests", rows.length],
              ["Allowed", count("ALLOW")],
              ["Blocked", count("BLOCK")],
              ["Modified", count("MODIFY")],
              ["Escalated", count("ESCALATE")],
              [
                "Intervention",
                rows.length
                  ? ((100 * intervention) / rows.length).toFixed(1) + "%"
                  : "—",
              ],
            ]
        ).map(([k, v]) => (
          <div className="box" key={k}>
            <p>{k}</p>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <div className="grid2">
        <Volume rows={rows} />
        <Bars title="Decisions" items={rows.map((r) => r.decision)} />
        {usage ? (
          <Bars
            title="Requests by model"
            items={rows.map((r) => r.model || "Unreported")}
          />
        ) : (
          <Bars title="Risk categories" items={rows.flatMap((r) => r.risks)} />
        )}
        <Panel title="Processing time">
          <p>Means across recorded samples</p>
          {[
            ["Provider", "provider_ms"],
            ["Evaluator", "judge_ms"],
            ["Governance", "governance_ms"],
            ["Request", "latency"],
          ].map(([name, k]) => (
            <div key={k} className="row">
              <span>{name}</span>
              <b>{stat(k as keyof Activity, true)}</b>
            </div>
          ))}
        </Panel>
      </div>
      {!usage && (
        <>
          <Panel title="Recent events">
            <div className="row">
              <Link href="/console/reviews">
                {rows.filter(pending).length} pending in period
              </Link>
              <Link href="/console/events">Explore requests →</Link>
            </div>
            <Table rows={rows.slice(0, 5)} refresh={q.reload} />
          </Panel>
          <Panel title="Workspace setup">
            {!c ? (
              <Wait {...config} />
            ) : (
              <>
                <div className="grid2">
                  {steps.map(([name, path, done]) => (
                    <Link
                      key={path}
                      aria-label={name + (done ? " complete" : " pending")}
                      className="row step"
                      href={"/console/" + path}
                    >
                      {done ? (
                        <CheckCircle2 size={17} />
                      ) : ["policies", "receipts"].includes(path) ? (
                        <ArrowUpRight size={17} />
                      ) : (
                        <Circle size={17} />
                      )}
                      {name}
                    </Link>
                  ))}
                </div>
                <p>
                  Acknowledge policy and receipt inspection on their pages.
                  Receipts are verified on demand. Historical verification
                  counts are unavailable.
                </p>
              </>
            )}
          </Panel>
        </>
      )}
    </>
  );
}
