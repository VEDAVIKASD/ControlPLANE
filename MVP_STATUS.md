# ControlPlane v1.0 MVP · local review · 23 December 2026

**Local integration passed. Hosted integration is pending.** This summary supersedes historical rollout instructions for this candidate. No deployment, hosted write, merge or inference occurred during consolidation.

## Source and hosted state

All five PRs remain open drafts. Local branch `local/mvp-v1-rc` starts at #12. Code checkpoint `748ed1ed630086c5b973f18d71feedfc56451c0e` includes verified GitHub file deltas, not a merge of PR heads.

| Source | Evidence and scope |
|---|---|
| #9 65dc7e6 | Customer governance, evidence, receipts and UI corrections. Accepted customer Preview still serves 891467b. Five earlier controlled scenarios do not establish general accuracy. |
| #10 8d0fe1c | Permanent staff alias serves 6711729. QA alias serves 3524313. Both Ready and protected. Retirement logic from 3348f2d retained. The synthetic-only bootstrap, invite allowlist and QA database pin remain confined to that separate build. Never point this integrated staff package at QA. |
| #11 3926254 | Signed lifecycle receiver, exact origins, replay checks, terminal offboarding and restricted grants. Seven commits beyond the #12 fork at ac8265c. No hosted lifecycle database or receiver found. |
| #12 5451812 and #13 745a367 | Aggregate monitoring, incident history, admission and stored proofs. #13 lacked the later lifecycle transport and retirement changes. |
| Local 406f3bd and f946821 | Restored labeled simulation at /demo, local synthetic receipts and React-owned 3D marker labels. No new live data. |

## Integration evidence

- Added the aggregate module to the receiver package. Combined 005–006 grants with the stricter 004 offboarding guard. Receiver cannot read or write provider secrets. Monitoring now forwards the Preview OIDC identity and starts its read-only snapshot before database guard queries.
- Disposable PostgreSQL 17.12 with SCRAM and TLS plus local fixtures passed 70 focused cases covering staff, lifecycle, monitoring, incident handling, hardening, delivery and rehearsal. Customer, platform, activation and gateway suites passed 99 more. Six Node checks passed. Three production builds and TypeScript checks passed. Staged staff and receiver packages contain 15 and 13 files. No fresh hosted browser or provider tests.
- Read-only inventory showed one active QA admin, no restricted fixtures, four events and zero live QA sessions. Permanent staff had one active admin, five suspended test accounts, zero live sessions. Three suspended records still have factors. Preserve these records. QA-4C-North and South have no active keys or provider bindings. QA-4C-Final has two unrevoked inference keys and a provider binding, zero live sessions. Reconcile ownership before cleanup.

## Smallest hosted gate after review

1. Publish only the reviewed tree with automatic builds disabled. Reconcile the exact feature/customer-lifecycle origin and ref pins before deployment. Do not overwrite #11. Confirm free capacity and protected Preview classification before provisioning. No first-deploy Production default.
2. Resolve inherited customer Preview settings first. GEMINI_API_KEY exists at Preview scope and fails the lifecycle guard even when empty. Isolate the candidate from that variable and check shared inference is 0, demo seeding is off and service bindings stay within Preview. Preserve accepted aliases and secrets. Confirm staff MFA key custody and pin before binding the existing restricted staff runtime. Never copy the operator credential.
3. On a new empty controlplane_lifecycle_qa database only, install ledger/schema.sql and 001–006 as cp_lifecycle_owner, then lifecycle_service/offboarding.sql, grants.sql and web_grants.sql. Verify denied cross-database access, append-only audit, immutable proofs and the terminal guard. Keep customer and staff roles separate.
4. Stage cp-lifecycle, customer and cp-ops Previews in that order. Verify Vercel trusted source from staff Preview only, signed requests and rejection of missing identity/replays. Verify synthetic activation, customer isolation, suspension and restoration, dashboard totals, incident audit and receipt retrieval. Require the six existing QA write denials before issuing restricted staff access. Use synthetic data only. No production alias changes.
