import test from "node:test";
import assert from "node:assert/strict";
import { verify } from "./verification.ts";
import { generateKeyPairSync, sign } from "node:crypto";
const { privateKey, publicKey } = generateKeyPairSync("ed25519");
const key = Buffer.from(
  publicKey.export({ format: "jwk" }).x,
  "base64url",
).toString("base64");
const d = {
  tenant_id: "fixture",
  request_id: "a",
  policy: "policy",
  decision: "ALLOW",
  ledger_hash: "hash",
};
const bytes = Buffer.from(
  JSON.stringify({ ...d, workspace_id: d.tenant_id, version: 1 }),
);
const r = {
  ...d,
  persisted: true,
  chain: "verified",
  signed_receipt: {
    algorithm: "Ed25519",
    signature: sign(null, bytes, privateKey).toString("base64"),
    payload: bytes.toString("base64"),
  },
};
test("signature and payload binding are distinct", async () => {
  const valid = await verify(r, d, key);
  assert.equal(valid.signature, "Valid");
  assert.equal(valid.payload, "Valid");
  assert.equal(valid.fingerprint.length, 64);
  for (const field of Object.keys(d)) {
    const changed = await verify(r, { ...d, [field]: "changed" }, key);
    assert.equal(changed.signature, "Valid");
    assert.equal(changed.payload, "Failed");
  }
});
test("unsigned and tampered records", async () => {
  assert.equal((await verify({}, d, key)).signature, "Unavailable");
  assert.equal(
    (
      await verify(
        {
          ...r,
          signed_receipt: { ...r.signed_receipt, payload: btoa("changed") },
        },
        d,
        key,
      )
    ).signature,
    "Failed",
  );
});
test("reject inconsistent receipt envelopes even with a valid signature", async () => {
  for (const change of [{ decision: "BLOCK" }, { chain: "failed" }, { persisted: false }]) {
    const status = await verify({ ...r, ...change }, d, key);
    assert.equal(status.signature, "Valid");
    assert.equal(status.payload, "Failed");
  }
});
test("key identifiers must agree with the actual Ed25519 key", async () => {
  const { fingerprint } = await verify(r, d, key);
  const signed = kid => ({ ...r, signed_receipt: { ...r.signed_receipt, kid } });
  assert.equal((await verify(signed(fingerprint), d, key)).signature, "Valid");
  assert.equal((await verify(signed("a".repeat(64)), d, key)).signature, "Failed");
});
