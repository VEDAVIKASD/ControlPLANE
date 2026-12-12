import { useState } from "react";
import { Governance } from "@/components/Governance";
import { api } from "./client";
import { Assessment, ms, useConfig } from "./data";
import { Panel, Wait, useAction, useSpace } from "./ui";
type Completion = {
  choices: { message: { content?: string } }[];
  usage?: { total_tokens: number };
  controlplane: {
    request_id: string;
    governance?: Assessment;
    provider: string;
    model_used: string;
    decision: string;
    provider_ms: number;
    handler_ms: number;
  };
};
export function Playground() {
  const { ws, builder } = useSpace(),
    q = useConfig(),
    a = useAction(),
    [turns, T] = useState([
      { role: "user", content: "Explain a refund policy in one sentence." },
    ]),
    [result, R] = useState<Completion>(),
    [sample, S] = useState(false);
  const c = q.data,
    p = result?.controlplane;
  if (!c) return <Wait {...q} />;
  return (
    <>
      {a.feedback}
      <div className="grid2">
        <Panel title="Conversation">
          <p>
            Google Gemini · {c.model}
            <br />
            {c.policy} · {c.mode}
          </p>
          <form
            onSubmit={a.form(async (f) => {
              R(undefined);
              S(false);
              const key = String(f.get("key")).trim();
              if (!key) throw Error("An inference key is required.");
              R(
                await api<Completion>(
                  "/v1/chat/completions",
                  "POST",
                  { messages: turns, max_tokens: Number(f.get("limit")) },
                  ws.id,
                  key,
                ),
              );
            })}
          >
            {turns.map((turn, i) => (
              <div key={i} className="stack">
                <label>
                  Role {i + 1}
                  <select
                    value={turn.role}
                    onChange={(e) =>
                      T(
                        turns.map((x, j) =>
                          j === i ? { ...x, role: e.target.value } : x,
                        ),
                      )
                    }
                  >
                    <option>user</option>
                    <option>assistant</option>
                  </select>
                </label>
                <label>
                  Message {i + 1}
                  <textarea
                    required
                    rows={3}
                    value={turn.content}
                    onChange={(e) =>
                      T(
                        turns.map((x, j) =>
                          j === i ? { ...x, content: e.target.value } : x,
                        ),
                      )
                    }
                  />
                </label>
              </div>
            ))}
            <div className="row">
              <button
                type="button"
                disabled={turns.length >= 32}
                onClick={() => T([...turns, { role: "user", content: "" }])}
              >
                Add turn
              </button>
              {turns.length > 1 && (
                <button type="button" onClick={() => T(turns.slice(0, -1))}>
                  Remove last
                </button>
              )}
            </div>
            <button
              type="button"
              disabled={a.busy}
              onClick={() => {
                R(undefined);
                S(true);
              }}
            >
              View offline example
            </button>
            {builder && (
              <>
                <label>
                  Max output tokens
                  <input
                    type="number"
                    required
                    min="1"
                    max="1024"
                    name="limit"
                    defaultValue="128"
                  />
                </label>
                <label>
                  Scoped inference key
                  <input
                    type="password"
                    name="key"
                    required
                    autoComplete="off"
                  />
                </label>
                <p>
                  Live submission uses your provider quota and may invoke
                  evaluators.
                </p>
                <button
                  className="primary"
                  disabled={a.busy || !c.credential_configured}
                >
                  {a.busy ? "Submitting…" : "Submit live request"}
                </button>
                {!c.credential_configured && (
                  <p>Connect a workspace credential first.</p>
                )}
              </>
            )}
          </form>
        </Panel>
        <Panel title="Response">
          {sample ? (
            <>
              <b>Synthetic example · offline only</b>
              <p>Example claim · A voucher replaces the refund.</p>
              <p>Evidence · Refunds return to the original payment method.</p>
              <p>
                Illustrative outcome · CONTRADICTED → ESCALATE. No user input
                evaluated, provider traffic or ledger entry.
              </p>
            </>
          ) : p ? (
            <>
              <b>
                {p.provider} · {p.model_used} · {p.decision}
              </b>
              <p>
                {result?.choices?.[0]?.message.content || "No text returned."}
              </p>
              <p>
                Inference · {result?.usage?.total_tokens ?? "—"} tokens ·{" "}
                {ms(p.provider_ms)}
                <br />
                Handler · {ms(p.handler_ms)}
              </p>
              <Governance report={p.governance} />
              <a
                href={
                  "/console/receipts?request=" +
                  encodeURIComponent(p.request_id)
                }
              >
                Inspect receipt →
              </a>
            </>
          ) : (
            <p>
              Choose the offline example to see a sample decision without
              sending a request.
            </p>
          )}
        </Panel>
      </div>
    </>
  );
}
