type Status = "Valid" | "Failed" | "Unavailable" | "Not yet verified";
export type Result = {
  signature: Status;
  payload: Status;
  fingerprint?: string;
};
type Expected = {
  request_id: string;
  tenant_id: string;
  ledger_hash: string;
  decision: string;
  policy: string;
};
export type Receipt = {
  request_id: string;
  tenant_id: string;
  chain: string;
  decision: string | null;
  persisted: boolean;
  signed_receipt?: { algorithm: string; signature: string; payload: string; kid?: string };
};
const bytes = (s: string) => Uint8Array.from(atob(s), (x) => x.charCodeAt(0));
export async function verify(
  r: Receipt,
  d: Expected,
  key: string,
): Promise<Result> {
  const s = r.signed_receipt,
    unavailable: Result = { signature: "Unavailable", payload: "Unavailable" };
  if (!s || !globalThis.crypto?.subtle) return unavailable;
  try {
    const rawKey = bytes(key);
    const pk = await crypto.subtle.importKey("raw", rawKey, "Ed25519", false, [
      "verify",
    ]);
    const fingerprint = Array.from(
      new Uint8Array(await crypto.subtle.digest("SHA-256", rawKey)),
      (x) => x.toString(16).padStart(2, "0"),
    ).join("");
    const raw = bytes(s.payload);
    const valid =
      s.algorithm === "Ed25519" &&
      (s.kid === undefined || s.kid === fingerprint) &&
      (await crypto.subtle.verify("Ed25519", pk, bytes(s.signature), raw));
    if (!valid) return { signature: "Failed", payload: "Failed", fingerprint };
    const c = JSON.parse(new TextDecoder().decode(raw));
    const match =
      r.persisted &&
      r.chain === "verified" &&
      r.decision === d.decision &&
      r.tenant_id === d.tenant_id &&
      r.request_id === d.request_id &&
      c.version === 1 &&
      c.workspace_id === d.tenant_id &&
      c.request_id === d.request_id &&
      c.ledger_hash === d.ledger_hash &&
      c.decision === d.decision &&
      c.policy === d.policy;
    return {
      signature: "Valid",
      payload: match ? "Valid" : "Failed",
      fingerprint,
    };
  } catch (e) {
    return e instanceof DOMException && e.name === "NotSupportedError"
      ? unavailable
      : { signature: "Failed", payload: "Failed" };
  }
}
