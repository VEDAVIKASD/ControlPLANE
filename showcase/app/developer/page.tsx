"use client";
import { Governance, type Report } from "@/components/Governance";

import { FormEvent, ReactNode, useCallback, useEffect, useState } from "react";

type Workspace = {id: string; name: string; organization: string; organization_id: string; role: string};
type Settings = {policy: string; policies: {id: string; name: string}[]; credential_configured: boolean; shared_inference: boolean};
type ApiKey = {id: string; name: string; scope: string; revoked: boolean};
type Member = {id: string; email: string; role: string};
type Event = {request_id: string; decision: string; error?: string; created_at: string};
type Receipt = {request_id: string; chain: string; persisted: boolean; signed_receipt?: {algorithm: string}};
type Detail = {request: Event & {action?: {governance?: Report; provider_ms?: number; provider?: string; model_used?: string; usage?: Record<string, number | null>}}};

const input = "min-w-0 max-w-full rounded-lg border border-white/25 bg-slate-950 px-3 py-2 text-white";
const button = "rounded-lg border border-cyan-400/40 bg-cyan-400/10 px-3 py-2 text-cyan-100 hover:bg-cyan-400/20 disabled:opacity-50";
const roles = ["viewer", "developer", "admin"];

function Panel({title, children}: {title: string; children: ReactNode}) {
  return <section className="min-w-0 space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-5">
    <h2 className="text-xl font-semibold">{title}</h2>{children}
  </section>;
}

async function request<T>(path: string, method = "GET", body?: object, workspace?: string): Promise<T> {
  const response = await fetch(path, {
    method, cache: "no-store", signal: AbortSignal.timeout(15000),
    headers: {
      ...(method !== "GET" && {"Content-Type": "application/json", "X-ControlPlane-CSRF": "1"}),
      ...(workspace && {"X-ControlPlane-Workspace": workspace}),
    },
    ...(body && {body: JSON.stringify(body)}),
  });
  if (response.status === 204) return undefined as T;
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) throw Error(typeof result?.detail === "string" ? result.detail : `Request failed (HTTP ${response.status}).`);
  return result;
}

const api = "/api/platform";

