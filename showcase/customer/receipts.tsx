import { useEffect, useState } from "react";
import { api, useLoad } from "./client";
import { CopyValue, useAction, useSpace, Wait } from "./ui";
import { Detail } from "./data";
type Receipt = {
  request_id: string;
  tenant_id: string;
  chain: string;
  persisted: boolean;
  signed_receipt?: { algorithm: string; signature: string; payload: string };
};
const bytes = (s: string) => Uint8Array.from(atob(s), (x) => x.charCodeAt(0));
export async function verify(r: Receipt, d: Detail["request"], key: string) {
  const s = r.signed_receipt;
  if (!s || !crypto.subtle) return "Unavailable";
  try {
    const pk = await crypto.subtle.importKey(
      "raw",
      bytes(key),
      "Ed25519",
      false,
      ["verify"],
    );
    const valid = await crypto.subtle.verify(
      "Ed25519",
      pk,
      bytes(s.signature),
      bytes(s.payload),
    );
    const c = JSON.parse(atob(s.payload));
    return valid &&
      s.algorithm === "Ed25519" &&
      c.version === 1 &&
      c.workspace_id === d.tenant_id &&
      c.request_id === d.request_id &&
      c.ledger_hash === d.ledger_hash &&
      c.decision === d.decision &&
      c.policy === d.policy
      ? "Valid"
      : "Failed";
  } catch (e) {
    return e instanceof DOMException && e.name === "NotSupportedError"
      ? "Unavailable"
      : "Failed";
  }
}
export function ReceiptView({ event }: { event: Detail["request"] }) {
  const { ws, root } = useSpace(),
    a = useAction(),
    q = useLoad<Receipt>(
      "/api/events/" + encodeURIComponent(event.request_id) + "/verification",
      ws.id,
    ),
    r = q.data;
  const [signature, S] = useState("Checking…"),
    [key, K] = useState("");
  useEffect(() => {
    let active = true;
    S("Checking…");
    K("");
    if (!r?.signed_receipt) {
      S("Unavailable");
      return;
    }
    api<{ public_key: string }>("/api/receipt-public-key")
      .then(async (p) => {
        const status = await verify(r, event, p.public_key);
        if (active) {
          K(p.public_key);
          S(status);
        }
      })
      .catch(() => {
        if (active) S("Unavailable");
      });
    return () => {
      active = false;
    };
  }, [r, event]);
  return (
    <section className="stack">
      <h2>Receipt verification</h2>
      {!r ? (
        <Wait {...q} />
      ) : (
        <>
          <p>
            Ledger record · {r.persisted ? "Present" : "Unavailable"}
            <br />
            Chain through request · {r.chain}
            <br />
            Signed receipt · {r.signed_receipt ? "Issued" : "Unavailable"}
            <br />
            Ed25519 signature · <strong>{signature}</strong>
          </p>
          <code>{event.ledger_hash}</code>
          {a.feedback}
          <button
            disabled={a.busy}
            onClick={() =>
              a.run(
                () =>
                  api(root + "/acknowledgments", "POST", {
                    step: "receipt",
                    subject: event.ledger_hash,
                  }),
                "Receipt inspection acknowledged.",
              )
            }
          >
            Acknowledge inspection
          </button>
          <div className="row">
            <CopyValue value={event.request_id} />
            <a
              download="receipt.json"
              href={
                "data:application/json;charset=utf-8," +
                encodeURIComponent(
                  JSON.stringify(
                    {
                      ...r,
                      public_key: key || null,
                      ledger_hash: event.ledger_hash,
                    },
                    null,
                    2,
                  ),
                )
              }
            >
              Download receipt JSON
            </a>
          </div>
          <details>
            <summary>Verify independently</summary>
            <p>Signing public key (base64)</p>
            <code>{key || "Unavailable"}</code>
            <p>
              Confirm the key with an independently trusted record.
              Base64-decode the public key, signature and payload. Verify
              Ed25519 against the exact payload bytes, then compare workspace,
              request, policy, decision and ledger hash. This browser checks the
              deployment’s own key. Integrity does not establish factual
              accuracy.
            </p>
          </details>
        </>
      )}
    </section>
  );
}
