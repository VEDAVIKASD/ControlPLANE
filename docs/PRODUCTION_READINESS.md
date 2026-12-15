# Phase 5D production readiness

15 December 2026 · Local engineering review only · **NO-GO for hosted rollout**

The parent is Phase 5C at `545181224e193df607cab4aa64a7a014ef7afae7`. This review covers the customer and staff applications, gateway, ledger, private service contract and their deployment boundaries. All destructive tests ran against throwaway data. No production baselines were measured.

## Findings in priority order

No critical defect was confirmed in this review. Severity estimates reflect impact if a reachable control fails. This is a developer review. Independent security review remains a release gate.

| Severity | Exposure and affected boundary | Change and regression evidence |
| --- | --- | --- |
| High | A recovered account could leave an attacker's outstanding invitations redeemable. A session could become invalid while waiting for an account lock. | Invalidate issued invitations on self-recovery and scoped manager removal or demotion. Recheck the locked session. See test_recovery_invite and platform tests. |
| High | In-flight generation could release private output after revocation. | Check workspace key, policy, provider and governance revision again after durable audit. test_revoked_during_inference withholds a sentinel. A final authorization check cannot recall bytes already sent. |
| High | Per-process request accounting could multiply spend across replicas. Separate generation and evaluator checks could overcommit. | Atomic PostgreSQL reservations under ordered scope locks. test_admission races 24 connections and tests both exact budget boundaries. test_limits_and_outage checks exhaustion and storage loss. |
| High | Transport encryption alone could accept an untrusted server on remote database and mail connections. Lead intake could retain plaintext or report false delivery. | Verified system roots and hostname checks, minimum TLS 1.2 for remote PostgreSQL, mandatory delivery configuration, no local copy or raw transport errors. See test_delivery_security.py. External SMTP acceptance remains untested. |
| High | A valid ledger prefix could pass after tail removal. Same-origin public keys alone cannot establish independent trust. | Signed external high-water marks, sequence digest, archived receipt checks and optional browser pins. test_gateway_postgres detects removal and corruption. Protection requires independently retained latest checkpoints and trusted keys. Custody remains open. |
| High | A static service principal accidentally mapped to a platform workspace could still inspect that workspace after a lifecycle change. | Reject UUID workspace identities when resolving static credentials for the console and gateway. test_static_operator_cannot_replace_workspace_authority exercises both. |
| High | Signing a new statement on every read could hide loss of an original signature. | A read-only migration boundary separates legacy events. test_gateway_postgres checks original signature preservation across rotation and failure on lost trust or deleted proofs. |
| Medium | An adapter with a fixed token ceiling could reserve just the caller's smaller maximum. Extra column grants could allow budget edits. | Reserve the adapter ceiling and reject invalid caps and excess permissions. test_fixed_budget_and_privilege_drift checks zero dispatch and recovery after grant correction. |
| Medium | The initial test environment resolved pytest 8.4.2 with advisory PYSEC-2026-1845. | Raised the developer dependency floor and retested with pytest 9.2.0 and pytest-asyncio 1.5.0. |
| Medium | Conflicting request identity, ambiguous JSON, oversized input and repeated sends. | Reject duplicates, non-finite input, conflicting identifiers and oversized bodies. Permanent per-tenant tombstones. test_bounded and test_gateway_postgres. |
| Medium | Incident replay scaled with historical actions and scans required an operator. Failures before commit were invisible. | Bounded reconstruction, minute deduplication, aggregate counters and retention. test_tick, monitoring suite and test_limits_and_outage. A supervisor, alert routing and capacity testing are pending. |

### Boundaries reviewed

- Sales-led activation stays private. Customer login, recovery and activation use persisted attempt buckets. Sessions, workspace membership, key scope, issuer authority, CSRF protection and viewer restrictions remain server checks. Keep browser origins explicit. Require edge abuse limits on anonymous traffic including demo intake before public use.
- Staff MFA, single-use enrollment, recovery, role checks and append-only audit stay independent. Staff never receives the customer DB connection, raw evidence, prompts or provider secrets. The private service still validates signature, audience, expiry, nonce, action, actor role and workspace ownership. An ambiguous result requires reconciliation with the original command identifier. Keep the local-only service guard.
- Provider credentials remain encrypted on the customer side. Treat service credentials, provider encryption, receipt signing, staff MFA encryption, command signing and checkpoint signing as distinct secrets with separate readers. Keep raw secrets out of logs, reports, shell arguments and client bundles. Only public pins enter the client.
- Query parameters use binds. Dynamic identifiers in admission and cleanup come from fixed code lists. Preserve the governance release checks, tenant-specific evidence, blocked tool handling, review revision checks and no-output-on-audit-failure behavior. No new streaming or tool capability. Legacy local fixtures have weaker controls and must remain isolated.

## Enforcement contract

PostgreSQL uses READ COMMITTED and transaction-scoped locks ordered by account, credential and workspace. Account means key creator. Static service traffic uses a separate per-tenant namespace. Never configure a static principal to represent a customer workspace. Use the same primary and settings across replicas. No read replicas or transaction snapshot reuse for admission.

