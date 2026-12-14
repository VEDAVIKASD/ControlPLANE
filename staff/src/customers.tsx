import { Monitor, type Api } from "./monitoring";
import { useState } from "react";
import { Building2, UserPlus } from "lucide-react";

type Space = {
  id: string;
  name: string;
  organization_id: string;
  organization: string;
};
type Customer = {
  id: string;
  email: string;
  state: string;
  revision: number;
  expires: number | null;
  spaces: Space[];
};
export type Page = { customers: Customer[]; more: boolean };
const actions = {
  provision: [
    "Provision customer",
    "onboarding",
    "Create an account and its first organization and workspace. Access starts after private activation.",
  ],
  organization: [
    "Add organization",
    "onboarding",
    "Create an organization and first workspace for this owner.",
  ],
  workspace: [
    "Add workspace",
    "onboarding",
    "Give the existing owner access to a new workspace.",
  ],
  reissue: [
    "Replace activation",
    "verified_activation",
    "The previous setup digest will stop working.",
  ],
  recover: [
    "Start recovery",
    "verified_recovery",
    "Invalidate the password, recovery code, sessions, keys and invitations. Owned workspaces will pause until activation.",
  ],
  suspend: [
    "Suspend access",
    "access_review",
    "Block sign-in and pause all owned workspaces for every member. Revoke sessions, keys and invitations.",
  ],
  reactivate: [
    "Reactivate",
    "access_review",
    "Restore account access. Revoked keys stay revoked. Pending accounts still need a fresh activation.",
  ],
  offboard: [
    "Offboard permanently",
    "offboarding",
    "End account access, remove memberships and disconnect providers in all owned workspaces. History is retained. This cannot be undone.",
  ],
} as const;
type Action = keyof typeof actions;
type Props = {
  role: string;
  busy: boolean;
  page: Page;
  setPage: (v: Page) => void;
  api: Api;
  run: (f: () => Promise<void>) => Promise<void>;
  notify: (s: string) => void;
  history: (id: string) => void;
};
export function Customers({
  role,
  busy,
  page,
  setPage,
  api,
  run,
  notify,
  history,
}: Props) {
  const [term, search] = useState(""),
    [query, filter] = useState(""),
    [selected, pick] = useState<Customer>(),
    [edit, show] = useState<{ action: Action; operation: string }>();
  const admin = role === "security_admin",
    builder = admin || role === "provisioning_admin";
  function begin(action: Action) {
    show({ action, operation: crypto.randomUUID() });
  }
  async function load(value: string, after?: string) {
    const next = await api<Page>("customers/search", {
      action: "directory",
      search: value,
      after,
    });
    setPage(next);
    filter(value);
    pick(undefined);
    show(undefined);
  }
  const a = edit?.action;
  const ticket = a === "provision" || a === "recover" || a === "reissue";
  const orgs = new Map(
    selected?.spaces.map((s) => [s.organization_id, s.organization]),
  );
  return (
    <div className="customers">
      <section className="box">
        <div className="row">
          <h2>Customer directory</h2>
          {builder && (
            <button
              disabled={busy}
              className="primary"
              onClick={() => {
                pick(undefined);
                begin("provision");
              }}
            >
              <UserPlus size={16} />
              New customer
            </button>
          )}
        </div>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            run(() => load(term));
          }}
        >
          <label>
            Search email or organization, workspace or ID
            <input
              type="search"
              maxLength={100}
              value={term}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <button disabled={busy}>Search directory</button>
        </form>
        {!page.customers.length && <p>No matching customers.</p>}
        {page.customers.map((c) => (
          <button
            key={c.id}
            className="customer-row"
            aria-pressed={selected?.id === c.id}
            disabled={busy}
            onClick={() => {
              show(undefined);
              pick(c);
            }}
          >
            <span>{c.email}</span>
            <span>
              {c.spaces[0]?.organization} · {c.spaces.length} workspaces
            </span>
            <strong>{c.state}</strong>
          </button>
        ))}
        {page.more && (
          <button
            disabled={busy}
            onClick={() => run(() => load(query, page.customers.at(-1)?.id))}
          >
            Next 25
          </button>
        )}
      </section>
      {selected && (
        <section className="box">
          <div className="row">
            <h2>{selected.email}</h2>
            <strong>{selected.state}</strong>
          </div>
          <p>
            Revision {selected.revision} · <code>{selected.id}</code>
          </p>
          {!!selected.expires && (
            <p>
              Setup deadline ·{" "}
              {new Date(selected.expires * 1000).toLocaleString()}
            </p>
          )}
          <WorkspaceMetrics key={selected.id} customer={selected} api={api} />
          {Array.from(orgs, ([id, name]) => (
            <div key={id}>
              <h3>
                <Building2 size={15} /> {name}
              </h3>
              <small>{id}</small>
              {selected.spaces
                .filter((s) => s.organization_id === id)
                .map((s) => (
                  <div key={s.id}>
                    {s.name} · <code>{s.id}</code>
                  </div>
                ))}
            </div>
          ))}
          <div className="row">
            {(Object.keys(actions) as Action[])
              .filter((k) => {
                const status = selected.state;
                if (status === "offboarded") return false;
                if (k === "workspace" || k === "organization")
                  return builder && status === "active";
                if (!admin) return false;
                if (k === "recover") return status === "active";
                if (k === "reissue")
                  return ["pending", "expired", "recovering"].includes(status);
                if (k === "suspend") return status !== "suspended";
                if (k === "reactivate") return status === "suspended";
                return k === "offboard";
              })
              .map((k) => (
                <button key={k} disabled={busy} onClick={() => begin(k)}>
                  {actions[k][0]}
                </button>
              ))}
            {admin && (
              <button disabled={busy} onClick={() => history(selected.id)}>
                Action history
              </button>
            )}
          </div>
        </section>
      )}
      {edit && a && (
        <section className="box">
          <h2>{actions[a][0]}</h2>
          <p>{actions[a][2]}</p>
          <form
            key={edit.operation}
            onSubmit={(e) => {
              e.preventDefault();
              const data = Object.fromEntries(new FormData(e.currentTarget));
              run(async () => {
                const body = {
                  ...data,
                  action: a,
                  operation: edit.operation,
                  reason: actions[a][1],
                  confirm: true,
                  verified: ticket,
                  account: selected?.id,
                  revision: selected?.revision,
                };
                const result = await api<{ operation: string }>(
                  "customers/change",
                  body,
                );
                show(undefined);
                pick(undefined);
                notify(
                  "Recorded " +
                    actions[a][0].toLowerCase() +
                    " · " +
                    result.operation,
                );
                await load(String(data.email || selected?.email || ""));
                search(String(data.email || selected?.email || ""));
              });
            }}
          >
            {a === "provision" && (
              <label>
                Customer email
                <input required type="email" name="email" maxLength={254} />
              </label>
            )}
            {(a === "provision" || a === "organization") && (
              <label>
                Organization name
                <input required name="organization" maxLength={100} />
              </label>
            )}
            {a === "workspace" && (
              <label>
                Organization
                <select required name="organization_id">
                  {Array.from(orgs, ([id, name]) => (
                    <option key={id} value={id}>
                      {name} · {id.slice(0, 8)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {(a === "provision" ||
              a === "organization" ||
              a === "workspace") && (
              <label>
                Workspace name
                <input required name="workspace" maxLength={100} />
              </label>
            )}
            {ticket && (
              <>
                <p>
                  Have the customer generate a private setup digest on their
                  activation page. Never request a password or code.
                </p>
                <label>
                  Customer digest
                  <input
                    required
                    autoComplete="off"
                    name="digest"
                    pattern="[a-f0-9]{64}"
                  />
                </label>
                <label className="row">
                  <input required type="checkbox" />I verified the customer
                  identity and digest independently.
                </label>
              </>
            )}
            <label>
              Approval reference · {actions[a][1].replaceAll("_", " ")}
              <input
                name="reference"
                required
                pattern="[A-Z]{2,10}-[0-9]{1,10}"
                placeholder="OPS-123"
              />
            </label>
            <label className="row">
              <input type="checkbox" required />I confirm this action
              {selected ? " for " + selected.email : ""}.
            </label>
            <div className="row">
              <button className="primary" disabled={busy}>
                Confirm {actions[a][0].toLowerCase()}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => show(undefined)}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}
    </div>
  );
}

function WorkspaceMetrics({ customer, api }: { customer: Customer; api: Api }) {
  const [id, set] = useState("");
  if (!customer.spaces.length) return <p>No workspaces.</p>;
  return (
    <div>
      <label>
        Workspace monitoring
        <select value={id} onChange={(e) => set(e.target.value)}>
          <option value="">Choose a workspace</option>
          {customer.spaces.map((s) => (
            <option value={s.id} key={s.id}>
              {s.organization} · {s.name}
            </option>
          ))}
        </select>
      </label>
      {id && (
        <Monitor key={id} account={customer.id} workspace={id} api={api} />
      )}
    </div>
  );
}
