import { api } from "./client";
import { useSpace, Panel, Wait, useAction } from "./ui";
import { useConfig } from "./data";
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
          <code>{c.policy}</code>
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
          <p>Effective fingerprints are recorded on scrutinized events.</p>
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
          <p>{r.allowed_remediations.join(" · ")}</p>
          <p>
            Unknown claims · {r.unverifiable_handling}
            <br />
            Detector failure · {r.fail_mode}
            <br />
            Personal data · {r.pii.enabled ? r.pii.remediation : "Disabled"}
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
              <label>
                Appetite (0 permissive to 1 strict)
                <input
                  type="number"
                  name="risk"
                  min={0}
                  max={1}
                  step=".01"
                  defaultValue={c.appetite}
                  required
                />
              </label>
              <button disabled={a.busy}>Update appetite</button>
            </form>
          )}
        </Panel>
        <Panel title="Evidence and scrutiny">
          <b>{c.mode}</b>
          <p>
            {c.mode === "required"
              ? "Input and eligible output claims require semantic evaluation. Missing or conflicting evidence withholds the response."
              : "No mandatory external judge. Unverified claims follow policy."}
          </p>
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
            Policy tool gate · {t.enabled ? "Enabled" : "Disabled"}
            <br />
            Consequential sinks · {t.consequential_sinks.join(", ") || "None"}
            <br />
            Tainted arguments · {t.tainted_argument_action}
            <br />
            Verified provenance ·{" "}
            {t.require_verified_provenance ? "Required by gate" : "Optional"}
          </p>
          <p>The gateway evaluates proposed calls and does not execute them.</p>
        </Panel>
      </div>
    </>
  );
}
