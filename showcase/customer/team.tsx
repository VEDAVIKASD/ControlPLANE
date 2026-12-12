import { api, base, useLoad } from "./client";
import { Panel, Wait, useAction, useSpace } from "./ui";
type Member = { id: string; role: string; email: string };
export function Team() {
  const { root, ws, manager, switchTo } = useSpace(),
    q = useLoad<Member[]>(manager ? root + "/members" : ""),
    a = useAction();
  const roles =
    ws.role === "owner"
      ? ["viewer", "developer", "admin"]
      : ["viewer", "developer"];
  return (
    <>
      {a.feedback}
      <div className="grid2">
        <Panel title="Join a workspace">
          <form
            onSubmit={a.form(async (f) =>
              switchTo(
                (
                  await api<{ id: string }>(
                    base + "/invitations/redeem",
                    "POST",
                    Object.fromEntries(f),
                  )
                ).id,
              ),
            )}
          >
            <label>
              Invitation code
              <input type="password" required name="code" autoComplete="off" />
            </label>
            <button disabled={a.busy}>Join workspace</button>
          </form>
        </Panel>
        {manager && (
          <Panel title="Invite an existing user">
            <form
              onSubmit={a.form(async (f) =>
                a.show(
                  (
                    await api<{ invitation_code: string }>(
                      root + "/invitations",
                      "POST",
                      Object.fromEntries(f),
                    )
                  ).invitation_code,
                ),
              )}
            >
              <label>
                Access level
                <select name="role">
                  {roles.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </label>
              <button disabled={a.busy}>Create invitation</button>
            </form>
            <p>
              Send the single-use code privately. It expires after 24 hours.
            </p>
          </Panel>
        )}
      </div>
      <Panel title="Members">
        {!manager ? (
          <p>Only owners and administrators can manage the directory.</p>
        ) : !q.data ? (
          <Wait {...q} />
        ) : (
          q.data.map((m) => {
            const url = root + "/members/" + m.id;
            return (
              <div key={m.id} className="row">
                <div>
                  <b>{m.email}</b>
                  <p>{m.role}</p>
                </div>
                {roles.includes(m.role) && (
                  <div className="row">
                    <select
                      aria-label={"Role of " + m.email}
                      disabled={a.busy}
                      value={m.role}
                      onChange={(e) => {
                        const role = e.target.value;
                        a.ask(
                          "Change " +
                            m.email +
                            " to " +
                            role +
                            "? Viewer access revokes their keys.",
                          async () => {
                            await api(url, "PUT", { role });
                            q.reload();
                          },
                        );
                      }}
                    >
                      {roles.map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                    <button
                      disabled={a.busy}
                      onClick={() =>
                        a.ask(
                          "Remove " +
                            m.email +
                            " and revoke their workspace keys?",
                          async () => {
                            await api(url, "DELETE");
                            q.reload();
                          },
                        )
                      }
                    >
                      Remove
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </Panel>
    </>
  );
}
export function SettingsPage() {
  const { ws, list, email, switchTo } = useSpace(),
    a = useAction(),
    orgs = new Map(
      list
        .filter((w) => w.role === "owner")
        .map((w) => [w.organization_id, w.organization]),
    );
  return (
    <>
      {a.feedback}
      <div className="grid2">
        <Panel title="Account">
          <b>{email}</b>
          <p>
            {ws.organization} / {ws.name} · {ws.role}
          </p>
          <code>{ws.id}</code>
          <a href="/recover">Reset password with recovery code</a>
          <p>
            Recovery invalidates existing sessions and account-issued keys. Save
            the replacement recovery code.
          </p>
          <button
            disabled={a.busy}
            onClick={() =>
              a.run(async () => {
                await api(base + "/logout", "POST");
                sessionStorage.removeItem("space");
                location.replace("/login");
              })
            }
          >
            Sign out of this session
          </button>
        </Panel>
        <Panel title="Create workspace">
          <form
            onSubmit={a.form(async (f) => {
              const org = f.get("org");
              switchTo(
                (
                  await api<{ id: string }>(base + "/workspaces", "POST", {
                    name: f.get("name"),
                    ...(org ? { organization_id: org } : {}),
                  })
                ).id,
              );
            })}
          >
            <label>
              Workspace name
              <input name="name" required maxLength={100} />
            </label>
            <label>
              Organization
              <select name="org">
                <option value="">New organization with same name</option>
                {[...orgs].map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <button className="primary" disabled={a.busy}>
              Create workspace
            </button>
          </form>
        </Panel>
      </div>
    </>
  );
}
