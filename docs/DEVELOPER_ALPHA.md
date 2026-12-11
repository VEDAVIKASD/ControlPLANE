# Developer Alpha

The platform preview starts from Phase 1 commit `5ad3b64780c374c0bbb286bb1a5152d24c97a023`. The browser console lives at `/developer`.

## Onboard a developer

1. Register with an email and password. Save the one-time recovery code, then sign in. Email is an account identifier. Recovery uses the saved code and a replacement password.
2. Create a workspace and an organization, or add a workspace under an organization you own. Choose the active workspace before opening keys, settings, members or audit events.
3. When needed, save a billing-disabled Gemini Developer API key in workspace settings. It is encrypted at rest and never returned. The workspace uses the validated Flash-Lite adapter.
4. Create an inference key and copy it from its one-time display. Send the example request from the console or use the shown curl command. The bearer key determines the workspace.
5. Open the event and receipt in Audit events. Receipt verification checks the existing ledger chain through the request row. An audit-read key can fetch event details and verification through the API.
6. Revoke or rotate the key in API keys. The previous credential stops authenticating new requests.

Workspace owners manage administrators. Owners and administrators manage developers and viewers, assign an existing policy, and store or remove the workspace provider credential. Developers can create, rotate and revoke their own keys. Viewers can read workspace events and receipts. One-time invitation codes expire after 24 hours and can be redeemed by a signed-in developer. Removing a member or reducing their role to viewer revokes their keys in that workspace. Recovering an account invalidates existing sessions and keys issued by that account.

## Preview database and environment

Apply `ledger/schema.sql` and then `ledger/migrations/001_developer_platform.sql` to an empty isolated PostgreSQL database. The platform migration adds eight tables and their indexes in one transaction. Existing ledger records require no backfill. Both preview services use the same explicitly scoped `CONTROLPLANE_DATABASE_URL`.

Set `CONTROLPLANE_PLATFORM_ENABLED=1`, `UPSTREAM_PROVIDER=google_gemini`, and a generated Fernet key in `CONTROLPLANE_PROVIDER_ENCRYPTION_KEY` for the feature branch only. Use Vercel Sensitive values for credentials. Use workspace-owned Gemini keys by default. For a protected Preview with a billing-disabled shared Gemini key, set `CONTROLPLANE_PLATFORM_SHARED_INFERENCE=1` and bind that branch's `GEMINI_API_KEY`. Set `CONTROLPLANE_SHARED_WORKSPACES` to the comma-separated workspace UUIDs authorized to use it. An empty list disables shared inference for every workspace. Workspace-owned keys take precedence. Keep Deploy Protection enabled.

Restore the preceding preview deployment to roll back the app. Keep the isolated database and encryption key so workspace credentials and audit evidence remain available. No production database changes are required for the draft.

## Initial verification before the shared preview credential

Chromium verified registration, sign-in, workspace creation, key creation and one-time display, revocation, and sign-out on the first Developer Alpha preview at commit `0f28c0e484c6d36229f3ab6717200ae3b5f779d1`. A separate account received HTTP 403 for the first workspace's settings, keys and a forged workspace header. Requests for an absent event and receipt under the second account's own workspace returned HTTP 404. The revoked inference key and logged-out session both received HTTP 401.

The hosted inference request authenticated and returned HTTP 503 at provider selection because the feature branch lacked a Gemini credential. The local Chromium test used the actual gateway, policy and receipt code with a fixture at the Gemini transport boundary. Its scoped request returned ALLOW, persisted a row and verified the chain. The second account received HTTP 404 for that exact request and receipt. The integration suite also covers recovery code reuse, session and API key invalidation, one-use membership invitations, viewer restrictions, policy assignment and workspace-key scoping.

## Hosted Phase 2 verification · 11 December 2026

The running gateway reported canonical feature revision `8327cd9cfec519de308cc59d3602fc9580e15c80`. Two QA accounts registered, signed in and created independent organizations and workspaces using the hosted API. Chromium created a scoped inference key, sent the onboarding example and displayed the governed answer and receipt. The same account opened the receipt again after refreshing at desktop width.

| Evidence | Observed value |
| --- | --- |
| Request | `4ae43f20-a49b-4c58-9ec0-4c4949cc10de` |
| Workspace | `149dc161-cf93-44a4-a6c0-4440d59b8d97` |
| Provider, model, decision | google_gemini, gemini-3.5-flash-lite, ALLOW |
| Provider-reported usage | 12 prompt, 50 completion, 62 total, zero reported thinking tokens |
| Timing | Provider 8977.86 ms, audit 33.62 ms, gateway handler 9126.96 ms |
| Isolated ledger | controlplane_platform on Neon branch br-autumn-shadow-b846y04h. The production ledger contained zero matches for this request. |
| Request row hash | `37e2bbbcc22888f8ef05faaac20ac5babf3291492d9e7363c3924aba9090b3ae` |

The authorized verification endpoint checked the ledger prefix. An independent Ed25519 verifier checked the response signature and matched the signed workspace, request, decision and ledger hash with the Neon row. To verify a receipt, decode the base64 payload and signature and verify those exact payload bytes using the public key from a trusted deployment record. The base64 public key for this preview verification is `KOBR1UBs/FzOuMgMur2QjJ7Slv/T1uy49cTqEPMO/Jc=`. Configure a separate 32-byte base64 Ed25519 seed in branch-scoped Sensitive variable `CONTROLPLANE_RECEIPT_SIGNING_KEY`. Archive the public verification key when rotating. The endpoint signs verified rows only. An unconfigured deployment returns its existing chain-verification response without a signature.

The unrelated workspace received 404 for this exact event and receipt, and 403 when claiming the owner's workspace. Its event list excluded the request. After accepting a viewer invitation, the second account could read the event and received 403 for key creation and policy writes. An audit-only key could read the event and received 401 on inference. Revoked audit and inference keys returned 401. Advancing only the disposable test session's database expiry into the past produced 401 on the next authenticated call. The test-issued API keys were revoked.

Project-wide Vercel deployment protection was disabled during verification. Shared Gemini usage is restricted in application code to explicitly authorized workspace IDs. Registered users otherwise need their own workspace credential. This preview uses the owner-confirmed billing-disabled Gemini key.

At the first live verification the stored policy label repeated the workspace UUID. The subsequent gateway fix records the workspace's assigned policy identifier separately from its tenant ID. Earlier hash-chained rows retain their original labels. The request page also constrains long examples and workspace selectors on narrow screens and makes the scrollable curl example keyboard-focusable.
