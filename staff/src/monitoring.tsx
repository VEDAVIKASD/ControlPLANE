import { useState, useEffect } from "react";
import { Activity, AlertTriangle, ShieldCheck } from "lucide-react";

export type Api = <T>(path: string, body?: object) => Promise<T>;
type N = number | null;
type Timing = { samples: number; p50: N; p95: N; p99: N };
type Snapshot = {
  integrity: {
    checked: number;
    events: number;
    valid_chain: boolean;
    samples: number;
    matched: number;
  } | null;
  as_of: number;
  organizations: number;
  workspaces: number;
  active: number;
  offboarded: number;
  suspended: number;
  onboarding: number;
  connected: number;
  active_keys: number;
  revoked_keys: number;
  last_request: N;
  requests: number;
  allowed: number;
  modified: number;
  blocked: number;
  escalated: number;
  errors: number;
  unknown: number;
  pending: number;
  generation: N;
  generation_failed: N;
  generation_tokens: N;
  evaluations: N;
  eval_failed: N;
  evaluator_tokens: N;
  assessed: number;
  assessment_failed: number;
  instrumented: number;
  enforcement_failed: number;
  timeouts: number;
  limited: number;
  provider_errors: number;
  signing: number;
  unsigned: number;
  linked: boolean | null;
  provider: Timing;
  handler: Timing;
  governance: Timing;
  preledger: number | null;
  trend: { day: string; requests: number; interventions: number }[];
  history: { action: string; recorded: number }[];
};
type Result = { snapshot: Snapshot | null; gateway: string | null };
const date = (n: number) => new Date(n * 1000).toLocaleString();
const fmt = (n: N) => (n == null ? "Unavailable" : n.toLocaleString());
const pct = (n: number, d: number) =>
  d ? ((100 * n) / d).toFixed(1) + "%" : "—";
