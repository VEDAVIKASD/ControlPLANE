import { api, useLoad } from "./client";
import { Panel, Wait, useAction, useSpace } from "./ui";
import { useConfig } from "./data";
type Key = { id: string; name: string; scope: string; revoked: boolean };
export function Keys() {
  const { root, builder, manager } = useSpace(),
    path = root + "/keys",
    q = useLoad<Key[]>(builder ? path : ""),
    a = useAction();
  if (!builder)
    return (
      <Panel title="Read-only access">
        Ask an owner to grant developer access to manage keys.
      </Panel>
    );
  async function issue(url: string, body?: object) {
    const r = await api<{ key?: string }>(url, "POST", body);
    if (r.key) a.show(r.key);
    q.reload();
  }
  return (
    <>
      {a.feedback}
      <Panel title="Create a scoped key">
        <form
          className="filters"
          onSubmit={a.form((f) => issue(path, Object.fromEntries(f)))}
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
      </Panel>
      <Panel title={manager ? "Workspace keys" : "Your keys"}>
        <p>
          Only record IDs are available. Key prefixes and lifetime dates are not
          stored.
        </p>
        {!q.data ? (
          <Wait {...q} />
        ) : !q.data.length ? (
          <p>No keys issued yet.</p>
        ) : (
          q.data.map((k) => (
            <div className="row" key={k.id}>
              <div>
                <b>{k.name}</b>
                <p>
                  ID {k.id.slice(0, 8)} · {k.scope} ·{" "}
                  {k.revoked ? "Revoked" : "Active"}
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
          <code>{c.model}</code>
          <b>
            {c.credential_configured
              ? "Workspace credential stored"
              : "No workspace credential"}
          </b>
          <p>
            Live connectivity has not been checked. Shared access ·{" "}
            {c.shared_inference ? "Authorized" : "Unavailable"}
          </p>
          {manager ? (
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
        <Panel title="Connect your provider">
          <p>
            1. Obtain a Gemini Developer API key for your organization’s
            approved Google project.
          </p>
          <p>
            2. Save it here. The service encrypts it for this workspace and
            never returns the stored value.
          </p>
          <p>
            3. Create an inference key under API keys. Use the ControlPlane key
            in your backend. Only send approved data.
          </p>
          <a href="/console/api-keys">Manage API keys →</a>
        </Panel>
      </div>
    </>
  );
}
