"use client";
import { useState, useEffect, useRef } from "react";
import { Layers } from "lucide-react";
import { api, base } from "./client";
import { useAction, CopyValue } from "./ui";
import "./theme.css";
export default function Auth({
  mode,
}: {
  mode: "login" | "activate" | "recover";
}) {
  const a = useAction(),
    [code, set] = useState(""),
    [query, Q] = useState(new URLSearchParams());
  const ticket = useRef("");
  const [digest, showDigest] = useState("");
  async function generate() {
    const bytes = crypto.getRandomValues(new Uint8Array(32));
    const value = btoa(String.fromCharCode(...bytes))
      .replaceAll("+", "-")
      .replaceAll("/", "_")
      .replaceAll("=", "");
    const hash = await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(value),
    );
    ticket.current = value;
    showDigest(
      Array.from(new Uint8Array(hash), (b) =>
        b.toString(16).padStart(2, "0"),
      ).join(""),
    );
  }
  useEffect(() => {
    if (!digest) return;
    const timer = setTimeout(() => {
      ticket.current = "";
      showDigest("");
    }, 900000);
    return () => clearTimeout(timer);
  }, [digest]);
  useEffect(() => Q(new URLSearchParams(location.search)), []);
  const title = {
    login: "Sign in",
    activate: "Activate account",
    recover: "Recover access",
  }[mode];
  return (
    <main className="cp auth">
      <div className="box">
        <b className="brand">
          <Layers /> ControlPlane
        </b>
        {code ? (
          <>
            <h1>Save your recovery code</h1>
            <p>Store this privately. You won’t see it again.</p>
            <code>{code}</code>
            <CopyValue value={code} />
            <a href="/login">Continue to sign in</a>
          </>
        ) : (
          <>
            <h1>{title}</h1>
            {mode === "login" && <p><a href="/demo">View synthetic demo without signing in</a></p>}
            {process.env.NEXT_PUBLIC_LOCAL_REHEARSAL === "1" && (
              <p>Local rehearsal · Use owner@example.test and the temporary password you chose at launch.</p>
            )}
            {query.has("expired") && (
              <p>Your session ended. Please sign in again.</p>
            )}
            {mode === "activate" &&
              (digest ? (
                <section>
                  <p>
                    Share only this digest with your verified contact. Keep this
                    tab open and wait for approval before setting your password.
                    Private setup expires in 15 minutes.
                  </p>
                  <code>{digest}</code>
                  <CopyValue value={digest} />
                  <button
                    type="button"
                    onClick={() => {
                      ticket.current = "";
                      showDigest("");
                    }}
                  >
                    Cancel private setup
                  </button>
                </section>
              ) : (
                <button type="button" onClick={generate}>
                  Generate private setup digest
                </button>
              ))}
            <form
              onSubmit={a.form(async (f) => {
                if (mode === "activate" && ticket.current)
                  f.set("activation_code", ticket.current);
                const r = await api<{ recovery_code?: string }>(
                  base + "/" + mode,
                  "POST",
                  Object.fromEntries(f),
                );
                if (r.recovery_code) {
                  ticket.current = "";
                  showDigest("");
                  set(r.recovery_code);
                } else {
                  const next = query.get("next") || "";
                  location.replace(
                    /^\/console(\/[a-z-]+)?(\?.*)?$/.test(next)
                      ? next
                      : "/console",
                  );
                }
              })}
            >
              <label>
                Work email
                <input
                  type="email"
                  name="email"
                  required
                  autoComplete="username"
                />
              </label>
              {mode !== "login" && !digest && (
                <label>
                  {mode === "activate" ? "Activation" : "Recovery"} code
                  <input
                    type="password"
                    required
                    autoComplete="one-time-code"
                    name={
                      mode === "activate" ? "activation_code" : "recovery_code"
                    }
                  />
                </label>
              )}
              <label>
                {mode === "login"
                  ? "Password"
                  : "New password (12–128 characters)"}
                <input
                  type="password"
                  name="password"
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  minLength={mode === "login" ? 1 : 12}
                  maxLength={128}
                  required
                />
              </label>
              <button className="primary" disabled={a.busy}>
                {a.busy ? "Working…" : title}
              </button>
            </form>
            {a.feedback}
            <div className="row">
              {mode !== "login" && <a href="/login">Sign in</a>}
              {mode !== "activate" && <a href="/activate">Activate account</a>}
              {mode !== "recover" && <a href="/recover">Recover access</a>}
            </div>
          </>
        )}
      </div>
    </main>
  );
}
