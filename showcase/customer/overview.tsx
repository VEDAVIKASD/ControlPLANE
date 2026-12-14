import { useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { useLoad } from "./client";
import { useSpace, Panel, Wait } from "./ui";
import { Activity, RecordList, ms, pending, recent, useConfig } from "./data";
import { Setup } from "./setup";
import { Hint, Blank } from "./parts";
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
                className={
                  ["ALLOW", "BLOCK", "MODIFY", "ESCALATE", "ERROR"].includes(
                    label,
                  )
                    ? label
                    : "violet"
                }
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
  const dates = distribution(
    rows.map((r) => new Date(r.created_at).toISOString().slice(0, 10)),
  ).sort(([a], [b]) => a.localeCompare(b));
  const single = dates.length === 1;
  const groups: [string, number][] = single
    ? Array.from({ length: 6 }, (_, i) => [
        String(i * 4).padStart(2, "0") + ":00",
        rows.filter(
          (r) => Math.floor(new Date(r.created_at).getUTCHours() / 4) === i,
        ).length,
      ])
    : dates.slice(-14);
  const peak = Math.max(1, ...groups.map((x) => x[1]));
  return (
    <Panel title="Request volume">
      {!groups.length ? (
        <p>No activity in this period.</p>
      ) : (
        <>
          <p>
            {single
              ? dates[0][0] + " · Recorded requests per 4 hours"
              : "Last " + groups.length + " active days"}{" "}
            · UTC
          </p>
          <div className={single ? "plot hours" : "plot"}>
            {groups.map(([date, n]) => (
              <div
                key={date}
                role="img"
                aria-label={date + " · " + n + " requests"}
              >
                <b>{n}</b>
                <div style={{ height: (n / peak) * 115 + "px" }} />
                <small>{single ? date : date.slice(5)}</small>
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
  function stat(k: keyof Activity) {
    const values = rows
      .filter((r) => !(k === "provider_ms" && r.attempts === 0))
      .map((r) => r[k])
      .filter((x): x is number => typeof x === "number");
    if (!values.length) return "—";
    const sum = values.reduce((x, y) => x + y, 0);
    return (
      sum.toLocaleString() + (values.length < rows.length ? " (partial)" : "")
    );
  }
  const c = config.data;
  const setup = c ? (
    <Setup config={c} hasRequests={!!all.length} />
  ) : (
    <Wait {...config} />
  );
  const complete =
    c?.active_key &&
    c.credential_configured &&
    c.policy_seen &&
    c.receipt_seen &&
    all.length > 0;
  const timings = [
    ["Provider", "provider_ms"],
    ["Evaluator", "judge_ms"],
    ["Governance", "governance_ms"],
    ["Total request", "latency"],
  ] as const;
  const means = timings.map(([label, k]) => {
    const v = rows
      .filter((r) => k !== "provider_ms" || r.attempts !== 0)
      .map((r) => r[k])
      .filter((v): v is number => v != null);
    return {
      label,
      value: v.length ? v.reduce((a, b) => a + b, 0) / v.length : null,
    };
  });
  const peak = Math.max(1, ...means.map((x) => x.value ?? 0));
  const metrics = usage
    ? [
        ["Requests", rows.length],
        ["Inference tokens", stat("inference")],
        ["Evaluator tokens", stat("evaluator")],
        ["Evaluator attempts", stat("calls")],
        ["Generation dispatches", stat("generation")],
        ["Evaluator dispatches", stat("dispatches")],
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
      ];
  return (
    <>
      {!usage && !complete && setup}
      <div className="row">
        <h2>
          {usage ? "Reported usage" : "Governance activity"}{" "}
          <Hint text="Interventions include modified, blocked and escalated requests. The denominator includes errors." />
        </h2>
        <div className="inline">
          <Period value={days} set={D} />
          <button
            onClick={() => {
              q.reload();
              config.reload();
            }}
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>
      </div>
      {(q.data.limited || usage) && (
        <p>
          Reporting covers up to the latest 1,000 requests before date
          filtering. Totals exclude missing values. A dash means unavailable.
        </p>
      )}
      {!rows.length ? (
        <Panel title="Recent events">
          <Blank
            title="No matching requests"
            link={all.length ? "Explore all requests" : "Open the playground"}
            href={all.length ? "/console/events" : "/console/playground"}
          >
            {all.length
              ? "Choose a wider reporting period."
              : "Requests appear here after your first governed submission. Offline examples stay out of the ledger."}
          </Blank>
        </Panel>
      ) : (
        <>
          <div className="kpis">
            {metrics.map(([label, value]) => (
              <div key={label}>
                <p>{label}</p>
                <strong>{value}</strong>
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
              <Bars
                title="Risk categories"
                items={rows.flatMap((r) => r.risks)}
              />
            )}
            <Panel title="Mean processing time">
              {means.map(({ label, value }) => (
                <div key={label}>
                  <div className="row">
                    <span>{label}</span>
                    <b>{ms(value)}</b>
                  </div>
                  {value !== null && (
                    <div className="track">
                      <div
                        className="violet"
                        style={{ width: (value / peak) * 100 + "%" }}
                      />
                    </div>
                  )}
                </div>
              ))}
              <p>Evaluator time overlaps governance processing.</p>
            </Panel>
          </div>
          {!usage && (
            <Panel title="Recent events">
              <div className="row">
                <Link href="/console/reviews">
                  {rows.filter(pending).length} pending in period
                </Link>
                <Link href="/console/events">Explore requests →</Link>
              </div>
              <Table rows={rows.slice(0, 5)} refresh={q.reload} />
            </Panel>
          )}
        </>
      )}
      {!usage && complete && setup}
    </>
  );
}
