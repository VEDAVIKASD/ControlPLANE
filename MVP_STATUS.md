# ControlPlane v1.0 MVP · hosted integration checkpoint · 24 December 2026

**Protected Previews deployed. Authenticated acceptance is pending.** Only inert static placeholders reached Production. No live inference or merges.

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
- On weathered-meadow-29902981 / br-dark-cherry-aqv8dvxq, created controlplane_lifecycle_qa (OID 98310). Applied ledger/schema.sql, 001–006 in order, terminal guard and both grant scripts in one guarded transaction. The initial transaction rolled back on a SELECT inside PL/pgSQL. Used PERFORM for the zero-row 006 dependency probe. Verified 20 tables, three views, exact trigger source hash and deferred enforcement. Only cp_lifecycle_owner, cp_lifecycle_preview and cp_lifecycle_web among cp_* can connect by ACL. Owner remains NOLOGIN. Both restricted runtimes are activated. Both runtime roles lack schema creation, ledger edits, proof edits and accepted database access. Receiver cannot read or update provider bindings. No staff migration. Receiver authentication and live lifecycle checks remain pending.
- 34 local lifecycle, transport and monitoring tests passed. Preview suite rerun with an additional pin regression passed 18 tests (overlap). Staff build passed. Staged staff and receiver contain 15 and 13 files. Initial browser run caught an outdated UI origin. After correction, staff MFA, incident, lifecycle, recovery, audit and local role checks passed. Customer browser checks passed in both themes. Local synthetic desktop/mobile navigation, ALLOW, BLOCK, MODIFY, ESCALATE, containment and receipt reload passed. No hosted synthetic workspace seeded.
- QA-4C-Final in controlplane_governance_activation, 56efa5c5-1fe1-4f83-b055-ad00e031d1fa. Event 32 on Dec 14 withdrew all three evaluator consents at revision 6. Request 33 followed on Dec 15. Four inference keys include two revoked and two unrevoked. Provider binding present, zero live sessions. No removal event establishes full cleanup. Temporary ownership of residual resources is uncertain. No changes.


## Integrated Preview verification

- Customer 5026db69dec0c51c6d0861a97eeecadb633f03f9 on cp-mvp-web. Health confirmed Preview, signed-out console redirected to login and /demo showed labeled illustrative records for all four decisions. Shared inference disabled. No inherited Gemini key.
- Receiver 2833bcd1542dc584fd0e84aaf135f10d2c7fae5d on cp-lifecycle. Vercel READY. Trusted source limited to cp-ops Preview → receiver Preview. Direct file uploads omitted VERCEL_BRANCH_URL. Both services now check project ID, exact configured origin and branch, reject mismatched generated domains and enforce the exact request host.
- Staff 808eff48c0c9dc41766fa59e9439c3ee77c67f86 on qa/staff-retirement, deployment dpl_6twEaJoSyNYUQ2eBnjZxKAVKuunx. /api/ops-health returned ready with matching SHA. QA OID 65542 and existing MFA configuration retained. Only the enrolled synthetic administrator is allowed. Permanent staff alias unchanged. 53 local tests passed.
- QA-1224 closed after one recovery. Owner verified independently by GitHub account ID and challenge in PR #14 comment 8028864366. One-time exception for the isolated QA administrator only. No second reviewer participated. Permanent recovery policy unchanged. Operator returned to NOLOGIN with password cleared. Verified enrollment at revision 6, consumed ticket and one live session.
- The 11-event staff audit chain verified through two unavailable monitoring results. Vercel selected the receiver factory instead of the ASGI instance. Renamed the import and verified the deployed receiver Preview dpl_CAzXnMsMrCECk89ZYAZooY4JLmjj. All 21 Preview tests passed. Hosted role and terminal trigger checks passed with 889 effective privilege comparisons and zero mismatches.
- Pending authenticated retest of signed monitoring and customer directory, then synthetic provisioning, activation, isolation, lifecycle, governance, receipts and cleanup. The hosted demo remains illustrative.
