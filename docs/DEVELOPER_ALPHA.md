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

Set `CONTROLPLANE_PLATFORM_ENABLED=1`, `UPSTREAM_PROVIDER=google_gemini`, and a generated Fernet key in `CONTROLPLANE_PROVIDER_ENCRYPTION_KEY` for the feature branch only. Use Vercel Sensitive values for credentials. Use workspace-owned Gemini keys by default. For a protected Preview with a billing-disabled shared Gemini key, set `CONTROLPLANE_PLATFORM_SHARED_INFERENCE=1` and bind that branch's `GEMINI_API_KEY`. Workspace-owned keys take precedence. Keep Deploy Protection enabled.

Restore the preceding preview deployment to roll back the app. Keep the isolated database and encryption key so workspace credentials and audit evidence remain available. No production database changes are required for the draft.
