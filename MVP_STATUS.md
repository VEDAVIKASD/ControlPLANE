# ControlPlane v1.0 MVP · hosted integration checkpoint · 23 December 2026

**Local integration passed. Hosted acceptance is blocked before first deployment.** No application deployments, live inference, merges or changes to accepted environments.

## Source and hosted state

All five PRs remain open drafts. Local branch `local/mvp-v1-rc` starts at #12. Code checkpoint `748ed1ed630086c5b973f18d71feedfc56451c0e` includes verified GitHub file deltas, not a merge of PR heads.

| Source | Evidence and scope |
|---|---|
| #9 65dc7e6 | Customer governance, evidence, receipts and UI corrections. Accepted customer Preview still serves 891467b. Five earlier controlled scenarios do not establish general accuracy. |
| #10 8d0fe1c | Permanent staff alias serves 6711729. QA alias serves 3524313. Both Ready and protected. Retirement logic from 3348f2d retained. The synthetic-only bootstrap, invite allowlist and QA database pin remain confined to that separate build. Never point this integrated staff package at QA. |
| #11 3926254 | Signed lifecycle receiver, exact origins, replay checks, terminal offboarding and restricted grants. Seven commits beyond the #12 fork at ac8265c. The new database is isolated from the accepted consoles. |
| #12 5451812 and #13 745a367 | Aggregate monitoring, incident history, admission and stored proofs. #13 lacked the later lifecycle transport and retirement changes. |
| Local 406f3bd and f946821 | Restored labeled simulation at /demo, local synthetic receipts and React-owned 3D marker labels. No new live data. |

## Integration evidence

- Added the aggregate module to the receiver package. Combined 005–006 grants with the stricter 004 offboarding guard. Receiver cannot read or write provider secrets. Monitoring now forwards the Preview OIDC identity and starts its read-only snapshot before database guard queries.
- Disposable PostgreSQL 17.12 with SCRAM and TLS plus local fixtures passed 70 focused cases covering staff, lifecycle, monitoring, incident handling, hardening, delivery and rehearsal. Customer, platform, activation and gateway suites passed 99 more. Six Node checks passed. Three production builds and TypeScript checks passed. Staged staff and receiver packages contain 15 and 13 files. No fresh hosted browser or provider tests.
- Read-only inventory showed one active QA admin, no restricted fixtures, four events and zero live QA sessions. Permanent staff had one active admin, five suspended test accounts, zero live sessions. Three suspended records still have factors. Preserve these records. QA-4C-North and South have no active keys or provider bindings. QA-4C-Final has two unrevoked inference keys and a provider binding, zero live sessions. Reconcile ownership before cleanup.


## Hosted checkpoint · draft PR [#14](https://github.com/VEDAVIKASD/ControlPLANE/pull/14)

- Local 7dd47bad61dc7d442e9b4f906c9665ba5ff95a2f and published d255d52f11cc277b6b8a8003dbf0aa950a19845f share tree 0aff7bb7dbea29c88a84c9fd41fe558ab639509f. The follow-up pins staff, receiver and customer preflight to local/mvp-v1-rc. The earlier #11 branch is rejected. Branch Git deployments are disabled. Existing customer 891467b9, staff 67117294 and QA 35243136 remained READY.
- On weathered-meadow-29902981 / br-dark-cherry-aqv8dvxq, created controlplane_lifecycle_qa (OID 98310). Applied ledger/schema.sql, 001–006 in order, terminal guard and both grant scripts in one guarded transaction. The initial transaction rolled back on a SELECT inside PL/pgSQL. Used PERFORM for the zero-row 006 dependency probe. Verified 20 tables, three views, exact trigger source hash and deferred enforcement. Only cp_lifecycle_owner, cp_lifecycle_preview and cp_lifecycle_web among cp_* can connect by ACL. All three remain NOLOGIN. Both runtime roles lack schema creation, ledger edits, proof edits and accepted database access. Receiver cannot read or update provider bindings. No staff migration. Runtime TLS and live logins await deployment.
- 34 local lifecycle, transport and monitoring tests passed. Preview suite rerun with an additional pin regression passed 18 tests (overlap). Staff build passed. Staged staff and receiver contain 15 and 13 files. Initial browser run caught an outdated UI origin. After correction, staff MFA, incident, lifecycle, recovery, audit and local role checks passed. Customer browser checks passed in both themes. Local synthetic desktop/mobile navigation, ALLOW, BLOCK, MODIFY, ESCALATE, containment and receipt reload passed. No hosted synthetic workspace seeded.
- QA-4C-Final in controlplane_governance_activation, 56efa5c5-1fe1-4f83-b055-ad00e031d1fa. Event 32 on Dec 14 withdrew all three evaluator consents at revision 6. Request 33 followed on Dec 15. Four inference keys include two revoked and two unrevoked. Provider binding present, zero live sessions. No removal event establishes full cleanup. Temporary ownership of residual resources is uncertain. No changes.

## Remaining hosted steps

1. cp-lifecycle and cp-mvp-web are empty, Git-disconnected, protected for all deployments and have zero environment entries. Separate web hosting avoids inherited GEMINI_API_KEY. [Vercel first deployment rules](https://vercel.com/docs/deployments/environments) force Production even for Preview. Obtain explicit approval for one protected static unavailable page per new project, no secrets or app code. Verify subsequent inert Preview classifications and aliases before secrets. Never change existing placeholders.
2. Use only local/mvp-v1-rc Preview settings. Verify protected cp-lifecycle-git-local-mvp-v1-rc-tle-error.vercel.app and cp-ops-git-local-mvp-v1-rc-tle-error.vercel.app with HTTPS. Apply docs/LIFECYCLE_PREVIEW.md transport controls using these revised pins and cp-mvp-web instead of controlplane. Require original permanent staff MFA material privately re-entered and pin checked before staff startup. No operator access. Configure new runtime logins only when safe handoff is ready. Use dedicated signing and encryption material, verify-full and Preview-only trusted source from cp-ops. No provider keys, shared inference or billing.
3. Verify signed hosted communication, OIDC denial, replay rejection, runtime privileges and TLS. Exercise admin-only synthetic activation, isolation, policy, review, proofs, monitoring, suspension, reactivation, offboarding and cleanup. Keep restricted roles disabled and label any synthetic data.