| Setting | Default | Meaning |
| --- | --- | --- |
| CP_WORKSPACE_RPM, CP_ACCOUNT_RPM, CP_KEY_RPM | 60, 60, 30 | Per-scope rolling minute admissions |
| CP_CONCURRENCY | 4 | Unfinished per scope, 60 second lease against a 45 second gateway deadline |
| CP_GENERATION_BUDGET | 250000 | Request bytes plus bounded output per potential generation, per minute per scope |
| CP_EVALUATOR_BUDGET | 120000 | Configured evaluator reservation per minute per scope |
| CP_OUTPUT_CAP | 4096 | Upper bound, also constrained by adapter |
| CP_FAILURES | 5 | Recent committed server failures for this workspace and provider trigger 30 second cooldown |
| CP_MONITOR_DAYS | 7 | Customer monitoring window of 1–31 UTC dates |

The gateway also applies policy window limits. Generation units estimate exposure. They do not reconcile tokenizer-specific overhead or provider invoices. Reservations stay charged for the window even when overestimated. Cap bodies at 128 KiB. One non-streaming choice only. The immutable reservation and all budgets commit together before dispatch. A duplicate Idempotency-Key or X-Request-ID receives 409 within its tenant. Reconcile the original ID after disconnect, timeout or uncertain commit. Never automatically replay an ambiguous generation. A dead worker leaves its lease until expiry. Remote cancellation and provider billing after disconnect cannot be guaranteed.

Admission failure closes dispatch. Required audit, archival or commit failures withhold output. The circuit uses recorded outcomes and admits traffic again as failures age out. It cannot distinguish an idle provider from a healthy one. No external probe or automatic failover runs. Validate adapter caps, provider cancellation, outage recovery, cold starts and replica consistency independently before introducing live traffic.

## Local migration and startup

1. Use a disposable isolated cluster. Quiesce all writers including workers. Capture a consistent backup and record the last existing event ID and current signed checkpoint separately. On an empty customer database install ledger/schema.sql then ledger/migrations/001 through 005 in numeric order. On a 5C database verify the existing version and skip completed steps.
2. As customer owner apply ledger/migrations/006_hardening.sql once with stop-on-error. It is transactional with a three-second lock wait. With writers drained, compare cp_receipt_cutover.legacy_through to the independently recorded maximum audit ID, using zero for an empty ledger. Store that value plus one as first_covered_id. On a disposable lab that already used the earlier draft of 006, recreate the lab from 005. Never move the boundary forward to repair missing proofs. Budget maintenance time for index construction. Never apply customer migrations to staff storage. Separately the staff schema owner can apply console/ops/monitoring-indexes.sql once to the existing staff schema.
3. Follow the distinct grants exercised in tests/lifecycle_lab.py. Grant gateway SELECT and INSERT on cp_admissions plus UPDATE only on outcome and finished. Grant SELECT and INSERT on cp_failures and UPDATE only on total. Grant the gateway SELECT and INSERT on cp_signed_receipts and only SELECT on cp_receipt_cutover. A separate console reader needs SELECT on both. Keep the boundary owner-only for changes. The runtime needs READ COMMITTED, no database CREATE or TEMP, no trigger or deletion rights on enforcement tables and no updates outside the listed columns. Preserve existing append-only ledger and reservation permissions and sequence usage. Grant monitoring only SELECT on cp_failures in addition to its existing projections. Give the independent verifier SELECT on audit_events and cp_signed_receipts. Give a separate cleanup role SELECT and DELETE only on cp_admissions, cp_failures and cp_integrity_checks. Deny public creation, elevated attributes, owner membership and audit mutations. Verify effective inherited privileges and role switching separately.
4. Validate the target hostname, database, role, CA, approved branch and exact artifact against an independently approved manifest. Reject implicit SQLite, shared inference, public signup, wildcard credentialed origins and missing keys. Existing pinned Preview checks remain tied to their historical targets. No Phase 5D hosted identity has been approved.
5. Check /healthz for process liveness and gateway /readyz for bounded configuration, key and database privilege checks. Require 200 with ready true. Treat 503 as unavailable. Readiness checks selected grants, not every deployment prerequisite. Check staff MFA, nonce replay rejection, cross-tenant denial, a synthetic governed request and offline receipt verification before admitting traffic. Never mix old writers with the new archive contract.

## Independent verification and rotation

Use Ed25519. The key ID is lowercase SHA-256 of raw public bytes. The signed version 1 payload is unchanged. Restrict CONTROLPLANE_RECEIPT_SIGNING_KEY to the active raw seed encoded as base64. CP_RECEIPT_HISTORY is a JSON array of base64 raw public keys. At most 16 distinct keys including current are supported. The public key endpoint preserves public_key and adds a keys map. Distribute fingerprints independently and build the customer client with NEXT_PUBLIC_RECEIPT_PINS as comma-separated lowercase hex without whitespace. An unset pin list leaves same-origin trust. Block release in that configuration.

