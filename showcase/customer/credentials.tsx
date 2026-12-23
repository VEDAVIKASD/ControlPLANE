import { useState } from "react";
import { Plus, KeyRound } from "lucide-react";
import { State, Blank, Facts } from "./parts";
import { Modal } from "./ui";
import { api, useLoad } from "./client";
import { Panel, Wait, useAction, useSpace } from "./ui";
import { useConfig } from "./data";
type Key = { id: string; name: string; scope: string; revoked: boolean };
export function Keys() {
  const { root, builder, manager } = useSpace(),
    path = root + "/keys",
    q = useLoad<Key[]>(builder ? path : ""),
    a = useAction();
  const [creating, C] = useState(false);
  if (!builder)
    return (
      <Panel title="Read-only access">
        Ask an owner to grant developer access to manage keys.
      </Panel>
    );
  async function issue(url: string, body?: object) {
    const r = await api<{ key?: string }>(url, "POST", body);
    C(false);
    if (r.key) a.show(r.key);
    q.reload();
  }
  return (
    <>
      {a.feedback}
      <div className="row">
        <p>
          Give each integration its own key and the narrowest required scope.
        </p>
        <button className="primary" onClick={() => C(true)}>
          <Plus size={16} />
          New API key
        </button>
      </div>
      {creating && (
        <Modal title="Create a scoped key" close={() => C(false)}>
          <p>
            Inference keys submit governed requests. Audit read keys inspect
            workspace events and verify receipts.
          </p>
          <form
            className="stack"
            onSubmit={a.form((f) => {
              C(false);
              return issue(path, Object.fromEntries(f));
            })}
          >
            <label>
              Key name
              <input required name="name" maxLength={100} />
            </label>
            <label>
              Scope
              <select name="scope">
                <option value="inference">Inference</option>
                <option value="audit:read">Audit read</option>
              </select>
            </label>
            <button disabled={a.busy} className="primary">
              Create key
            </button>
          </form>
          <p>
            Secrets appear once. Store them in a server-side secret manager.
            Rotate or revoke to end access.
          </p>
        </Modal>
      )}
      <Panel title={manager ? "Workspace keys" : "Your keys"}>
        <p>
          Only record IDs are available. Key prefixes and lifetime dates are not
          stored.
        </p>
        {!q.data ? (
          <Wait {...q} />
        ) : !q.data.length ? (
          <Blank title="No API keys yet">
            Choose New API key and store the one-time secret in your server’s
            secret manager.
          </Blank>
        ) : (
          q.data.map((k) => (
            <div className="item" key={k.id}>
              <div>
                <div className="inline">
                  <KeyRound size={15} />
                  <b>{k.name}</b>
                  <State
                    value={k.revoked ? "Revoked" : "Active"}
                    tone={k.revoked ? "BLOCK" : "ALLOW"}
                  />
                </div>
                <p>
                  ID {k.id.slice(0, 8)} · {k.scope}
                </p>
              </div>
              {!k.revoked && (
                <div className="row">
                  {["Rotate", "Revoke"].map((x) => (
                    <button
                      key={x}
                      disabled={a.busy}
                      onClick={() =>
                        a.ask(
                          x +
                            " " +
                            k.name +
                            "? Existing integrations using this key will stop working.",
                          () =>
                            issue(path + "/" + k.id + "/" + x.toLowerCase()),
                        )
                      }
                    >
                      {x}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
      </Panel>
    </>
  );
}
export function Integration() {
  const { manager, root } = useSpace(),
    q = useConfig(),
    a = useAction(),
    c = q.data;
  if (!c) return <Wait {...q} />;
  const path = root + "/provider";
  return (
    <>
      {a.feedback}
      <div className="grid2">
        <Panel title="Google Gemini">
          <Facts
            rows={[
              ["Model", c.model],
              [
                "Workspace key",
                <State
                  value={c.credential_configured ? "Stored" : "Not configured"}
                  tone={c.credential_configured ? "MODIFY" : ""}
                />,
              ],
              ["Live connectivity", "Unverified"],
              [
                "Shared access",
                c.shared_inference ? "Authorized" : "Unavailable",
              ],
            ]}
          />
          <p className="notice">
            Saving checks encrypted storage only. Replacing or removing a key
            clears evaluator consent.
          </p>
          <p>
            Evaluation · {c.mode} ·{" "}
            {Object.entries(c.permissions || {})
              .filter(([, v]) => v)
              .map(([k]) => k)
              .join(", ") || "No permissions"}{" "}
            · <a href="/console/policies#governance">Review permissions</a>
          </p>
          {process.env.NEXT_PUBLIC_LOCAL_REHEARSAL === "1" ? (
            <p>Provider connections are disabled in this rehearsal.</p>
          ) : manager ? (
            <>
              <form
                onSubmit={a.form(async (f) => {
                  async function save() {
                    await api(path, "PUT", Object.fromEntries(f));
                    q.reload();
                  }
                  if (c.credential_configured)
                    a.ask("Replace this workspace’s Gemini credential?", save);
                  else await save();
                })}
              >
                <label>
                  Workspace Gemini key
                  <input
                    type="password"
                    name="api_key"
                    autoComplete="off"
                    required
                  />
                </label>
                <button className="primary" disabled={a.busy}>
                  {c.credential_configured ? "Replace" : "Save"} credential
                </button>
              </form>
              {c.credential_configured && (
                <button
                  disabled={a.busy}
                  onClick={() =>
                    a.ask(
                      "Remove the stored connection? Workspace inference may stop.",
                      async () => {
                        await api(path, "DELETE");
                        q.reload();
                      },
                    )
                  }
                >
                  Remove credential
                </button>
              )}
            </>
          ) : (
            <p>Ask your workspace administrator to manage this connection.</p>
          )}
        </Panel>
        {process.env.NEXT_PUBLIC_LOCAL_REHEARSAL === "1" ? (
          <Panel title="Local simulation">
            <p>Try governance without a provider key. All examples use synthetic data.</p>
            <a href="/#gateway-demo">Run the gateway demo →</a>
          </Panel>
        ) : <Panel title="Connect your provider">
          <ol className="instructions">
            <li>
              Get a Gemini Developer API key for your approved Google project.
            </li>
            <li>
              Save the key here. It is encrypted for this workspace and never
              displayed again.
            </li>
            <li>
              Create a ControlPlane inference key. Use that key in your backend
              instead of your provider key.
            </li>
          </ol>
          <a href="/console/api-keys">Manage API keys →</a>
        </Panel> }
      </div>
    </>
  );
}
