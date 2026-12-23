import { useEffect, useState } from "react";
import { api, useLoad } from "./client";
import { CopyValue, useAction, useSpace, Wait } from "./ui";
import { Detail } from "./data";
import { verify, type Result, type Receipt } from "./verification";
import { Facts, State } from "./parts";
const waiting: Result = {
  signature: "Not yet verified",
  payload: "Not yet verified",
};
const unavailable: Result = {
  signature: "Unavailable",
  payload: "Unavailable",
};
function check(value: string) {
  return (
    <State
      value={value}
      tone={
        ["Valid", "verified", "Present"].includes(value)
          ? "ALLOW"
          : value.toLowerCase() === "failed"
            ? "BLOCK"
            : ""
      }
    />
  );
}
export function ReceiptView({ event }: { event: Detail["request"] }) {
  const { ws, root } = useSpace(),
    a = useAction(),
    q = useLoad<Receipt>(
      "/api/events/" + encodeURIComponent(event.request_id) + "/verification",
      ws.id,
    ),
    r = q.data;
  const [result, S] = useState<Result>(waiting),
    [key, K] = useState("");
  useEffect(() => {
    let active = true;
    S(waiting);
    K("");
    if (!r?.signed_receipt) {
      S(unavailable);
      return;
    }
    api<{ public_key: string; keys?: Record<string,string> }>("/api/receipt-public-key")
      .then(async (p) => {
        const id = r.signed_receipt?.kid;
        const candidate = id && p.keys ? p.keys[id] : p.public_key;
        const status = await verify(r, event, candidate);
        const pins = process.env.NEXT_PUBLIC_RECEIPT_PINS;
        if (pins !== undefined && !pins.split(",").some(
          pin => /^[0-9a-f]{64}$/.test(pin) && pin === status.fingerprint
        )) throw new Error("Untrusted signer");
        if (active) {
          K(candidate);
          S(status);
        }
      })
      .catch(() => {
        if (active) S(unavailable);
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
          <Facts
            rows={[
              ["Ledger record", check(r.persisted ? "Present" : "Unavailable")],
              ["Chain through request", check(r.chain)],
              ["Signed receipt", r.signed_receipt ? "Issued" : "Unavailable"],
              ["Ed25519 signature", check(result.signature)],
              ["Signed claims match event", check(result.payload)],
            ]}
          />
          <p className="notice">
            Checks use this deployment’s public key. Compare the fingerprint
            with an independently trusted key before relying on the signer. A
            valid receipt cannot establish factual correctness.
          </p>
          <h3>Signing key · SHA-256</h3>
          <code>{result.fingerprint || "Unavailable"}</code>
          <h3>Policy fingerprint</h3>
          {event.action?.governance?.configuration ? (
            <p>
              {event.action.governance.configuration.mode} · Revision{" "}
              {event.action.governance.configuration.revision} ·{" "}
              {event.decision}
            </p>
          ) : (
            <p>
              Historical event. Missing fingerprints cannot be reconstructed.
            </p>
          )}
          <code>
            {event.action?.governance?.policy_version || "Unavailable"}
          </code>
          <h3>Ledger hash</h3>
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
            <summary>Public key and verification instructions</summary>
            <p>
              The chain check covers at most 10,000 rows through this request.
              Longer prefixes report unavailable.
            </p>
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
