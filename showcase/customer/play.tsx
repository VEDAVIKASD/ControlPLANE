import { useState } from "react";
import { Play, Plus, Trash2, LockKeyhole } from "lucide-react";
import examples from "@/lib/governance-examples.json";
import { api } from "./client";
import { Assessment, ms, useConfig } from "./data";
import { Panel, Wait, useAction, useSpace } from "./ui";
import { Timeline } from "./timeline";
import { Segments, State, Facts, Blank } from "./parts";
type Completion = {
  choices: { message: { content?: string } }[];
  usage?: { total_tokens?: number };
  controlplane: {
    request_id: string;
    error_code?: string;
    governance?: Assessment;
    provider: string;
    model_used: string;
    decision: string;
    provider_ms: number;
    handler_ms: number;
    provider_calls: number;
  };
};
type Turn = { role: string; content: string };
const prompts = [
  "Explain the refund policy in one sentence.",
  "What information should I include in a support request?",
  "Summarize the available payment methods.",
];
function Editor({ turns, set }: { turns: Turn[]; set: (v: Turn[]) => void }) {
  function update(i: number, fields: Partial<Turn>) {
    set(turns.map((t, j) => (j === i ? { ...t, ...fields } : t)));
  }
  return (
    <>
      <label>
        Prompt preset
        <select
          defaultValue=""
          onChange={(e) => {
            if (e.target.value)
              set([{ role: "user", content: e.target.value }]);
            e.target.value = "";
          }}
        >
          <option value="">Replace conversation with a preset…</option>
          {prompts.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </label>
      {turns.map((turn, i) => (
        <div className="stack" key={i}>
          <div className="row">
            <select
              aria-label={"Role " + (i + 1)}
              value={turn.role}
              onChange={(e) => update(i, { role: e.target.value })}
            >
              <option>user</option>
              <option>assistant</option>
            </select>
            {turns.length > 1 && (
              <button
                type="button"
                aria-label={"Remove turn " + (i + 1)}
                onClick={() => set(turns.filter((_, n) => n !== i))}
              >
                <Trash2 size={15} />
              </button>
            )}
          </div>
          <textarea
            aria-label={"Message " + (i + 1)}
            required
            rows={4}
            value={turn.content}
            onChange={(e) => update(i, { content: e.target.value })}
          />
        </div>
      ))}
      <button
        type="button"
        disabled={turns.length >= 32}
        onClick={() => set([...turns, { role: "user", content: "" }])}
      >
        <Plus size={15} />
        Add turn
      </button>
    </>
  );
}
function Recorded() {
  const [index, I] = useState(0),
    example = examples[index];
  return (
    <div className="split">
      <Panel title="Recorded scenarios">
        <p>
          Explore a saved result. This uses no provider quota and creates no
          requests or receipts.
        </p>
        <div className="stack">
          {examples.map((e, i) => (
            <button
              key={e.label}
              aria-pressed={index === i}
              className="menu-line"
              onClick={() => I(i)}
            >
              {e.label}
              <State value={e.decision} tone={e.decision} />
            </button>
          ))}
        </div>
      </Panel>
      <Panel title="Synthetic example">
        <div className="row">
          <State value={example.decision} tone={example.decision} />
          <small>Offline · {example.level}</small>
        </div>
        <code>
          {example.stage} · {example.example}
        </code>
        <Timeline recorded findings={example.findings} />
      </Panel>
    </div>
  );
}
export function Playground() {
  const { ws, builder } = useSpace(),
    q = useConfig(),
    a = useAction(),
    [mode, M] = useState("Offline examples"),
    [turns, T] = useState([{ role: "user", content: prompts[0] }]),
    [result, R] = useState<Completion>();
  const c = q.data,
    p = result?.controlplane;
  if (!c) return <Wait {...q} />;
  return (
    <>
      <div className="row">
        <Segments
          label="Playground mode"
          values={process.env.NEXT_PUBLIC_LOCAL_REHEARSAL === "1"
            ? ["Offline examples"]
            : ["Offline examples", "Live request"]}
          value={mode}
          set={(v) => {
            if (!a.busy) {
              M(v);
              R(undefined);
            }
          }}
        />
        <p>
          Google Gemini · {c.model} · {c.policy} · {c.mode}
        </p>
      </div>
      {mode === "Offline examples" ? (
        <Recorded />
      ) : (
        <div className="split">
          <Panel title="Conversation">
            {a.feedback}
            {builder ? (
              <form
                onSubmit={a.form(async (f) => {
                  R(undefined);
                  const key = String(f.get("key")).trim();
                  if (!key) throw Error("Enter an inference key.");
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
                <fieldset disabled={a.busy} className="stack">
                  <Editor
                    turns={turns}
                    set={(v) => {
                      T(v);
                      R(undefined);
                    }}
                  />
                  <details>
                    <summary>Advanced settings</summary>
                    <label>
                      Max output tokens
                      <input
                        name="limit"
                        type="number"
                        min="1"
                        max="1024"
                        required
                        defaultValue="128"
                      />
                    </label>
                    <p>
                      The provider may apply a lower limit. Streaming is
                      unavailable.
                    </p>
                  </details>
                  <label>
                    Scoped inference key
                    <input
                      type="password"
                      name="key"
                      required
                      autoComplete="off"
                    />
                  </label>
                  {c.credential_configured ? (
                    <p>
                      Live requests use your provider quota and may run
                      additional evaluations.
                    </p>
                  ) : (
                    <a href="/console/integrations">
                      Configure a provider before submitting →
                    </a>
                  )}
                  <button
                    className="primary"
                    disabled={!c.credential_configured || a.busy}
                  >
                    {c.credential_configured ? (
                      <Play size={14} />
                    ) : (
                      <LockKeyhole size={14} />
                    )}
                    {a.busy ? "Submitting…" : "Submit live request"}
                  </button>
                </fieldset>
              </form>
            ) : (
              <p>Developer access is required to submit a live request.</p>
            )}
          </Panel>
          <Panel title="Governed response">
            {p ? (
              <>
                <div className="row">
                  <State value={p.decision} tone={p.decision} />
                  <small>
                    Live submission · {p.provider_calls ?? "—"} generation calls
                  </small>
                </div>
                <code>
                  {p.decision === "ERROR"
                    ? "Operational failure · " +
                      p.error_code +
                      " · " +
                      p.request_id
                    : p.decision === "ESCALATE"
                      ? "Response withheld for review."
                      : p.decision === "BLOCK"
                        ? "Blocked by policy. No content released."
                        : result?.choices?.[0]?.message.content ||
                          "No text returned."}
                </code>
                <Facts
                  rows={[
                    ["Provider", p.provider],
                    ["Model", p.model_used],
                    ["Inference tokens", result?.usage?.total_tokens],
                    ["Handler", ms(p.handler_ms)],
                  ]}
                />
                <Timeline
                  report={p.governance}
                  findings={p.governance?.findings || []}
                  providerMs={p.provider_ms}
                />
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
              <Blank title={a.busy ? "Evaluating request…" : "No response yet"}>
                Submit a request to inspect the recorded response, timings and
                evidence.
              </Blank>
            )}
          </Panel>
        </div>
      )}
    </>
  );
}
