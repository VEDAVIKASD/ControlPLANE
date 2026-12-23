import { Monitor, Incidents } from "./monitoring";
import { Customers, type Page } from "./customers";
import { QRCodeSVG } from "qrcode.react";

import { useEffect, useRef, useState, FormEvent } from "react";
import {
  Building2,
  AlertTriangle,
  ShieldCheck,
  LayoutDashboard,
  Users,
  ScrollText,
  KeyRound,
  Sun,
  Moon,
  LockKeyhole,
} from "lucide-react";

const roles = {
  viewer: "Operations viewer",
  support: "Support",
  provisioning_admin: "Provisioning admin",
  security_admin: "Security admin",
};
type Role = keyof typeof roles;
type Staff = {
  id: string;
  email: string;
  role: Role;
  state: string;
  synthetic?: boolean;
  revision: number;
};
type User = Omit<Staff, "state"> & {
  sid: string;
  sessions: { id: string; issued: number; touched: number }[];
};
type Entry = {
  seq: number;
  actor: string;
  subject: string;
  action: string;
  recorded: number;
  reason: string;
  hash: string;
  previous: string;
};
type Secret = { secret: string; challenge: string; account: string };
type Task = { label: string; path: string; body: Record<string, unknown> };
const tabs = [
  ["Overview", LayoutDashboard],
  ["Staff access", Users],
  ["Audit explorer", ScrollText],
  ["Account", KeyRound],
  ["Customers", Building2],
  ["Incidents", AlertTriangle],
] as const;
const date = (n: number) => new Date(n * 1000).toLocaleString();
const options = Object.entries(roles).map(([value, name]) => (
  <option key={value} value={value}>
    {name}
  </option>
));
const code = (
  <label>
    Authenticator code
    <input
      name="code"
      inputMode="numeric"
      pattern="[0-9]{6}"
      autoComplete="one-time-code"
      required
    />
  </label>
);
const reasons = [
  "access_review",
  "approved_hire",
  "role_change",
  "lost_device",
  "suspected_compromise",
  "offboarding",
];

