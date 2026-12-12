"use client";
import { useState, useEffect } from "react";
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
            {query.has("expired") && (
              <p>Your session ended. Please sign in again.</p>
            )}
            <form
              onSubmit={a.form(async (f) => {
                const r = await api<{ recovery_code?: string }>(
                  base + "/" + mode,
                  "POST",
                  Object.fromEntries(f),
                );
                if (r.recovery_code) set(r.recovery_code);
                else {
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
              {mode !== "login" && (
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