const words = (s: string) => s.replaceAll("_", " ");
function Facts({ rows }: { rows: [string, string | number][] }) {
  return (
    <dl className="ops-facts">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Monitor({
  api,
  workspace,
  account,
}: {
  api: Api;
  workspace?: string;
  account?: string;
}) {
  const [data, set] = useState<Result>(),
    [failed, error] = useState(false),
    [now, tick] = useState(Date.now());
  useEffect(() => {
    let active = true;
    const timer = setInterval(() => tick(Date.now()), 10000);
    api<Result>(
      "monitor",
      workspace
        ? { action: "workspace_metrics", workspace, account }
        : { action: "overview" },
    )
      .then((d) => {
        if (active) set(d);
      })
      .catch(() => {
        if (active) error(true);
      });
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [workspace, account]);
  if (!data && !failed)
    return <p role="status">Reading operational metrics…</p>;
  const s = data?.snapshot;
  if (!s)
    return (
      <section className="box">
        <h2>Telemetry unavailable</h2>
        <p role="status">
          {failed
            ? "Unable to retrieve this scope."
            : "Staff service connected. Customer telemetry unavailable."}
          Refresh to retry.
        </p>
        {data?.gateway && <p>Gateway probe · {data.gateway}</p>}
      </section>
    );
  const age = now / 1000 - s.as_of;
  const stale = age > 300 || age < -60;
  const n = s.requests,
    intervention = s.blocked + s.modified + s.escalated;
  const peak = Math.max(1, ...s.trend.map((t) => t.requests));
  const decisions: [string, number][] = [
    ["ALLOW", s.allowed],
    ["MODIFY", s.modified],
    ["BLOCK", s.blocked],
    ["ESCALATE", s.escalated],
    ["ERROR", s.errors],
    ["Unknown", s.unknown],
  ];
  const rates = s.unknown ? 0 : n;
  const timings: [string, Timing][] = [
    ["Handler", s.handler],
    ["Generation", s.provider],
    ["Governance", s.governance],
  ];
  return (
    <div className="ops-monitor">
      <div className="row">
        <h2>
          <Activity />{" "}
          {workspace ? "Workspace operations" : "Platform operations"}
        </h2>
        <span role="status" className={stale ? "ops-warn" : ""}>
          {stale ? "Stale · Refresh required" : "As of"} {date(s.as_of)}
        </span>
      </div>
      {!workspace && (
        <section className="box">
          <div className="ops-totals">
            {(
              [
                ["Organizations", s.organizations],
                ["Workspaces", s.workspaces],
                ["Active owners", s.active],
                ["Onboarding", s.onboarding],
                ["Suspended", s.suspended],
                ["Offboarded", s.offboarded],
              ] as const
            ).map(([label, v]) => (
              <div key={label}>
                <small>{label}</small>
                <strong>{fmt(v)}</strong>
              </div>
            ))}
          </div>
        </section>
      )}
      <div className="grid2">
        <section className="box">
          <h2>{workspace ? "Workspace readiness" : "Service health"}</h2>
          <Facts
            rows={[
              ...(!workspace
                ? ([
                    ["Staff service & database", "Responding"],
                    ["Customer service & database", "Responding"],
                    ["Gateway probe", data?.gateway ?? "Unavailable"],
                  ] as [string, string][])
                : []),
              ["Provider keys stored", s.connected + " / " + s.workspaces],
              [
                "API keys · active / revoked",
                s.active_keys + " / " + s.revoked_keys,
              ],
              [
                "Last request",
                s.last_request ? date(s.last_request) : "No activity",
              ],
              ["Pending review · all time", s.pending],
            ]}
          />
          <small>Key storage does not confirm provider connectivity.</small>
        </section>
        <section className="box">
          <h2>
            <ShieldCheck /> Governance controls
          </h2>
          <Facts
            rows={[
              [
                "Assessment failures",
                s.assessed
                  ? s.assessment_failed + " / " + s.assessed
                  : "Unavailable",
              ],
              [
                "Local control failures",
                s.instrumented
                  ? s.enforcement_failed + " / " + s.instrumented
                  : "Unavailable",
              ],
              [
                "Receipt signing · ready / unavailable",
                s.signing + " / " + s.unsigned,
              ],
              ["Missing signing status", n - s.signing - s.unsigned],
              ...(!workspace
                ? ([
                    [
                      "Ledger links · all time",
                      s.linked === null
                        ? "Unavailable"
                        : s.linked
                          ? "Continuous"
                          : "Broken",
                    ],
                  ] as [string, string][])
                : []),
            ]}
          />
          <small>Failure ratios cover instrumented requests. </small>
          {!workspace &&
            (s.integrity ? (
              <>
                <h3>
                  Independent check ·{" "}
                  {now / 1000 - s.integrity.checked > 300 ? "Stale · " : ""}
                  {date(s.integrity.checked)}
                </h3>
                <Facts
                  rows={[
                    [
                      "Ledger rehash · " + s.integrity.events + " events",
                      s.integrity.valid_chain ? "Passed" : "Failed",
                    ],
                    [
                      "Ed25519 samples matched",
                      s.integrity.matched + " / " + s.integrity.samples,
                    ],
                  ]}
                />
                <small>
                  Historical sample only. Later requests are outside this check.
                </small>
              </>
            ) : (
              <p>Ledger rehash and receipt verification unavailable.</p>
            ))}
        </section>
      </div>
      <h2>Request activity · {s.trend.length} UTC days</h2>
      {s.preledger != null && <p>Gateway failures before ledger commit (all routes): {s.preledger}</p>}
      {!n && <p>No recorded requests in this window.</p>}
      <div className="grid2">
        <section className="box">
          <h2>
            {fmt(n)} requests · {pct(intervention, rates)} interventions
          </h2>
          <div className="ops-graph">
            {s.trend.map((d) => (
              <div key={d.day}>
                <small>{d.day.slice(5)}</small>
                <svg viewBox="0 0 100 8" aria-hidden="true">
                  <rect
                    width={(100 * d.requests) / peak}
                    height="8"
                    fill="var(--brand)"
                  />
                  <rect
                    width={(100 * d.interventions) / peak}
                    height="8"
                    fill="var(--warn)"
                  />
                </svg>
                <span>
                  {d.interventions} / {d.requests}
                </span>
              </div>
            ))}
          </div>
          <small>Interventions / total · Modify, block or escalate</small>
        </section>
        <section className="box">
          <h2>Decision distribution</h2>
          {decisions.map(([label, value]) => (
            <div className="ops-bar-row" key={label}>
              <span>{label}</span>
              <meter
                min={0}
                max={n || 1}
                value={value}
                aria-label={label + " share"}
              />
              <b>
                {value} · {pct(value, n)}
              </b>
            </div>
          ))}
        </section>
        <section className="box">
          <h2>Gateway outcomes</h2>
          <Facts
            rows={[
              [
                "Non-error / error",
                pct(n - s.errors, rates) + " / " + pct(s.errors, rates),
              ],
              ["Provider errors", s.provider_errors],
              ["Timeouts", s.timeouts],
              ["Rate limits", s.limited],
              [
                "Generation success",
                s.generation && s.generation_failed !== null
                  ? pct(s.generation - s.generation_failed, s.generation)
                  : "Unavailable",
              ],
            ]}
          />
          <small>
            Recorded decisions include policy holds. Provider rates describe
            observed attempts, not current uptime.
          </small>
        </section>
        <section className="box">
          <h2>Provider usage</h2>
          <Facts
            rows={[
              ["Generation attempts", fmt(s.generation)],
              ["Generation failures", fmt(s.generation_failed)],
              ["Generation tokens", fmt(s.generation_tokens)],
              ["Evaluator attempts", fmt(s.evaluations)],
              ["Evaluator failures", fmt(s.eval_failed)],
              ["Evaluator tokens", fmt(s.evaluator_tokens)],
            ]}
          />
          <small>Incomplete usage is unavailable.</small>
        </section>
      </div>
      <section className="box">
        <h2>Latency · milliseconds</h2>
        <div className="ops-list">
          <table>
            <thead>
              <tr>
                {["Stage", "Samples", "P50", "P95", "P99"].map((l) => (
                  <th key={l}>{l}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {timings.map(([label, t]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{t.samples}</td>
                  {[t.p50, t.p95, t.p99].map((v, i) => (
                    <td key={i}>{v == null ? "—" : v.toFixed(2)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Minimum samples · 2 / 20 / 100. Governance includes evaluation and
          retrieval. Handler excludes persistence.
        </small>
      </section>
      {workspace && (
        <section className="box">
          <h2>Recent workspace history</h2>
          {s.history.length ? (
            s.history.map((h, i) => (
              <p key={i}>
                {words(h.action)} · {date(h.recorded)}
              </p>
            ))
          ) : (
            <p>No lifecycle actions recorded for this workspace.</p>
          )}
        </section>
      )}
    </div>
  );
}

type Incident = {
  id: string;
  status: string;
  severity: string;
  service: string;
  rule: string;
  value: N;
  revision: number;
  history: {
    at: number;
    actor: string;
    action: string;
    reason: string;
    reference: string;
  }[];
};
type Feed = { incidents: Incident[]; thresholds: Record<string, number> };
export function Incidents({
  api,
  admin,
  summary = false,
}: {
  api: Api;
  admin: boolean;
  summary?: boolean;
}) {
  const [feed, set] = useState<Feed>(),
    [error, fail] = useState(""),
    [term, search] = useState(""),
    [selected, pick] = useState(""),
    [task, choose] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    let active = true;
    api<Feed>("incidents")
      .then((r) => {
        if (active) set(r);
      })
      .catch(() => {
        if (active) fail("Incident history unavailable. Refresh to retry.");
      });
    return () => {
      active = false;
    };
  }, []);
  if (!feed) return <p role="status">{error || "Reading incident history…"}</p>;
  const all = feed.incidents;
  const rows = summary
    ? all.slice(0, 3)
    : all.filter((r) =>
        [r.service, r.rule, r.status, r.severity, r.id]
          .join(" ")
          .includes(term.trim().toLowerCase()),
      );
  const current = all.find((i) => i.id === selected);
  const open = task === "open",
    scan = task === "scan";
  return (
    <section className="box ops-monitor">
      <div className="row">
        <h2>
          <AlertTriangle /> {summary ? "Recent incidents" : "Incident register"}
        </h2>
        <span>
          {all.filter((r) => r.status !== "resolved").length} unresolved
        </span>
      </div>
      {!summary && (
        <>
          <label>
            Search incidents
            <input
              type="search"
              value={term}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <details>
            <summary>Detection thresholds · configured window</summary>
            <Facts
              rows={Object.entries(feed.thresholds).map(([k, v]) => [
                words(k),
                v,
              ])}
            />
            <p>
              Broken ledger links and failed integrity checks from the last five
              minutes also trigger critical incidents. Scans are operator
              initiated. Incomplete counts are skipped.
            </p>
          </details>
          {admin && (
            <div className="row">
              <button
                disabled={busy}
                onClick={() => {
                  pick("");
                  choose("open");
                }}
              >
                Open incident
              </button>
              <button
                disabled={busy}
                onClick={() => {
                  pick("");
                  choose("scan");
                }}
              >
                Evaluate thresholds
              </button>
            </div>
          )}
        </>
      )}
      {!rows.length ? (
        <p>No matching incidents.</p>
      ) : (
        <div className="ops-list">
          <table>
            <thead>
              <tr>
                <th>Service</th>
                <th>Severity</th>
                <th>Status</th>
                <th>Updated</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((i) => (
                <tr key={i.id}>
                  <td>
                    {summary ? (
                      i.service
                    ) : (
                      <button
                        disabled={busy}
                        onClick={() => {
                          choose("");
                          pick(i.id);
                        }}
                      >
                        {i.service} · {words(i.rule)}
                      </button>
                    )}
                  </td>
                  <td>{i.severity}</td>
                  <td>{i.status}</td>
                  <td>{date(i.history.at(-1)!.at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {current && (
        <div>
          <h3>
            {current.service} · {current.status}
          </h3>
          <code>{current.id}</code>
          {current.value !== null && (
            <p>
              {words(current.rule)} · {current.value}
            </p>
          )}
          {current.history.map((h) => (
            <p key={h.action}>
              {date(h.at)} · {h.action} · {words(h.reason)} · {h.reference}
              <br />
              Staff {h.actor}
            </p>
          ))}
          {admin && current.status !== "resolved" && (
            <button
              disabled={busy}
              onClick={() =>
                choose(current.status === "open" ? "acknowledge" : "resolve")
              }
            >
              {current.status === "open" ? "Acknowledge" : "Resolve"}
            </button>
          )}
        </div>
      )}
      {error && <p role="status">{error}</p>}
      {task && (
        <form
          className="box"
          key={task}
          onSubmit={async (e) => {
            e.preventDefault();
            wait(true);
            fail("");
            const values = Object.fromEntries(new FormData(e.currentTarget));
            try {
              const incidents = await api<Incident[]>(
                scan ? "incidents/scan" : "incidents/change",
                {
                  ...values,
                  confirm: true,
                  ...(scan ? {} : { action: task }),
                  ...(current
                    ? { incident: current.id, revision: current.revision }
                    : {}),
                },
              );
              set({ ...feed, incidents });
              choose("");
              fail(
                scan
                  ? "Scan completed. Check the incident register."
                  : "Incident updated.",
              );
            } catch {
              fail(
                "Action not confirmed. Refresh and check history before retrying.",
              );
            } finally {
              wait(false);
            }
          }}
        >
          <h3>Confirm {task}</h3>
          {open && (
            <>
              <label>
                Affected service
                <select name="service">
                  {[
                    "gateway",
                    "provider",
                    "governance",
                    "evaluator",
                    "database",
                    "receipts",
                    "ledger",
                    "customer service",
                    "staff",
                  ].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
              <label>
                Severity
                <select name="severity">
                  {["low", "medium", "high", "critical"].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
            </>
          )}
          {scan ? (
            <p>
              Open incidents for current breaches. This never resolves existing
              incidents.
            </p>
          ) : (
            <label>
              Reason
              <select name="reason">
                {(open
                  ? ["service_disruption"]
                  : task === "acknowledge"
                    ? ["investigating"]
                    : ["verified_recovery", "false_alarm"]
                ).map((s) => (
                  <option key={s} value={s}>
                    {words(s)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Approval reference
            <input
              name="reference"
              pattern="[A-Z]{2,10}-[0-9]{1,10}"
              placeholder="OPS-123"
              required
            />
          </label>
          <label className="ops-consent">
            <input type="checkbox" required /> I confirm this action
          </label>
          <button disabled={busy} className="primary">
            Confirm {task}
          </button>{" "}
          <button type="button" disabled={busy} onClick={() => choose("")}>
            Cancel
          </button>
        </form>
      )}
    </section>
  );
}
