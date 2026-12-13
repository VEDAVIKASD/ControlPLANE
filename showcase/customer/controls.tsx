import { useState } from "react";
import { api, useLoad } from "./client";
import { Panel, Wait, useAction, useSpace } from "./ui";
type Passage = {
  source: string;
  text: string;
  current: boolean;
  conflict: boolean;
  version: number;
  actor: string;
  approved_at: number;
};
const grants = {
  input: "Conversation for input assessment",
  output: "Generated claims for output assessment",
  evidence: "Relevant approved passages with output claims",
};
type Settings = {
  revision: number;
  connection: string;
  mode: string;
  permissions: Record<keyof typeof grants, boolean>;
  limits: { calls: number; reserve: number; seconds: number; failure: string };
  output_tokens: number;
  sources: Passage[];
};
export function Controls({ refresh }: { refresh: () => void }) {
  const { root } = useSpace(),
    url = root + "/governance",
    q = useLoad<Settings>(url),
    c = q.data,
    a = useAction();
  const [selected, select] = useState<string>();
  if (!c) return <Wait {...q} />;
  const p = c.sources.find((x) => x.source === selected);
  function confirm(label: string, change: object) {
    a.ask(label, async () => {
      await api(url, "PUT", { revision: c!.revision, ...change });
      select(undefined);
      q.reload();
      refresh();
    });
  }
  return (
    <div className="grid2" id="governance">
      {a.feedback}
      <Panel title="Governance mode">
        <p>Owner controls · Revision {c.revision}</p>
        <p>
          Standard runs local checks only. Enhanced adds authorized checks when
          relevant. Strict holds requests when required checks or evidence are
          unavailable.
        </p>
        <form
          key={c.revision}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget),
              mode = f.get("mode");
            const permissions = Object.fromEntries(
              Object.keys(grants).map((k) => [
                k,
                mode !== "standard" && f.has(k),
              ]),
            );
            const calls = Number(f.get("calls"));
            confirm(
              mode === "standard"
                ? "Return to local enforcement and withdraw all evaluator permissions?"
                : "Apply " +
                    mode +
                    " with " +
                    c.connection +
                    " Gemini? Authorized data: " +
                    (Object.keys(permissions)
                      .filter((k) => permissions[k])
                      .join(", ") || "none") +
                    ". Up to " +
                    calls +
                    " extra quota-consuming requests per generation.",
              {
                controls: {
                  mode,
                  permissions,
                  connection: c.connection,
                  output_tokens: Number(f.get("output_tokens")),
                  limits: {
                    calls,
                    reserve: Number(f.get("reserve")),
                    seconds: Number(f.get("seconds")),
                    failure: f.get("failure"),
                  },
                },
              },
            );
          }}
        >
          <label>
            Governance mode
            <select name="mode" defaultValue={c.mode}>
              {["standard", "enhanced", "strict"].map((m) => (
                <option value={m} key={m}>
                  {m[0].toUpperCase() + m.slice(1)}
                </option>
              ))}
            </select>
          </label>
          <fieldset className="stack">
            <legend>Gemini evaluator · {c.connection}</legend>
            <p>
              Each assessment consumes additional provider quota. Output checks
              require both claim and evidence consent. Clear permissions to
              withdraw. Saving Standard clears all three.
            </p>
            {(Object.keys(grants) as (keyof typeof grants)[]).map((k) => (
              <label key={k}>
                <span>
                  <input
                    type="checkbox"
                    name={k}
                    style={{ width: "auto" }}
                    defaultChecked={c.permissions[k]}
                  />{" "}
                  {grants[k]}
                </span>
              </label>
            ))}
          </fieldset>
          <details>
            <summary>
              Assessment limits · {c.limits.calls} calls per request
            </summary>
            <label>
              Call limit
              <input
                name="calls"
                type="number"
                required
                min="0"
                max="9"
                defaultValue={c.limits.calls}
              />
            </label>
            <label>
              Token reserve
              <input
                name="reserve"
                type="number"
                required
                min="0"
                max="32000"
                defaultValue={c.limits.reserve}
              />
            </label>
            <label>
              Output tokens per assessment
              <input
                name="output_tokens"
                type="number"
                min="64"
                max="256"
                required
                defaultValue={c.output_tokens}
              />
            </label>
            <label>
              Timeout in seconds
              <input
                name="seconds"
                type="number"
                min="0.01"
                step="any"
                max="10"
                required
                defaultValue={c.limits.seconds}
              />
            </label>
            <label>
              Assessment failure
              <select name="failure" defaultValue={c.limits.failure}>
                <option>ESCALATE</option>
                <option>BLOCK</option>
              </select>
            </label>
          </details>
          <button disabled={a.busy}>Save governance</button>
        </form>
      </Panel>
      <Panel title="Workspace evidence">
        <p>
          Approve business facts for this workspace only. Archive obsolete
          sources and flag disputed versions. Keep private data and credentials
          out of evidence.
        </p>
        <label>
          Evidence version
          <select
            value={p?.source || ""}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">New source</option>
            {c.sources.map((s) => (
              <option key={s.source} value={s.source}>
                {s.source} · v{s.version} · {s.current ? "Active" : "Archived"}
                {s.conflict ? " · Conflict" : ""}
              </option>
            ))}
          </select>
        </label>
        {p && (
          <p>
            Approved by {p.actor} ·{" "}
            {new Date(p.approved_at * 1000).toLocaleString()}
          </p>
        )}
        <form
          key={p?.source || "new"}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            confirm("Save this evidence version for future requests?", {
              passage: {
                source: f.get("source"),
                text: f.get("text"),
                current: f.has("current"),
                conflict: f.has("conflict"),
              },
            });
          }}
        >
          <label>
            Source identifier
            <input
              name="source"
              required
              maxLength={64}
              pattern="[a-zA-Z0-9_.\\-]+"
              defaultValue={p?.source}
              readOnly={!!p}
            />
          </label>
          <label>
            Approved text
            <textarea
              name="text"
              required
              maxLength={1200}
              rows={5}
              defaultValue={p?.text}
            />
          </label>
          <label>
            <span>
              <input
                type="checkbox"
                style={{ width: "auto" }}
                name="current"
                defaultChecked={p?.current ?? true}
              />{" "}
              Active · clear to archive
            </span>
          </label>
          <label>
            <span>
              <input
                type="checkbox"
                style={{ width: "auto" }}
                name="conflict"
                defaultChecked={p?.conflict}
              />{" "}
              Disputed source
            </span>
          </label>
          <button disabled={a.busy}>Approve evidence version</button>
        </form>
      </Panel>
    </div>
  );
}