export default function DeveloperPage() {
  const [account, setAccount] = useState("");
  const [ready, setReady] = useState(false);
  const [mode, setMode] = useState<"login" | "activate" | "recover">("login");
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [selected, setSelected] = useState("");
  const [settings, setSettings] = useState<Settings | null>(null);
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [events, setEvents] = useState<Event[]>([]);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [secret, setSecret] = useState<{label: string; value: string} | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [origin, setOrigin] = useState("");
  const [sampleAnswer, setSampleAnswer] = useState("");
  const workspace = workspaces.find(item => item.id === selected);
  const manager = workspace?.role === "owner" || workspace?.role === "admin";
  const builder = workspace && workspace.role !== "viewer";
  const endpoint = `${api}/workspaces/${selected}`;

  const loadWorkspaces = useCallback(async (id?: string) => {
    const list = await request<Workspace[]>(`${api}/workspaces`);
    setWorkspaces(list);
    setSelected(current => list.some(item => item.id === (id || current)) ? (id || current) : (list[0]?.id ?? ""));
  }, []);

  useEffect(() => {
    setOrigin(window.location.origin);
    request<{email: string}>(`${api}/me`).then(async current => {
      setAccount(current.email);
      await loadWorkspaces(new URLSearchParams(window.location.search).get("workspace") ?? undefined);
    }).catch(() => {}).finally(() => setReady(true));
  }, [loadWorkspaces]);

  useEffect(() => {
    let active = true;
    setSampleAnswer(""); setSettings(null); setKeys([]); setMembers([]); setEvents([]); setDetail(null); setReceipt(null);
    if (selected) {
      void Promise.all([
        request<Settings>(`${endpoint}/settings`),
        builder ? request<ApiKey[]>(`${endpoint}/keys`) : Promise.resolve([]),
        manager ? request<Member[]>(`${endpoint}/members`) : Promise.resolve([]),
        request<Event[]>("/api/events", "GET", undefined, selected),
      ]).then(([config, keyList, memberList, eventList]) => {
        if (active) {
          setSettings(config); setKeys(keyList); setMembers(memberList); setEvents(eventList);
        }
      }).catch(cause => { if (active) setError(cause.message); });
    }
    return () => { active = false; };
  }, [selected, endpoint, builder, manager]);

  async function run(action: () => Promise<void>) {
    setBusy(true); setError(""); setNotice("");
    try { await action(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Request failed."); }
    finally { setBusy(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>, action: (data: FormData) => Promise<void>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void run(() => action(data));
  }

  async function auth(data: FormData) {
    setSecret(null);
    const result = await request<{email?: string; recovery_code?: string}>(`${api}/${mode}`, "POST", {
      email: data.get("email"), password: data.get("password"),
      ...(mode === "activate" && {activation_code: data.get("activation")}),
      ...(mode === "recover" && {recovery_code: data.get("recovery")}),
    });
    if (result.recovery_code) {
      setSecret({label: "Save your recovery code. It appears once.", value: result.recovery_code});
      setMode("login"); setNotice("Sign in with your password.");
    } else {
      setAccount(result.email ?? "");
      await loadWorkspaces();
    }
  }

  async function audit(id: string) {
    const [record, verified] = await Promise.all([
      request<Detail>(`/api/events/${encodeURIComponent(id)}`, "GET", undefined, selected),
      request<Receipt>(`/api/events/${encodeURIComponent(id)}/verification`, "GET", undefined, selected),
    ]);
    setReceipt(verified); setDetail(record);
  }

  const sample = `curl ${origin}/v1/chat/completions \\\n  -H "Authorization: Bearer \${CONTROLPLANE_API_KEY}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"messages":[{"role":"user","content":"Explain what an AI governance gateway does in two sentences."}],"max_tokens":256}'`;

  return <main className="min-h-screen bg-slate-950 px-4 py-8 text-slate-100 sm:px-8">
    <div className="mx-auto min-w-0 max-w-6xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-700 pb-5">
        <div><a href="/" className="text-cyan-300">ControlPlane.ai</a><h1 className="text-3xl font-bold">Developer console</h1></div>
        {account && <div className="flex flex-wrap items-center gap-3"><span className="break-all">{account}</span><button className={button} disabled={busy} onClick={() => void run(async () => {
          await request(`${api}/logout`, "POST"); setAccount(""); setWorkspaces([]); setSelected(""); setSecret(null);
        })}>Sign out</button></div>}
      </header>
      {error && <p role="alert" className="rounded-lg bg-red-950 p-3 text-red-200">{error}</p>}
      {notice && <p role="status" className="text-cyan-100">{notice}</p>}
      {secret && <section className="space-y-2 rounded-lg border border-amber-400/50 bg-amber-950 p-4">
        <h2 className="font-semibold">{secret.label}</h2><code className="block break-all">{secret.value}</code>
        <button className={button} onClick={() => setSecret(null)}>Dismiss</button>
      </section>}
      {!ready ? <p role="status">Checking session…</p> : !account ? <div className="max-w-md"><Panel title={mode === "login" ? "Sign in" : mode === "activate" ? "Activate account" : "Recover account"}>
        <form key={mode} onSubmit={event => submit(event, auth)} className="grid gap-3">
          <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Email<input className={input} name="email" type="email" autoComplete="username" required maxLength={254} /></label>
          {mode === "activate" && <>
            <p className="text-sm text-slate-300">Use the email and single-use code provided by your administrator. The code expires after 24 hours. Choose a password with at least 12 characters.</p>
            <label className="grid min-w-0 gap-1">Activation code<input className={input} name="activation" type="password" required autoComplete="one-time-code" maxLength={43}/></label>
          </>}
          {mode === "recover" && <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Recovery code<input className={input} name="recovery" required autoComplete="off" /></label>}
          <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">{mode !== "login" ? "New password" : "Password"}<input className={input} name="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "login" ? 1 : 12} maxLength={128} /></label>
          <button className={button} disabled={busy}>{mode === "login" ? "Sign in" : mode === "activate" ? "Set password" : "Reset password"}</button>
        </form>
        <div className="flex flex-wrap gap-4 text-cyan-300">
          {mode !== "login" && <button onClick={() => setMode("login")}>Sign in</button>}
          {mode !== "activate" && <button onClick={() => { setError(""); setNotice(""); setMode("activate"); }}>Activate account</button>}
          {mode !== "recover" && <button onClick={() => setMode("recover")}>Recover account</button>}
        </div>
      </Panel></div> : <>
        <Panel title="Workspaces">
          {workspaces.length > 0 && <label className="grid w-full max-w-md grid-cols-1 gap-1">Active workspace<select className={input} disabled={busy} value={selected} onChange={event => {
            setSelected(event.target.value); setNotice(""); setSecret(null); setError("");
          }}>{workspaces.map(item => <option key={item.id} value={item.id}>{item.organization} / {item.name} · {item.role}</option>)}</select></label>}
          <form className="flex flex-wrap items-end gap-3" onSubmit={event => submit(event, async data => {
            const organization = String(data.get("organization") || "").trim();
            const org = String(data.get("existing") || "");
            const created = await request<{id: string}>(`${api}/workspaces`, "POST", {name: data.get("name"), ...(org ? {organization_id: org} : organization ? {organization_name: organization} : {})});
            setSecret(null); await loadWorkspaces(created.id);
          })}>
            <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Workspace name<input name="name" className={input} required maxLength={100} /></label>
            <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">New organization name <span className="sr-only">(optional)</span><input name="organization" className={input} maxLength={100} placeholder="Defaults to workspace name" /></label>
            {workspaces.some(ws => ws.role === "owner") && <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Organization<select name="existing" className={input}><option value="">New organization</option>{Array.from(new Map(workspaces.filter(ws => ws.role === "owner").map(ws => [ws.organization_id, ws.organization]))).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>}
            <button className={button} disabled={busy}>Create workspace</button>
          </form>
          <form className="flex flex-wrap items-end gap-3" onSubmit={event => submit(event, async data => {
            const joined = await request<{id: string}>(`${api}/invitations/redeem`, "POST", {code: data.get("code")});
            await loadWorkspaces(joined.id); setNotice("Invitation accepted.");
          })}>
            <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Invitation code<input className={input} name="code" required autoComplete="off" /></label><button className={button} disabled={busy}>Join workspace</button>
          </form>
        </Panel>
        {workspace && !settings && !error && <p role="status">Loading workspace…</p>}
        {workspace && settings && <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Panel title="Provider and policy">
            <p>Gemini Flash-Lite · {settings.credential_configured ? "Workspace credential configured" : settings.shared_inference ? "Preview credential configured" : "Workspace credential required"}</p>
            {manager ? <>
              <form className="flex flex-wrap items-end gap-3" onSubmit={event => {
                const form = event.currentTarget;
                submit(event, async data => {
                  await request(`${endpoint}/provider`, "PUT", {api_key: data.get("key")});
                  form.reset(); setSettings({...settings, credential_configured: true}); setNotice("Credential saved.");
                });
              }}>
                <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Workspace Gemini key<input className={input} type="password" name="key" autoComplete="off" required /></label>
                <button className={button} disabled={busy}>Save credential</button>
              </form>
              {settings.credential_configured && <button className={button} disabled={busy} onClick={() => void run(async () => {
                await request(`${endpoint}/provider`, "DELETE"); setSettings({...settings, credential_configured: false});
              })}>Remove credential</button>}
              <form className="flex flex-wrap items-end gap-3" onSubmit={event => submit(event, async data => {
                const config = await request<{policy: string}>(`${endpoint}/policy`, "PUT", {policy: data.get("policy")});
                setSettings({...settings, policy: config.policy}); setNotice("Policy assigned.");
              })}>
                <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Governance policy<select key={settings.policy} className={input} name="policy" defaultValue={settings.policy}>{settings.policies.map(policy => <option key={policy.id} value={policy.id}>{policy.name}</option>)}</select></label>
                <button className={button} disabled={busy}>Assign policy</button>
              </form>
            </> : <p>Policy · {settings.policies.find(policy => policy.id === settings.policy)?.name}</p>}
          </Panel>
          {builder && <Panel title="API keys">
            <form className="flex flex-wrap items-end gap-3" onSubmit={event => submit(event, async data => {
              const response = await request<{key: string}>(`${endpoint}/keys`, "POST", {name: data.get("name"), scope: data.get("scope")});
              setSecret({label: "Copy your API key. It appears once.", value: response.key});
              setKeys(await request<ApiKey[]>(`${endpoint}/keys`));
            })}>
              <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Key name<input className={input} name="name" maxLength={100} required /></label>
              <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Scope<select className={input} name="scope"><option value="inference">Inference</option><option value="audit:read">Read audit events</option></select></label>
              <button className={button} disabled={busy}>Create key</button>
            </form>
            <ul className="divide-y divide-slate-700">{keys.map(key => <li key={key.id} className="flex flex-wrap items-center gap-3 py-3">
              <span className="min-w-0 flex-1 break-words">{key.name} · {key.scope}</span>
              {key.revoked ? <span>Revoked</span> : ["rotate", "revoke"].map(action => <button key={action} className={button} disabled={busy} onClick={() => void run(async () => {
                if (action === "revoke" && !window.confirm(`Revoke ${key.name}?`)) return;
                const result = await request<{key?: string}>(`${endpoint}/keys/${key.id}/${action}`, "POST");
                setSecret(result.key ? {label: "Copy the replacement key. It appears once.", value: result.key} : null);
                setKeys(await request<ApiKey[]>(`${endpoint}/keys`));
              })}>{action === "rotate" ? "Rotate" : "Revoke"}</button>)}
            </li>)}</ul>
            <h3 className="font-semibold">Send your first governed request</h3>
            <p>Set <code>CONTROLPLANE_API_KEY</code> in your terminal to the one-time inference key.</p>
            <pre role="region" aria-label="Example curl request" tabIndex={0} className="overflow-x-auto rounded-lg bg-slate-950 p-3 text-sm"><code>{sample}</code></pre>
            <form className="flex flex-wrap items-end gap-3" onSubmit={event => {
              const form = event.currentTarget;
              submit(event, async data => {
                setSampleAnswer("");
                const response = await fetch("/v1/chat/completions", {
                  method: "POST", cache: "no-store", signal: AbortSignal.timeout(50000),
                  headers: {
                    Authorization: `Bearer ${data.get("example-key")}`,
                    "Content-Type": "application/json",
                    "X-ControlPlane-Tenant": selected,
                  },
                  body: JSON.stringify({messages: [{role: "user", content: String(data.get("prompt"))}], max_tokens: 256}),
                });
                const result = await response.json().catch(() => null);
                if (!response.ok) throw Error(result?.detail || `Inference failed (HTTP ${response.status}).`);
                form.reset();
                setSampleAnswer(result?.choices?.[0]?.message?.content ?? "The gateway completed the request.");
                setEvents(await request<Event[]>("/api/events", "GET", undefined, selected));
                if (result?.controlplane?.request_id) await audit(result.controlplane.request_id);
              });
            }}>
              <label className="grid min-w-0 gap-1">Prompt<textarea className={input} name="prompt" required maxLength={4000} defaultValue="Explain what an AI governance gateway does in two sentences."/></label>
              <label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Inference key<input name="example-key" type="password" autoComplete="off" className={input} required /></label>
              <button className={button} disabled={busy}>Send example request</button>
            </form>
            {sampleAnswer && <p className="break-words whitespace-pre-wrap rounded-lg bg-slate-950 p-3" role="status">{sampleAnswer}</p>}
          </Panel>}
          {manager && <Panel title="Members">
            <form className="flex flex-wrap items-end gap-3" onSubmit={event => submit(event, async data => {
              const result = await request<{invitation_code: string}>(`${endpoint}/invitations`, "POST", {role: data.get("role")});
              setSecret({label: "Share this one-time invitation with the intended member. It expires in 24 hours.", value: result.invitation_code});
            })}><label className="grid min-w-0 max-w-full grid-cols-1 gap-1">Invite as<select name="role" className={input}>{roles.filter(role => manager && (workspace.role === "owner" || role !== "admin")).map(role => <option key={role}>{role}</option>)}</select></label><button className={button} disabled={busy}>Create invitation</button></form>
            <ul className="divide-y divide-slate-700">{members.map(member => <li className="flex flex-wrap items-center gap-2 py-3" key={member.id}>
              <span className="min-w-0 flex-1 break-words">{member.email} · {member.role}</span>
              {member.role !== "owner" && (workspace.role === "owner" || member.role !== "admin") && <>
                <select aria-label={`Role for ${member.email}`} className={input} value={member.role} disabled={busy} onChange={event => {
                  const role = event.target.value;
                  void run(async () => {
                    await request(`${endpoint}/members/${member.id}`, "PUT", {role}); setMembers(await request<Member[]>(`${endpoint}/members`));
                  });
                }}>{roles.filter(role => workspace.role === "owner" || role !== "admin").map(role => <option key={role}>{role}</option>)}</select>
                <button className={button} disabled={busy} onClick={() => void run(async () => {
                  if (!window.confirm(`Remove ${member.email}?`)) return;
                  await request(`${endpoint}/members/${member.id}`, "DELETE"); setMembers(await request<Member[]>(`${endpoint}/members`));
                })}>Remove</button>
              </>}
            </li>)}</ul>
          </Panel>}
          <Panel title="Audit events">
            <button className={button} disabled={busy} onClick={() => void run(async () => setEvents(await request<Event[]>("/api/events", "GET", undefined, selected)))}>Refresh events</button>
            {events.length === 0 && <p>No governed requests yet.</p>}
            <ul className="space-y-2">{events.map(event => <li key={event.request_id}>
              <button className="text-left text-cyan-300 underline" onClick={() => void run(() => audit(event.request_id))} disabled={busy}><span>{event.decision}</span> · <span className="break-all">{event.request_id}</span></button>
            </li>)}</ul>
            {detail && receipt && <section className="space-y-1 border-t border-slate-700 pt-3">
              <h3 className="font-semibold">Audit receipt</h3><p className="break-all">{receipt.request_id}</p>
              <p>{receipt.signed_receipt && `${receipt.signed_receipt.algorithm} signed · `}{receipt.persisted ? "Persisted" : "Persistence unavailable"} · {receipt.chain === "verified" ? "Chain verified" : `Chain verification ${receipt.chain}`}</p>
              <p>{detail.request.decision} · Inference {detail.request.action?.provider_ms ?? "unknown"} ms</p>
              <Governance report={detail.request.action?.governance}/>
              <p>{detail.request.action?.provider} · {detail.request.action?.model_used}</p>
              {detail.request.error && <p>{detail.request.error}</p>}
              {detail.request.action?.usage && <p>Inference tokens · {detail.request.action.usage.total_tokens ?? "Unavailable"} total · {detail.request.action.usage.prompt_tokens ?? "—"} input · {detail.request.action.usage.completion_tokens ?? "—"} output</p>}
            </section>}
          </Panel>
        </div>}
      </>}
    </div>
  </main>;
}
