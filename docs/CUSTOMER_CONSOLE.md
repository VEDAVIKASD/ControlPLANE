# Customer console · Phase 4B

Use the Next.js App Router for the customer session. Its developer page already used same-origin cookies, CSRF, workspace membership and key scopes. Preserve those contracts and reuse the governance finding renderer. Vite depends on a separate bearer token, so its source remains available for standalone use. The deployed /app and /developer bookmarks redirect into /console. Public marketing and the recorded demo remain separate. No server-rendered page embeds tenant data.

The layout retains navigation and theme across pages. Switching workspaces reloads the document with only a workspace ID in tab storage. Every data read rechecks membership. Sign-out clears selection. Requests use no-store and errors never substitute simulated data.

## Visual comparison

These are local synthetic fixtures. The before images use the accepted Phase 4 code. The after images use the same scenario on the UX branch. IDs and times differ between runs. [Dark mobile](evidence/ux/after/mobile.png) · [Empty desktop](evidence/ux/after/empty.png) · [Empty mobile](evidence/ux/after/empty-mobile.png)

| Page | Phase 4 | Phase 4B | Change |
| --- | --- | --- | --- |
| Overview | [Before](evidence/ux/before/overview.png) | [After](evidence/ux/after/overview.png) | Six setup actions lead until complete. Recorded activity then takes priority. |
| Request explorer | [Before](evidence/ux/before/events.png) | [After](evidence/ux/after/events.png) | Manual refresh, compact filters, decision labels and a detail drawer with execution stages. |
| Policies | [Before](evidence/ux/before/policies.png) | [After](evidence/ux/after/policies.png) | Assignment, protections, evidence and tools are grouped. Confirm threshold edits from the slider or number input. |
| Audit receipts | [Before](evidence/ux/before/receipts.png) | [After](evidence/ux/after/receipts.png) | Open a record to check persistence, chain, signature, event match and signer fingerprint. Export JSON. |
| Human review | [Before](evidence/ux/before/reviews.png) | [After](evidence/ux/after/reviews.png) | Pending and resolved cases have separate views. A confirmed judgment is permanent and cannot release output. |
| API keys | [Before](evidence/ux/before/api-keys.png) | [After](evidence/ux/after/api-keys.png) | Scope guidance, creation dialog, one-time value display and confirmed rotation and revocation. |
| Integrations | [Before](evidence/ux/before/integrations.png) | [After](evidence/ux/after/integrations.png) | Guided Gemini setup separates credential storage from connectivity. |
| Playground | [Before](evidence/ux/before/playground.png) | [After](evidence/ux/after/playground.png) | Offline scenarios open by default. Live mode requires a scoped key and explicit submission. |
| API reference | [Before](evidence/ux/before/api-reference.png) | [After](evidence/ux/after/api-reference.png) | Endpoint navigation, highlighted examples in three languages, schemas and errors. |
| Usage | [Before](evidence/ux/before/usage.png) | [After](evidence/ux/after/usage.png) | Separate inference and evaluator totals, coverage limits and overlapping latency measurements. |
| Team access | [Before](evidence/ux/before/team.png) | [After](evidence/ux/after/team.png) | Directory, role guidance and invitation controls reflect membership permissions. |
| Settings | [Before](evidence/ux/before/settings.png) | [After](evidence/ux/after/settings.png) | Workspace details, account recovery and workspace creation have distinct sections. |

Shared components in showcase/customer handle status labels, segmented choices, empty states, facts and execution timelines. The workspace switcher stays in the header. Navigation collapses to a dialog at narrow widths. The authenticated session supplies the activation step. Other steps use workspace configuration, request history and explicit acknowledgments. Acknowledging a receipt records inspection only.

A valid Ed25519 signature authenticates the bytes under the displayed key. A separate check compares the signed claims with the selected event. The deployment supplies the key, so verify its fingerprint against a trusted external record. Neither check proves the underlying model answer true.

## Routes and feature parity

| Route | Previous surface | Current behavior |
| --- | --- | --- |
| / | Showcase | Public site, demo request and recorded scenarios unchanged |
| /login, /activate, /recover | Developer access forms | Session sign-in, single-use private activation and recovery. Registration stays closed |
| /console | Vite summary and Developer setup | Date ranges, decisions, intervention rate, risk, volume, recent requests, timing and setup |
| /console/events | Vite requests and drawer | Manual refresh, search, filters, pagination, scrutiny and claim detail without rendering raw claims |
| /console/policies | Developer assignment and Vite risk appetite | Assign supported policies, read enforcement and edit appetite. No custom rules |
| /console/receipts | Developer receipt and ledger detail | Exact ID search, prefix and WebCrypto signature checks, public key, JSON download |
| /console/reviews | Vite feedback | Request escalation queue, one immutable agree or disagree judgment per escalation. No release action |
| /console/api-keys | Developer keys | Issue, rotate, revoke and display new secret once. Only record IDs persist alongside key metadata and digest |
| /console/integrations | Developer provider settings | Workspace Gemini credential management. Stored does not establish live connectivity |
| /console/playground | Developer example | Multi-turn editor, bounded output, explicit scoped request and separate static illustration |
| /console/api-reference | Developer curl example | Endpoint, auth, response and error notes plus three languages |
| /console/usage | Partial Vite metrics | Counts, observed inference and evaluator tokens, timing and model distribution. No cost estimates |
| /console/team, /console/settings | Developer workspace forms | Membership roles, invitations, join, create workspace, recovery and logout |
| /app, /developer | Older bookmarks | Redirect to authenticated shell with workspace or request hints. Membership governs selection |
| /console/receipt/[id] | Showcase browser-grant page | Preserved outside customer layout, requires the existing demo receipt grant |