export default function Operations() {
  const [dark, theme] = useState(false),
    [user, identify] = useState<User | null>(),
    [page, navigate] = useState(0),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [message, notify] = useState("");
  const [enroll, start] = useState(false),
    [setup, challenge] = useState<Secret>(),
    [staff, directory] = useState<Staff[]>([]),
    [rows, history] = useState<Entry[]>([]),
    [detail, select] = useState<Entry>(),
    [person, pick] = useState<Staff>(),
    [search, filter] = useState(""),
    [task, ask] = useState<Task>(),
    [ticket, deliver] = useState("");
  const [customers, setCustomers] = useState<Page>(),
    [refresh, bump] = useState(0);
  const localCode = useRef("");
  const [digest, setDigest] = useState("");
  function discard() {
    localCode.current = "";
    setDigest("");
  }
  async function generate() {
    const raw = crypto.getRandomValues(new Uint8Array(32));
    const value = btoa(String.fromCharCode(...raw))
      .replaceAll("+", "-")
      .replaceAll("/", "_")
      .replace(/=+$/, "");
    const bytes = await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(value),
    );
    localCode.current = value;
    setDigest(
      Array.from(new Uint8Array(bytes), (n) =>
        n.toString(16).padStart(2, "0"),
      ).join(""),
    );
  }
  const modal = useRef<HTMLDialogElement>(null),
    epoch = useRef(0);
  const channel = useRef<BroadcastChannel | null>(null);
  const admin = user?.role === "security_admin";
  function clear() {
    epoch.current++;
    discard();
    identify(null);
    setCustomers(undefined);
    directory([]);
    history([]);
    select(undefined);
    pick(undefined);
    deliver("");
    ask(undefined);
    filter("");
    navigate(0);
    start(false);
    challenge(undefined);
    notify("");
    wait(false);
  }
  async function api<T>(path: string, body?: object): Promise<T> {
    const id = epoch.current;
    const r = await fetch("/api/ops/" + path, {
      method: body ? "POST" : "GET",
      headers: { "X-CP-Ops": "1", "Content-Type": "application/json" },
      cache: "no-store",
      credentials: "same-origin",
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await r.json();
    if (r.ok && ["login", "verify", "logout"].includes(path))
      channel.current?.postMessage("session");
    if (id !== epoch.current) throw Error("Session changed.");
    if (!r.ok) {
      if (
        (r.status === 401 || r.status === 403) &&
        !["login", "verify", "enroll"].includes(path)
      )
        clear();
      throw Error(
        (
          {
            401: "Sign-in failed or expired. Check your credentials and use a fresh code.",
            403: "Access denied.",
            409: "State changed or action unavailable. Refresh and check the account.",
            422: "Check the required fields.",
            503: "Service unavailable. Check action history before retrying.",
            429: "Too many attempts. Wait five minutes.",
          } as Record<number, string>
        )[r.status] || "Staff service unavailable.",
      );
    }
    return data;
  }
  const qaAccount = user &&
    location.origin === "https://cp-ops-git-feature-customer-lifecycle-tle-error.vercel.app" &&
    ((user.role === "viewer" && user.email === "qa-5a-viewer-1215@example.invalid") ||
      (user.role === "support" && user.email === "qa-5a-support-1215b@example.invalid") ||
      (user.role === "provisioning_admin" && user.email === "qa-5a-provisioning-1215b@example.invalid"));
  const readOptions = {
    headers: { "X-CP-Ops": "1", "Content-Type": "application/json" },
    cache: "no-store",
    credentials: "same-origin",
    redirect: "error",
  } as const;
  async function endQaSession(account: User) {
    if (!qaAccount) return;
    const current = await api<User>("me");
    if (current.sid !== account.sid || current.id !== account.id || current.role !== account.role)
      throw Error("Session changed. Refresh before revoking.");
    await api("sessions/" + account.sid, {
      confirm: true, reason: "offboarding", reference: "QA-51215",
    });
    clear();
    const after = await fetch("/api/ops/me", readOptions);
    if (after.status !== 401 || (await after.json())?.detail !== "Staff sign-in required.")
      throw Error("Could not confirm session revocation.");
    notify("Session revoked. Staff profile returned HTTP 401.");
  }
  async function checkRestrictions(account: User) {
    if (!qaAccount) return;
    const snapshot = epoch.current;
    async function confirmSession() {
      const current = await api<User>("me");
      if (
        epoch.current !== snapshot ||
        current.sid !== account.sid ||
        current.id !== account.id ||
        current.role !== account.role ||
        current.revision !== account.revision
      ) throw Error("Session changed. Refresh before checking access.");
    }
    await confirmSession();
    for (const path of ["staff", "audit"]) {
      if (epoch.current !== snapshot) return;
      const response = await fetch("/api/ops/" + path, readOptions);
      if (response.status === 401) clear();
      if (
        response.status !== 403 ||
        (await response.json())?.detail !== "Security administrator required."
      ) throw Error(`Role check inconclusive for ${path} (HTTP ${response.status}).`);
    }
    for (const path of ["/api/platform/me", "/api/events"]) {
      if (epoch.current !== snapshot) return;
      const response = await fetch(path, readOptions);
      if (response.status !== 404)
        throw Error(`Customer route check inconclusive for ${path} (HTTP ${response.status}).`);
    }
    await confirmSession();
    notify("Staff profile verified. Directory and audit each returned HTTP 403. Customer profile and events each returned HTTP 404.");
  }
  async function run(fn: () => Promise<void>) {
    wait(true);
    fail("");
    notify("");
    try {
      await fn();
    } catch (e) {
      fail(
        e instanceof Error && e.constructor === Error
          ? e.message
          : "Unable to reach staff service.",
      );
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    theme(localStorage.getItem("ops-theme") === "dark");
    let active = true;
    if ("BroadcastChannel" in window) {
      channel.current = new BroadcastChannel("cp-staff-session");
      channel.current.onmessage = () => location.reload();
    }
    api<User>("me")
      .then((u) => {
        if (active) identify(u);
      })
      .catch(() => {
        if (active) identify(null);
      });
    function restored(e: PageTransitionEvent) {
      if (e.persisted) location.reload();
    }
    window.addEventListener("pageshow", restored);
    return () => {
      active = false;
      channel.current?.close();
      window.removeEventListener("pageshow", restored);
    };
  }, []);
  useEffect(() => {
    if (!user) return;
    const session = user.sessions.find((s) => s.id === user.sid);
    const seconds = session
      ? Math.min(900, 28800 - (session.touched - session.issued))
      : 0;
    const timer = setTimeout(() => {
      clear();
      fail("Session expired. Sign in again.");
    }, seconds * 1000);
    return () => clearTimeout(timer);
  }, [user]);
  useEffect(() => {
    if (!setup && !ticket && !digest) return;
    const timer = setTimeout(() => {
      discard();
      challenge(undefined);
      deliver("");
      fail("Enrollment details cleared. Contact security if the code expired.");
    }, 900000);
    return () => clearTimeout(timer);
  }, [setup, ticket, digest]);
  useEffect(() => {
    if (task || ticket) modal.current?.showModal();
    else modal.current?.close();
  }, [task, ticket]);
  async function load(index: number) {
    const u = await api<User>("me");
    identify(u);
    setCustomers(undefined);
    if (index === 0 || index === 5) bump((n) => n + 1);
    if (index === 4) {
      setCustomers(
        await api<Page>("customers/search", { action: "directory" }),
      );
      bump((n) => n + 1);
    }
    if (index === 1) directory(await api<Staff[]>("staff"));
    if (index === 2) history(await api<Entry[]>("audit"));
    filter("");
    select(undefined);
    pick(undefined);
    navigate(index);
  }
  function submit(fn: (data: FormData) => void) {
    return (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      fn(new FormData(e.currentTarget));
    };
  }
  const matches = (s: string) =>
    s.toLowerCase().includes(search.trim().toLowerCase());
  const query = (
    <label>
      Search {page === 1 ? "staff" : "loaded events"}
      <input
        type="search"
        value={search}
        onChange={(e) => filter(e.target.value)}
      />
    </label>
  );
  const toggle = (
    <button
      aria-label="Toggle theme"
      onClick={() => {
        theme(!dark);
        localStorage.setItem("ops-theme", dark ? "light" : "dark");
      }}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  );
  const alerts = (
    <>
      {error && <p role="alert">{error}</p>}
      {message && <p role="status">{message}</p>}
    </>
  );
  function change(action: string, role?: string) {
    if (person)
      ask({
        label:
          action === "role"
            ? "Change " + person.email + " to " + roles[role as Role]
            : ({
                revoke: "Revoke all sessions for ",
                restore: "Return to pending recovery for ",
                suspend: "Suspend ",
              }[action] || "") + person.email,
        path: "staff/" + person.id,
        body: { revision: person.revision, action, role },
      });
  }
  return (
    <div className={"cp ops" + (dark ? " dark" : "")}>
      <div className="ops-bar">
        <div className="brand">
          <ShieldCheck />
          ControlPlane <small>Staff only</small>
        </div>
        <div className="row">
          {toggle}
          {user && (
            <button
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await api("logout", {});
                  clear();
                })
              }
            >
              Sign out
            </button>
          )}
        </div>
      </div>
      {user === undefined ? (
        <main>Checking staff session…</main>
      ) : !user ? (
        <main className="ops-auth">
          <section className="box">
            <small>Internal operations</small>
            <h1>
              {setup
                ? "Set up MFA"
                : enroll
                  ? "Activate staff access"
                  : "Staff sign-in"}
            </h1>
            {alerts}
            <form
              key={setup ? "verify" : enroll ? "start" : "login"}
              onSubmit={submit((data) =>
                run(async () => {
                  const values = Object.fromEntries(data);
                  if (enroll && !setup) {
                    challenge(
                      await api<Secret>("enroll", {
                        ...values,
                        ticket: localCode.current || values.ticket,
                      }),
                    );
                    discard();
                    return;
                  }
                  await api(
                    setup ? "verify" : "login",
                    setup ? { ...values, challenge: setup.challenge } : values,
                  );
                  challenge(undefined);
                  start(false);
                  await load(0);
                }),
              )}
            >
              {setup ? (
                <>
                  <p>
                    Scan this QR code with your authenticator app or enter the
                    private setup key manually. Never share either. Enter the
                    current six-digit code.
                  </p>
                  <QRCodeSVG
                    className="otp-qr"
                    role="img"
                    aria-label="Private authenticator setup QR code"
                    size={212}
                    marginSize={4}
                    value={
                      "otpauth://totp/ControlPlane%20Staff:" +
                      encodeURIComponent(setup.account) +
                      "?secret=" +
                      setup.secret +
                      "&issuer=ControlPlane%20Staff&algorithm=SHA1&digits=6&period=30"
                    }
                  />
                  <code className="ops-secret">{setup.secret}</code>
                  {code}
                </>
              ) : (
                <>
                  {enroll ? (
                    digest ? (
                      <>
                        <p>
                          Send only this digest to your verified operator. Keep
                          this tab open. After the operator confirms
                          registration, set your new password and finish within
                          15 minutes.
                        </p>
                        <code className="digest">{digest}</code>
                        <button
                          type="button"
                          onClick={() =>
                            run(async () => {
                              await navigator.clipboard.writeText(digest);
                              notify("Digest copied.");
                            })
                          }
                        >
                          Copy digest
                        </button>
                      </>
                    ) : (
                      <>
                        <button
                          disabled={busy}
                          type="button"
                          onClick={() => run(generate)}
                        >
                          Generate private activation
                        </button>
                        <p>
                          For initial setup or verified recovery, generate a
                          digest above. If you received an invitation, enter its
                          code below.
                        </p>
                        <label>
                          Private activation or recovery code
                          <input
                            required
                            name="ticket"
                            type="password"
                            autoComplete="off"
                          />
                        </label>
                      </>
                    )
                  ) : (
                    <label>
                      Staff email
                      <input
                        required
                        type="email"
                        name="email"
                        autoComplete="username"
                      />
                    </label>
                  )}
                  <label>
                    {enroll
                      ? "New password · 15 characters minimum"
                      : "Password"}
                    <input
                      required
                      type="password"
                      name="password"
                      minLength={enroll ? 15 : 1}
                      maxLength={128}
                      autoComplete={
                        enroll ? "new-password" : "current-password"
                      }
                    />
                  </label>
                  {!enroll && code}
                </>
              )}
              <button disabled={busy} className="primary">
                <LockKeyhole size={15} />
                {setup
                  ? "Verify and sign in"
                  : enroll
                    ? "Set up MFA"
                    : "Sign in"}
              </button>
            </form>
            <button
              disabled={busy}
              onClick={() => {
                discard();
                start(!enroll);
                challenge(undefined);
                fail("");
              }}
            >
              {enroll ? "Back to sign-in" : "Use activation or recovery code"}
            </button>
            <p>
              Access by invitation only. For a lost device or interrupted setup,
              contact your security administrator for identity verification.
            </p>
          </section>
        </main>
      ) : (
        <div className="ops-frame">
          <nav aria-label="Staff navigation">
            {tabs.map(
              ([label, Icon], i) =>
                (admin ||
                  i === 0 ||
                  i === 5 ||
                  i === 3 ||
                  (i === 4 && user.role !== "viewer")) && (
                  <button
                    key={label}
                    aria-current={page === i ? "page" : undefined}
                    disabled={busy}
                    onClick={() => run(() => load(i))}
                  >
                    <Icon size={16} />
                    {label}
                  </button>
                ),
            )}
          </nav>
          <main>
            <div className="row">
              <div>
                <small>Internal operations</small>
                <h1>{tabs[page][0]}</h1>
              </div>
              <button disabled={busy} onClick={() => run(() => load(page))}>
                Refresh
              </button>
            </div>
            {alerts}
            {page === 5 && <Incidents key={refresh} api={api} admin={admin} />}
            {page === 0 && (
              <>
                <Monitor key={"platform" + refresh} api={api} />
                <Incidents
                  key={"recent" + refresh}
                  api={api}
                  admin={admin}
                  summary
                />
                <section className="box">
                  <h2>
                    <ShieldCheck />
                    Staff session <span className="ops-ok">MFA verified</span>
                  </h2>
                  <p>{user.email}</p>
                  <strong>{roles[user.role]}</strong>
                  <p>
                    {admin
                      ? "Manage staff identities and inspect administrative events."
                      : "You can inspect and revoke your own sessions. Staff administration is restricted."}
                  </p>
                </section>
                <div className="grid2">
                  <section className="box">
                    <h2>My active sessions</h2>
                    <h1>{user.sessions.length}</h1>
                    <button onClick={() => run(() => load(3))}>
                      Manage sessions
                    </button>
                  </section>
                  <section className="box">
                    <h2>Access boundary</h2>
                    <p>
                      This console provides no access to customer conversations,
                      evidence, provider secrets or impersonation.
                    </p>
                    {qaAccount && (
                      <>
                        <button disabled={busy} onClick={() => run(() => checkRestrictions(user))}>
                          Check role restrictions
                        </button>
                        <button disabled={busy} onClick={() => run(() => endQaSession(user))}>
                          Revoke this QA session and sign out
                        </button>
                      </>
                    )}
                    <p>Session limits · 15 minutes idle, 8 hours total.</p>
                  </section>
                </div>
              </>
            )}
            {page === 4 && customers && user.role !== "viewer" && (
              <Customers
                key={refresh}
                role={user.role}
                busy={busy}
                page={customers}
                setPage={setCustomers}
                api={api}
                run={run}
                notify={notify}
                history={(id) =>
                  run(async () => {
                    await load(2);
                    filter(id);
                  })
                }
              />
            )}
            {page === 1 && admin && (
              <>
                <section className="box">
                  <h2>Staff directory</h2>
                  {query}
                  <div className="ops-list">
                    <table>
                      <thead>
                        <tr>
                          <th>Staff email</th>
                          <th>Role</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {staff
                          .filter((s) =>
                            matches(
                              s.email + " " + roles[s.role] + " " + s.state,
                            ),
                          )
                          .map((s) => (
                            <tr key={s.id}>
                              <td>
                                <button onClick={() => pick(s)}>
                                  {s.email}
                                </button>
                              </td>
                              <td>{roles[s.role]}</td>
                              <td>
                                <span
                                  className={
                                    s.state === "active" ? "ops-ok" : ""
                                  }
                                >
                                  {s.state}
                                </span>
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </section>
                <div className="grid2">
                  <section className="box">
                    <h2>Access details</h2>
                    {person ? (
                      <>
                        <strong>{person.email}</strong>
                        <p>
                          {roles[person.role]} · {person.state} · Revision{" "}
                          {person.revision}
                        </p>
                        {person.id === user.id ? (
                          <p>Self-management is restricted.</p>
                        ) : person.revision < 0 ? (
                          <p>Retired permanently. Authentication material cleared.</p>
                        ) : (
                          <>
                            {person.synthetic && (
                              <button onClick={() => ask({
                                label: "Permanently retire QA identity " + person.email,
                                path: "staff/" + person.id + "/retire",
                                body: { revision: person.revision },
                              })}>Retire QA identity permanently</button>
                            )}
                            {person.state === "active" && (
                              <>
                                {!person.synthetic && <form
                                  key={person.id}
                                  onSubmit={submit((d) =>
                                    change("role", String(d.get("role"))),
                                  )}
                                >
                                  <label>
                                    New role
                                    <select
                                      name="role"
                                      defaultValue={person.role}
                                    >
                                      {options}
                                    </select>
                                  </label>
                                  <button>Change role</button>
                                </form>}
                                <button onClick={() => change("revoke")}>
                                  Revoke all sessions
                                </button>
                              </>
                            )}
                            {person.state === "suspended" ? (
                              <button onClick={() => change("restore")}>
                                Return to pending recovery
                              </button>
                            ) : (
                              <button onClick={() => change("suspend")}>
                                Suspend access
                              </button>
                            )}
                            <p>
                              Recovery requires private identity verification
                              and fresh MFA enrollment.
                            </p>
                          </>
                        )}
                      </>
                    ) : (
                      <p>Select a staff member to inspect access.</p>
                    )}
                  </section>
                  <section className="box">
                    <h2>Private invitation</h2>
                    <form
                      onSubmit={submit((d) => {
                        const email = String(d.get("email"))
                          .trim()
                          .toLowerCase();
                        const role = String(d.get("role")) as Role;
                        ask({
                          label: "Invite " + email + " as " + roles[role],
                          path: "staff",
                          body: { email, role },
                        });
                      })}
                    >
                      <label>
                        Work email
                        <input type="email" name="email" required />
                      </label>
                      <label>
                        Staff role<select name="role">{options}</select>
                      </label>
                      <button className="primary">Review invitation</button>
                    </form>
                  </section>
                </div>
              </>
            )}
            {page === 2 && admin && (
              <>
                <section className="box">
                  {query}
                  <div className="ops-list">
                    <table>
                      <thead>
                        <tr>
                          <th>Event</th>
                          <th>Time</th>
                          <th>Action</th>
                          <th>Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows
                          .filter((r) => matches(Object.values(r).join(" ")))
                          .map((r) => (
                            <tr key={r.seq}>
                              <td>
                                <button onClick={() => select(r)}>
                                  #{r.seq}
                                </button>
                              </td>
                              <td>{date(r.recorded)}</td>
                              <td>{r.action}</td>
                              <td>{r.reason || "—"}</td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                  {rows.length % 100 === 0 && rows.length > 0 && (
                    <button
                      disabled={busy}
                      onClick={() =>
                        run(async () =>
                          history([
                            ...rows,
                            ...(await api<Entry[]>(
                              "audit?before=" + rows[rows.length - 1].seq,
                            )),
                          ]),
                        )
                      }
                    >
                      Load older events
                    </button>
                  )}
                </section>
                {detail && (
                  <section className="box">
                    <h2>Event #{detail.seq}</h2>
                    <p>Actor · {detail.actor}</p>
                    <p>Subject · {detail.subject || "—"}</p>
                    <p>Previous digest</p>
                    <code>{detail.previous}</code>
                    <p>Event digest</p>
                    <code>{detail.hash}</code>
                  </section>
                )}
              </>
            )}
            {page === 3 && (
              <section className="box">
                <h2>{user.email}</h2>
                <p>{roles[user.role]} · Authenticator app enrolled</p>
                <h2>Active sessions</h2>
                {user.sessions.map((s) => (
                  <div key={s.id} className="row">
                    <div>
                      <strong>
                        {s.id === user.sid ? "This session" : "Other session"}
                      </strong>
                      <p>
                        Started {date(s.issued)} · Last active {date(s.touched)}
                      </p>
                    </div>
                    {s.id !== user.sid && (
                      <button
                        onClick={() =>
                          ask({
                            label: "Revoke session started " + date(s.issued),
                            path: "sessions/" + s.id,
                            body: {},
                          })
                        }
                      >
                        Revoke session
                      </button>
                    )}
                  </div>
                ))}
                <p>
                  Use Sign out to end this session. Contact security for
                  verified password or device recovery.
                </p>
              </section>
            )}
          </main>
          <dialog
            ref={modal}
            aria-label="Security confirmation"
            onCancel={(e) => {
              if (busy) e.preventDefault();
              else {
                ask(undefined);
                deliver("");
              }
            }}
          >
            {ticket ? (
              <>
                <h2>Private enrollment code</h2>
                <p>
                  Transfer once through the approved private channel. Expires in
                  15 minutes. Closing this panel discards the code.
                </p>
                <code className="ops-secret">{ticket}</code>
                <button
                  onClick={() => {
                    deliver("");
                    run(() => load(1));
                  }}
                >
                  Done
                </button>
              </>
            ) : (
              task && (
                <form
                  onSubmit={submit((d) =>
                    run(async () => {
                      const result = await api<{ ticket?: string }>(task.path, {
                        ...task.body,
                        ...Object.fromEntries(d),
                        confirm: true,
                      });
                      ask(undefined);
                      if (result.ticket) deliver(result.ticket);
                      else {
                        await load(page);
                        notify("Change recorded.");
                      }
                    }),
                  )}
                >
                  <h2>{task.label}</h2>
                  <p>
                    Access changes invalidate existing sessions for the affected
                    staff account.
                  </p>
                  {error && <p role="alert">{error}</p>}
                  <label>
                    Reason
                    <select required name="reason" defaultValue="">
                      <option value="" disabled>
                        Choose reason
                      </option>
                      {(task.path.endsWith("/retire") ? ["offboarding"] : reasons).map((r) => (
                        <option key={r} value={r}>
                          {r.replaceAll("_", " ")}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Approval reference
                    <input
                      name="reference"
                      required
                      pattern="[A-Z]{2,10}-[0-9]{1,10}"
                      placeholder="SEC-123"
                    />
                  </label>
                  <button className="primary" disabled={busy}>
                    Confirm change
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => ask(undefined)}
                  >
                    Cancel
                  </button>
                </form>
              )
            )}
          </dialog>
        </div>
      )}
    </div>
  );
}
