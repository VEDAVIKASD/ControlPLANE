# Phase 4C · Customer governance

## Request and release boundary

Workspace inference keys resolve a current membership, workspace, credential and configuration snapshot. A shared read lock pairs the credential with its authorizations. A concurrent edit applies to subsequent requests. An already accepted request uses its snapshot. The risk setting and assigned policy still feed the existing engine. The application does not infer evaluator permission from a saved key, request parameters, environment opt-ins or the offline demonstration.

The gateway reserves the request ID, checks spend limits, validates declarations and runs the existing conversation analyzer. It checks untrusted messages and split instructions, treats client-supplied higher roles as user input and withholds sensitive input before any judge. The Gemini adapter retains its final outbound check. An authenticated local prevention returns BLOCK and zero generation tokens. The gateway never executes tools. The emitted function must be declared, registered and permitted. When verified provenance is required, an otherwise allowed consequential proposal is held because a caller-supplied conversation ID cannot prove origin.

Generated text goes through local safety checks regardless of the tier trigger. The workspace evidence index replaces the demonstration verifier for customer facts. The candidate for release goes to the existing claim assessment stage. A judge cannot downgrade a local hold. The most restrictive disposition applies to the response as a whole.

| Decision | Customer response |
| --- | --- |
| ALLOW | Approved content and authorized calls |
| MODIFY | Remediated text only, with fresh message structure and no replay metadata or calls |
| BLOCK | Fixed policy explanation with findings |
| ESCALATE | Fixed withholding message and a pending review backed by the request event |
| ERROR | Sanitized category and request ID for provider failures. No assistant response |

Escalation uses the existing workspace review queue. Authorized managers record one judgment. No vote releases text. Customer holds store structured findings without raw withheld claims. Historical event detail suppresses non-ALLOW claim text at read time. Offline demo taint matching retains its internal legacy rows. No raw review archive or content-release route was added.

## Owner configuration

In Integrations, connect a workspace Gemini key. Saving or removing a credential clears existing grants in the same transaction. In Policies, select **Manage governance and evidence**. Review permissions, extra quota and failure behavior before confirming.

| Mode | Routing |
| --- | --- |
| Standard | Default revision zero. Local protections and customer evidence. No external evaluator. Saving Standard clears all grants. |
| Enhanced | Adaptive. With input consent, assess longer inputs, multiple turns, non-user roles or tools. Skip a simple user turn shorter than 24 characters. With both output and evidence consent, assess eligible unresolved claims with relevant evidence. |
| Strict | Require all three consents and an available evaluator. Assess input and each eligible claim. Missing evidence, conflicting sources, exhausted allowance, timeout or invalid evaluation prevents release. No claims means no output judge call. |

The input grant covers conversation and tool declarations. The output grant covers generated claims. Passage transmission has its own permission. Withdrawal is effective on the next request. Each assessment is a separate Gemini operation. Generation has its own usage. The evaluator uses the approved Gemini model supported by the existing judge. A separate dedicated binding remains available only when explicitly selected and mapped server-side for that tenant. There is no automatic fallback.

Defaults are two assessments per request, a 4,800-unit conservative reservation budget, 192 output tokens per assessment, three seconds per assessment and ESCALATE on failure. Limits are 0–9 calls, 0–32,000 reserved units, 64–256 output tokens, up to ten seconds and BLOCK or ESCALATE. The reserve uses payload bytes plus overhead. It is neither billed usage nor a guarantee of free quota.

Owners read and update `/api/platform/workspaces/{tenant}/governance` with the normal session and CSRF header. PUT requires the last revision and exactly one of controls or passage. A 409 requires a fresh read and reconciliation. Controls replace the complete permission set. For example, this update withdraws all evaluator consent from revision 3.

```json
{"revision":3,"controls":{"mode":"standard"}}
```

Owners can approve up to 32 named sources of up to 1,200 characters each. Use the same identifier to approve a new version. Clear Active to archive or mark a dispute. Each revision stores actor, server timestamp, source version and status. Archived passages are excluded from support and transmission. A stale-only match, disputed source or incompatible typed values can hold a response. An absent match means UNVERIFIABLE. The existing lexical index and typed comparisons cannot resolve arbitrary natural-language conflicts. No customer imports the bundled refund policy.

## Persistence and verification

[Migration 003](../ledger/migrations/003_workspace_governance.sql) adds only workspace_governance, keyed by workspace and revision with foreign keys to existing accounts and workspaces. Existing rows and ledger hashes remain untouched. The descending revision lookup uses the composite primary key. Save holds the workspace lock and inserts the snapshot and governance_edit event atomically. The audit event includes a manifest and source hashes. Evidence text lives in the restricted snapshot table and is returned only through the owner endpoint. Historical snapshots retain archived text. Approve retention and database access before using real data.

For a separately approved isolated environment, have the schema owner review and apply 003 after 001 and 002, then grant only SELECT and INSERT on the new table to the runtime role. Check for inherited update, delete or truncate privileges. Leave the audit grants unchanged. Verify TLS, database identity, signer identity, membership and schema before traffic. A missing table is a deployment error. A missing workspace row selects Standard. To roll back, stop traffic to the new build and retain all snapshots and audit events. Do not route newly governed workspaces to code that ignores their controls.

New reports bind the effective policy, policy identifier, tool catalog, engine revision, limits, evaluator settings, consent revision, source versions and hashes with SHA-256. The existing Ed25519 v1 receipt commits to the event via its ledger hash. Signing availability at processing time is a capability check. The verification endpoint verifies the persisted chain and signs on read. Historical signatures and absent historical fingerprints remain unchanged.

Timings use monotonic measurements. Local spans exclude separately measured judge and lookup work. Stages without independent timing have no duration. A confirmed audit event records persistence. A failed commit returns an error with failed persistence and unavailable receipt. A storage outage cannot itself guarantee a durable row. Early authentication, malformed requests, configuration failures before reservation and duplicate IDs can fail before a governed event exists.

Generation adapter invocations, HTTP POST dispatch attempts, responses and failed attempts are separate from judge attempts, dispatches, failures and tokens. A dispatch measures entry to HTTP transport, not provider acceptance or billing. Missing remote counts remain unknown. Usage totals with missing observations are partial.

## Review evidence

The following screenshots use disposable local fixtures. The Playground and receipt views use a locally authenticated request with Gemini transport forbidden.

[Policies and evidence](phase4c/governance.png) · [Integrations](phase4c/integrations.png) · [Playground block](phase4c/blocked.png) · [Request Explorer](phase4c/events.png) · [Signed block](phase4c/blocked-receipt.png) · [Human Review](phase4c/reviews.png) · [Usage](phase4c/usage.png)

See [local acceptance](QA_REPORT.md) for benchmarks and remaining risks. Git deployment is disabled for this exact branch in vercel.json. Do not remove that guard or create a Preview without separate approval.
