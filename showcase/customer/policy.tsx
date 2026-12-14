import { Controls } from "./controls";
import { useState } from "react";
import { Facts, State } from "./parts";
import { api } from "./client";
import { useSpace, Panel, Wait, useAction } from "./ui";
import { useConfig } from "./data";
function Appetite({ initial }: { initial: number }) {
  const [v, V] = useState(String(initial));
  return (
    <>
      <label>
        Risk appetite
        <input
          aria-label="Risk appetite"
          type="range"
          min="0"
          max="1"
          step="0.01"
          value={v}
          onChange={(e) => V(e.target.value)}
        />
      </label>
      <div className="row">
        <small>Permissive</small>
        <small>Strict</small>
      </div>
      <label>
        Exact threshold setting
        <input
          name="risk"
          type="number"
          min="0"
          max="1"
          step="0.01"
          required
          value={v}
          onChange={(e) => V(e.target.value)}
        />
      </label>
    </>
  );
}
export function Policies() {
  const { root, ws, manager } = useSpace(),
    q = useConfig(),
    a = useAction(),
    c = q.data;
  if (!c) return <Wait {...q} />;
  const r = c.rules,
    t = r.tool_calls;
  return (
    <>
      {a.feedback}
      <div className="grid2">
        <Panel
          title={c.policies.find((p) => p.id === c.policy)?.name || c.policy}
        >
          <div className="inline">
            <State value="Assigned" tone="MODIFY" />
            <span className="mono">{c.policy}</span>
          </div>
          <p>{r.description}</p>
          {c.policy_seen ? (
            <p>Policy review acknowledged</p>
          ) : (
            <button
              disabled={a.busy}
              onClick={() =>
                a.run(async () => {
                  await api(root + "/acknowledgments", "POST", {
                    step: "policy",
                    subject: c.policy,
                  });
                  q.reload();
                })
              }
            >
              Acknowledge policy review
            </button>
          )}
          <p>New requests record the effective policy fingerprint.</p>
          {manager && (
            <form
              onSubmit={a.form(async (f) => {
                const policy = String(f.get("policy"));
                a.ask("Assign " + policy + " to future requests?", async () => {
                  await api(root + "/policy", "PUT", { policy });
                  q.reload();
                });
              })}
            >
              <label>
                Assigned policy
                <select name="policy" defaultValue={c.policy}>
                  {c.policies.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <button disabled={a.busy}>Assign policy</button>
            </form>
          )}
        </Panel>
        <Panel title="Enforcement">
          <div className="inline">
            {r.allowed_remediations.map((k) => (
              <State key={k} value={k} tone={k} />
            ))}
          </div>
          <Facts
            rows={[
              ["Unverified claims", r.unverifiable_handling],
              ["Detector failure", r.fail_mode],
              ["Personal data", r.pii.enabled ? r.pii.remediation : "Disabled"],
            ]}
          />
          <p className="notice">
            Higher values trigger intervention sooner. The midpoint keeps the
            policy defaults. This control cannot disable mandatory input holds,
            required evaluation or tool checks.
          </p>
          <p>Risk appetite · {c.appetite}</p>
          {manager && (
            <form
              onSubmit={a.form(async (f) => {
                const value = Number(f.get("risk"));
                a.ask(
                  "Apply risk appetite " + value + " to future requests?",
                  async () => {
                    await api(
                      "/api/risk-appetite/" + ws.id,
                      "PUT",
                      { risk_appetite: value },
                      ws.id,
                    );
                    q.reload();
                  },
                );
              })}
            >
              <Appetite key={c.appetite} initial={c.appetite} />
              <button disabled={a.busy}>Update appetite</button>
            </form>
          )}
        </Panel>
        <Panel title="Evidence and scrutiny">
          <div>
            <State value={c.mode} tone="MODIFY" />
          </div>
          <p>
            {c.mode === "strict"
              ? "Input and eligible output claims require semantic evaluation. Missing or conflicting evidence withholds the response."
              : c.mode === "enhanced"
                ? "Authorized semantic checks run on selected conversations and unresolved claims with evidence."
                : "Local checks only. Unverified claims follow policy."}
          </p>
          <p>
            Revision {c.revision} · {c.sources} active sources. Mandatory local
            checks are always on.
          </p>
          {ws.role === "owner" && (
            <a href="#governance">Manage governance and evidence ↓</a>
          )}
          {c.limits && (
            <p>
              Assessment limit · {c.limits.calls}
              <br />
              Assessment failure · {c.limits.failure}
            </p>
          )}
        </Panel>
        <Panel title="Tool restrictions">
          <p>
            Tool proposals · {t.enabled ? "Checked by policy" : "Blocked"}
            <br />
            Consequential sinks · {t.consequential_sinks.join(", ") || "None"}
            <br />
            Tainted arguments · {t.tainted_argument_action}
            <br />
            Verified provenance ·{" "}
            {t.require_verified_provenance ? "Required by gate" : "Optional"}
          </p>
          <p>
            The gate checks whether an action could pass untrusted data to a
            sensitive destination. The gateway never executes proposed calls.
          </p>
        </Panel>
      </div>
      {ws.role === "owner" && <Controls refresh={q.reload} />}
    </>
  );
}