Publish new public pins before changing writers. Verify the old and new fingerprints offline, coordinate cutover and retain old public keys. Old proofs without a kid can be checked by ledger.receipt.verifies against the independent key set. Only legacy events and local SQLite fixtures may receive a retrospective signature. PostgreSQL requests after cutover require the original archived proof and a trusted signer. Missing or mismatched signatures fail verification. A valid archived receipt does not establish external checkpoint freshness. The existing interactive prefix check still caps history at 10,000 events.

Run this pattern from a trusted offline worker with a read-only session factory and independent keys. Persist the first covered ID and stream identity outside the database at migration. For bootstrap only, latest is None after independent reconciliation of the initial head.

```python
from ledger import checkpoint, receipt

claim = await checkpoint.measure(
    sessions, stream_id, anchor=latest, anchors=receipt.pinset(anchor_public_keys),
    receipts=receipt.pinset(receipt_public_keys), archive_start=first_covered_id,
)
sealed = checkpoint.sign(claim, independent_checkpoint_key)
checkpoint.authenticate(sealed, receipt.pinset(anchor_public_keys), stream_id)
```

Store the signed object under immutable external custody with monotonic versioning. Fetch the latest independently on every run. Reject stale or missing anchors after bootstrap. Run after each backup, before and after migration and on an agreed periodic schedule. Page size is 256 in one repeatable-read snapshot. Total work remains linear. Tail loss after the most recent checkpoint is undetectable without another external record. On compromise stop signing, retain affected proofs, quarantine the affected interval, restore trusted public history and compare against independently retained checkpoints. Require separate authorization for rotation. Never silently re-sign historical evidence to repair a mismatch.

## Operations and recovery

- Run `CP_LOCAL_SCAN=1 python -m console.ops.schedule` once per minute from a supervised local worker with a direct staff connection and the existing signed loopback service. An advisory session lock excludes parallel workers. A completed audit row suppresses repeated work for the same database minute. Retry failed reads with fresh nonces, alarm on missing completions and retain intent records. Missed minutes are not backfilled. No hosted scheduler was installed.
- Incident reconstruction returns recent opens plus active incidents and the latest per rule. It reads up to four transitions per selected incident and rejects inconsistent histories. Indexes help lookup. The database may still examine substantial history to identify active incidents, pending reviews and global linkage. Profile these separately on representative data before rollout.
- The global failure total counts recorded pre-commit errors by hour and HTTP status without user, key, input, output or workspace. It is best effort, excludes some early validation errors and can include synthetic activity. Keep it separate from the committed customer denominator. During storage loss only a status warning may remain. Provider health is observational. Test signed synthetic canaries separately only after authorization.
- Schedule `await ledger.retention.prune(maintenance_sessions, days=35)` daily under the cleanup role. Each transaction removes at most 1,000 old rows per auxiliary table. Repeat in bounded batches and alert on backlog. Allowed retention is 32–365 days. Preserve request tombstones, ledger events, archived signatures, staff history and external anchors.
- Follow [customer lifecycle](CUSTOMER_LIFECYCLE.md) for offboarding. Confirm authority and retention holds before a terminal action. Verify credential, invitation, key, membership and provider-binding removal, then confirm failed sign-in and workspace denial. Historical records including email remain. Legal erasure, backup expiry and revocation at the customer's provider require independent processes.
- On interrupted migration stop rollout and inspect committed objects and grants. Retry only a fully rolled-back migration. Quarantine a mixed state. On application rollback drain writers, keep new tables, disable the scheduler and return only to a compatible read-only service until controls are restored. Reverting to an older writer would bypass admission and leave unsigned gaps. Never drop the archive or replay table to resolve an error.
- The cold-copy rehearsal uses a stopped, disposable local PostgreSQL instance only. For a real incident freeze writes, record the last trusted head, restore an encrypted backup into isolation, restore role restrictions and key references, then compare anchors, tombstones, counts, chains, receipt proofs, account status and revocations against independent evidence. Reconcile missing post-backup work before reopening. Require dual approval for cutover. Hosted point-in-time recovery, RPO and RTO remain unmeasured.

## Evidence and decision

The [QA report](QA_REPORT.md) records the local runs. A burst of 24 distinct concurrent TLS admissions took 276 ms in one run. Four entered and 20 were limited. The account index lookup over 10,000 synthetic rows took 0.027 ms before cold backup and 0.058 ms after restore in one EXPLAIN ANALYZE sample. Neither measurement establishes a production latency percentile. See the 15 December QA entry for two gateway instances sharing one database, the cold restore rerun and limits of the exercise.

Remain **NO-GO** until all of the following are evidenced.

1. Independent review approves the stacked changes, grants, threat model, public intake protection and retention policy. Resolve all outstanding critical or high findings.
2. Hosting eligibility, deployment identity and separate authorization are established. Complete Phase 5A Gate B first. Obtain separate approval for later migrations and service deployment. Verify network isolation, TLS, secure cookies, staff MFA and customer denial on isolated infrastructure.
3. Establish independent pin distribution and immutable checkpoint custody. Prove rotation, backup recovery, rollback and incident notification under operational ownership.
4. Validate quota tuning, contention, replica behavior, sustained synthetic load, long-history queries, missed scans, reconciliation and upstream failure recovery against agreed targets. Verify accessibility manually and validate the complete hosted governance path under a separate authorization.