Standalone Vite remains in the repository. Its operator token entry, simulation seed, calibration and free-form reviewer identity are intentionally outside the customer interface. Existing service APIs remain available to their authorized clients.

## Backend and authorization

Under /api/platform/workspaces/{tenant}, GET activity and configuration are projections for current members. An optional request_id performs exact lookup. POST acknowledgments records an account-specific setup_check against the assigned policy ID or an existing request hash. This is user acknowledgment, not proof of reading or successful verification. POST judgments/{rid} takes agree, derives the actor from the session and locks the workspace row through ledger commit on PostgreSQL. It checks existing request-level human_review actions first. Legacy browser workspace review submissions are rejected. The service operator feedback interface remains separate. Event detail adds policy and ledger_hash for comparison. Workspace appetite changes use the authenticated actor. All new writes use browser CSRF validation. No new DDL or updates to historical events.

| Capability | Owner | Admin | Developer | Viewer |
| --- | --- | --- | --- | --- |
| Workspace activity, usage, policies, receipts, acknowledgments | Yes | Yes | Yes | Yes |
| Issue / rotate / revoke keys | Workspace | Workspace | Own | No |
| Live playground with scoped credential | Yes | Yes | Yes | No |
| Assign policy, change appetite, manage BYOK or judge escalation | Yes | Yes | No | No |
| Member directory and invitations | Non-owner roles | Developer and viewer management | No | No |
| Create workspaces | Own organizations or new | Own organizations or new | Own organizations or new | Own organizations or new |
| Staff provisioning | No | No | No | No |

Aggregates and filtering use the latest 1,000 scoped request projections before filtering. The UI labels truncation. The queue has the same limit. Use exact ID lookup for older requests. Volume shows up to 14 active UTC dates. A single active date is split into four-hour UTC buckets using only retrieved requests. Intervention counts BLOCK, MODIFY and ESCALATE. Errors remain in the denominator. Latencies are sample means, missing values are excluded, and token sums include reported values only. Governance time combines deterministic, input, retrieval and output measurements. Evaluator time is nested. Risks use non-ALLOW or medium/high scrutiny categories. Legacy rows may have no such report. No verification count is inferred from stored events. Chain verification retains the existing 10,000-row prefix limit. Signatures use the deployment key at inspection time. Independent trust requires an external public-key pin. No key prefix, issue date or expiration was added to the existing key schema.

## Historical Phase 4 Preview handoff

The owner has accepted that deployment. These original instructions apply only to the parent branch. The UX branch has no approved transfer of Sensitive variables.

The Git integration created preview/feature/customer-console on Neon project raspy-credit-84040331. Only use branch br-noisy-waterfall-b8nak97d and the new database controlplane_customer_console. The approved ledger/schema.sql, ledger/migrations/001_developer_platform.sql and ledger/migrations/002_private_activation.sql are applied. No schema rerun is necessary. Never point this branch at the default database, production, or the Phase 3A/3B acceptance databases.

Vercel reported zero custom environment slots. The durable option on the current plan is owner-managed Sensitive Preview overrides on project tle-error/controlplane, Git branch feature/customer-console only. Leave all existing scopes and identities unchanged.

1. Bind CONTROLPLANE_DATABASE_URL to the isolated database using TLS and a dedicated least-privileged application login. Grant the required platform table operations and sequence usage, read/insert on audit_events, read/insert on request_reservations and read/write on tenant_settings. Keep schema ownership and audit update/delete rights separate. The three approved files do not create this login.
2. Supply the exact original CONTROLPLANE_PROVIDER_ENCRYPTION_KEY and CONTROLPLANE_RECEIPT_SIGNING_KEY from the owner's trusted private source. Do not copy via chat, decrypt existing Sensitive values or substitute new keys. If originals cannot be supplied, keep acceptance paused until an identity-preserving solution is approved.
3. Set CONTROLPLANE_PLATFORM_ENABLED=1, CONTROLPLANE_PLATFORM_SHARED_INFERENCE=0, CONTROLPLANE_DEMO_FIXTURE=1, UPSTREAM_PROVIDER=google_gemini and GEMINI_MODEL=gemini-3.5-flash-lite on this Preview branch. Do not attach a shared API key. Provision only synthetic accounts under separately authorized staff access. Never reuse live customer workspaces or Phase 3 test grants.
4. After owner authorization redeploy Preview and check the exact SHA, database identity, expected anonymous 401 and signing public-key SHA-256 fingerprint 60d74fbdc9af9bbc4ac65f88d7c05de616cf6b10d7e0b41366cd4648bb808d93 before exercises. Verify BYOK identity continuity against an owner-approved non-live test ciphertext. Exercise private sessions, roles and two-workspace denial, ledger chain and independent receipt verification. No live requests are authorized.

## Local browser reproduction

Install the repository dev dependencies and a separate Playwright Python client, Chromium and axe-core. Build showcase and run Next on 127.0.0.1 port 3145. From the repository root run PYTHONPATH=. AXE_JS=/path/to/axe.min.js CHROMIUM=/path/to/chromium python tests/browser/customer.py in a clean local environment. QA_OUTPUT selects the screenshot directory. The harness serves a disposable SQLite-backed FastAPI TestClient for /api, blocks off-origin requests and intercepts /v1. It uses ephemeral local test keys and no hosted credentials.

[Overview](evidence/customer/overview.png) · [Mobile](evidence/customer/mobile.png) · [Events](evidence/customer/events.png) · [Policies](evidence/customer/policies.png) · [Review](evidence/customer/reviews.png) · [Usage](evidence/customer/usage.png) · [Integrations](evidence/customer/integrations.png) · [Playground](evidence/customer/playground.png)
