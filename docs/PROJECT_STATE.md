# Phase 5D · Draft PR #13 recovered and extended

15 December 2026. Continued feature/production-hardening from c18167642f767fd7194adcd4096e50b6b1076ee7 on the accepted #12 parent. The second revision adds original receipt retrieval and a migration boundary, tighter role and budget checks, static credential isolation, dependency remediation and a two-instance load rehearsal. Review [readiness and migration requirements](PRODUCTION_READINESS.md) and [local evidence](QA_REPORT.md) together. The unpublished local migration 006 changed within the draft. No hosted migration was performed. Gate B remains pending and the isolated rehearsal correction is unchanged.

# Phase 5D · Local engineering review

14 December 2026. The draft stack continues from #12 at `545181224e193df607cab4aa64a7a014ef7afae7` on feature/production-hardening. No later Phase 5D branch was present at recovery. [Production readiness](PRODUCTION_READINESS.md) records the security findings, migration 006, admission and recovery controls. [QA evidence](QA_REPORT.md) covers local tests only.

The owner reports Phase 5A restricted database login activation complete. Do not repeat provisioning. Gate B hosted acceptance remains pending. Phases 5B, 5C and 5D remain local. Phase 4B HQ data and the Phase 4C preview are outside this change. FE-HOTSPOTS stays isolated on rehearsal. Automatic deployment is disabled for this branch. No merge, hosted migration, deployment, credential rotation or live inference is authorized by this checkpoint.

Earlier entries below describe historical revisions.

# Phase 5C · Operational monitoring and management · Local implementation

14 December 2026. Draft stack #9 → #10 → #11 → `feature/operational-monitoring`. PR #10 ends at `6d166ac4cc3128df34c8a19c7020505d10a7a04f`. The direct child and Phase 5C base is PR #11 at `ac8265c857b35e0dd5b8abc5ab0cd3b23e733b0c`. Both were unmerged drafts without formal GitHub reviews at inspection. Phase 5B is retained, including its local-only service guard.

The standalone staff console now provides platform and workspace monitoring, a searchable incident register, confirmed threshold scans, and attributed acknowledgment and resolution. The customer service supplies scoped aggregates. Independent receipt and chain checks run on the customer side. See [operations monitoring](OPERATIONS_MONITORING.md) for measurement definitions, migration 005, roles and hosted gates. The new staged staff build has 15 files. The previously prepared Phase 5A artifact is unchanged.

Phase 5A hosting eligibility and Phase 5B deployment remain deferred. There is no hosted Phase 5C endpoint. No infrastructure, credential or customer data changes were made.

Separate frontend defect FE-HOTSPOTS: React/Drei nested root teardown on landing-page scroll. The existing local rehearsal fix `f946821bfd311801630544bf46c3e51353bf031d` on `local/demo-readiness` keeps labels in the page React tree. Its two-file diff applies cleanly to this base. It remains separate and is not included in the operations stack.

# 15 December 2026 · Phase 5B Preview preparation

[Hosted activation gates, deployment isolation, custody and rollback](LIFECYCLE_PREVIEW.md) supersede earlier local-only and deferred-hosting instructions below. Phase 5A is hosted at 6711729 with synthetic write restrictions still pending. PR #11 incorporates that source through 108d444. The reported cb8d830 object was unavailable locally and on GitHub. The transport changes were reconstructed in 7bf02f7 (local build b2ac37d, identical Git tree). No new hosted service, migration, staff account or customer writes authorized by this document. No 5B hosted acceptance.

---

# Phase 5B · Customer lifecycle · Local review

The owner accepted Phase 5A Gate A at `6d166ac4cc3128df34c8a19c7020505d10a7a04f` and deferred Gate B. Phase 5B now stacks on `feature/internal-operations` in `feature/customer-lifecycle`. Keep both branches unmerged with automatic deployment disabled. No hosted acceptance, provisioning, billing or production changes.

The standalone staff application now manages customer onboarding, organizations, workspaces and access through a signed local customer service. See [workflow, role matrix and local reproduction](CUSTOMER_LIFECYCLE.md) and [local QA](QA_REPORT.md). The earlier instructions to pause Phase 5B are historical. Combined hosting requires separate review and authorization.

---

# Phase 5A · Gate A complete locally · 14 December 2026

Draft PR #10 on feature/internal-operations continues from 353e368ff911060d5d1738db23b0f34e0a069abd. The owner accepted Phase 4C and the initial local Phase 5A work. The standalone ASGI staff service and React build now replace the earlier combined staff routes. The customer Next application and customer API source match the Phase 4C corrective tree. No changes to the accepted hosted Preview or existing infrastructure.

[Staff security and enrollment](OPERATIONS_SECURITY.md) · [Gate B proposal](OPERATIONS_ACCEPTANCE.md) · [Local results](QA_REPORT.md#phase-5a-gate-a)

**Stop before Gate B.** The proposed private engineering use has no confirmed Hobby exemption. Resolve eligibility and obtain separate authorization before creating infrastructure, applying the staff schema, setting secrets or deploying. No staff identity has been provisioned outside disposable tests. Do not share raw activation codes. Keep PRs #9 and #10 draft and Phases 5B–5D paused. Earlier entries describe their original revisions.

---

# Phase 5A · Staff security foundation · 14 December 2026

Phase 4C engineering closure was accepted with its documented limitations, including event 29's execution-limit deviation. The accepted hosted Preview stays on `891467b911c44464753f5044ab2554b547dd3359`. PR #9 stays draft at the corrective commit `65dc7e60e6df68c652a48cf9fb2d4c19e06ba7ae`.

The new `feature/internal-operations` branch stacks directly on that commit and targets `feature/governance-activation`. Automatic deployment is disabled for both branches. The [staff architecture and runbook](OPERATIONS_SECURITY.md) covers private provisioning, separate PostgreSQL authorization state, mandatory MFA, recovery, session controls, administrative audit and required Preview settings. The [validation record](QA_REPORT.md#phase-5a-local-acceptance) describes the local boundary and remaining risks.

**Local acceptance passed. Hosted approval pending.** No hosted database, staff identities, configuration, credentials or deployments were created for Phase 5A. Only local fixtures were used. Before hosted acceptance, approve a dedicated isolated staff database, separate key, exact trusted staff origin and deployment. No customer support content access, lifecycle implementation, platform telemetry, billing, production promotion or merge is included. Phases 5B–5D remain paused.

---

# Phase 4C · Ready for closure review · 14 December 2026

[Draft PR #9](https://github.com/VEDAVIKASD/ControlPLANE/pull/9) continues on `feature/governance-activation`. The [accepted Preview](https://controlplane-mpbgklkes-tle-error.vercel.app/console) remains at `891467b911c44464753f5044ab2554b547dd3359`, engine 4c.3. This checkpoint supersedes earlier pending Gate B notes. See the [reconciliation](QA_REPORT.md#phase-4c-reconciliation--14-december-2026).

All five controlled decisions reconciled, including independent semantic CONTRADICTED at event 28. Five fresh Ed25519 receipts and five policy fingerprints verified. The 10 historic dispatches consumed 904 tokens. No further calls are authorized. Event 29 exceeded its authorized ceiling setting (128 vs 64, nine output tokens used). Event 31's ceiling remains unknown. Final-only cleanup is complete through revision 6. Its consent reset appended event 32, preserving the original 31. North and South remain isolated.

The branch fixes collapsed consent and evidence checkboxes and records the normalized Gemini generation ceiling for future single dispatches, even when withheld. Both changes passed offline regression. The accepted deployment still runs the prior UI and metadata behavior. Keep automatic deployment disabled, PR #9 draft and Phase 5 paused pending owner review. No production approval.

---

# Phase 4C · Gate A authentication correction · 13 December 2026

[Draft PR #9](https://github.com/VEDAVIKASD/ControlPLANE/pull/9) continues on `feature/governance-activation`. The [4c.3 candidate](https://controlplane-qmijoqo7c-tle-error.vercel.app/console) is deployment `dpl_A11XdXnBQiNZ7bJF8CASou9d8Cof` at `b3e0da842dab2634ebf5693f1d1be95fab21de0e`. Its Gate A startup checks passed. Both this candidate and the earlier 4c.1 Preview returned 503 for a bare anonymous audit request. The shared service authentication helper checked registry availability before checking for a credential.

Local validation passed 385 Python tests, five Node tests, both frontend builds and TypeScript. The correction has not been deployed. Anonymous requests now receive a generic 401 on protected routes that reach the helper. A presented bearer credential still requires a functioning registry. Workspace authorization, local development mode and receipt contracts are unchanged. See the [validation record](QA_REPORT.md#phase-4c--gate-a-authentication-correction).

**Review gate.** Keep automatic deployment disabled. A separately approved Preview is needed to confirm the corrected responses on Vercel. Keep Gate B paused. The prior seven-call budget is exhausted and live semantic CONTRADICTED remains outstanding. No merge, production change or Phase 5 work. Earlier checkpoints below describe their own revisions.

---

# Phase 4C · Final offline audit · 13 December 2026

[Draft PR #9](https://github.com/VEDAVIKASD/ControlPLANE/pull/9) remains on feature/governance-activation against feature/customer-console-ux. [Security findings, regression results and approval plan](QA_REPORT.md) supersede the earlier status below. Review started from `5da9472236423fb47ee48f43bf6b19c403cb326a`. Engine 4c.3 is offline only. The pinned Preview still runs `80889ee4874156314b7794f901e1db12956de75b`. No deployments, provider calls, credential changes or hosted data mutations in this audit.

The original benchmark improved from 335/340 to 340/340. Keep its five historical misses and original files. New tests cover scoring directives, bounded date/count/requirement comparisons, input minimization, consent replacement races, protected output, fail-closed routing and receipt consistency. Python 376 passed, Node 5 passed, both builds passed. Rerun Chromium, axe and PostgreSQL race checks where their binaries are installed.

**Stop for review.** The prior seven-call budget is exhausted. Live independent CONTRADICTED is mandatory and remains open. The old sealed-box count example below may now short-circuit locally. Use the [new validation plan](QA_REPORT.md#proposed-hosted-validation--approval-required) with a synthetic count written in words outside the typed grammar. A separate approval would cover an isolated candidate Preview, temporary access, evidence and consent setup, cleanup and at most ten external attempts. Production needs distributed quota enforcement, database trust and isolation checks, and independent security validation. No promotion, merge or Phase 5.

---

# Phase 4C · Hosted acceptance review · 13 December 2026

[Draft PR #9](https://github.com/VEDAVIKASD/ControlPLANE/pull/9) is awaiting review. Preview `dpl_6aAnrcQs3FpcQm8tduAnyDyDz1PQ` ran `80889ee4874156314b7794f901e1db12956de75b`. [QA evidence](QA_REPORT.md) covers Gate A and Gate B. Gate A passed. Gate B consumed all seven attempts. Semantic injection detection and supported output passed. The intended contradiction was withheld for review as UNVERIFIABLE. CONTRADICTED remains unproven. Three live signatures and the 18-event chain verified.

North is disconnected at Strict revision 7 with evaluator permissions off. South remained disconnected. No active keys or sessions remain. No more Gemini calls without separate approval. Keep Phase 5 paused and PR #9 draft.

## Offline follow-up · PR #9

The [offline investigation](QA_REPORT.md) verified event 17's archived signature and the QA-HOURS@2 digest. The actual withheld claim remains unavailable. First visitor time can differ from opening time. The hosted outcome remains unchanged.

Engine 4c.2 fixes a separate deterministic opening-time parsing gap for exact times, noon and matched weekday or weekend scopes. No deployment. All 325 Python tests passed, including 19 new synthetic checks. The existing 340-case suite retained five holdout misses. Dates, item counts and explicit conditions still need semantic judgment for the tested conflicts. The clock fix needs no live calls. A live semantic contradiction claim would require independent authorization, a new budget and evidence that reaches the output judge. The seven-attempt budget is exhausted.

## Historical preparation notes

# Phase 4C · Preview configuration · 13 December 2026

PR #9 remains draft. Git deployment is disabled for `feature/governance-activation`. The configuration is staged, with no deployment or live inference. The independent Phase 4B Preview retains its existing scope and startup behavior.

## Isolated environment

Neon project `weathered-meadow-29902981`, branch `br-dark-cherry-aqv8dvxq`, direct compute `ep-dry-meadow-aqe53e4h`. The application must use `controlplane_governance_activation` as `cp_governance_preview`. Migration 003 is installed. The read-only migration and append-only grants checks passed through Neon. No tenant data was seeded.

Vercel project `tle-error/controlplane` has eight overrides for Preview on this Git branch only.

| Variable | Binding |
| --- | --- |
| `CONTROLPLANE_DATABASE_URL` | Sensitive, explicit isolated runtime connection with `sslmode=verify-full` |
| `CONTROLPLANE_PROVIDER_ENCRYPTION_KEY` | Sensitive, dedicated Fernet key |
| `CONTROLPLANE_RECEIPT_SIGNING_KEY` | Sensitive, dedicated Ed25519 seed |
| `CONTROLPLANE_PLATFORM_ENABLED` | `1` |
| `CONTROLPLANE_PLATFORM_SHARED_INFERENCE` | `0` |
| `CONTROLPLANE_DEMO_FIXTURE` | `1` |
| `UPSTREAM_PROVIDER` | `google_gemini` |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |

The dedicated public signing key is `p7d1lgXKmkxFMRQDoPK7NINZmEoEb97BTDRNcCrvyk4=` (Base64). SHA-256 over its 32 raw bytes is `7e0b5e178807633b50a2e7cf56cd11d16bf642aba959123189f2f40dc84f6e8a`. This pin belongs only to Phase 4C. It does not assert continuity with any earlier identity.

Both Python services must complete the private startup preflight before accepting traffic. A future separately approved deployment must demonstrate the real client handshake, startup checks, and a matching hosted public key. Do not substitute a generic integration URL, disable certificate checks or remove the Git guard. See [QA evidence](QA_REPORT.md).

## Earlier Phase 4C local review · 13 December 2026

The accepted Phase 4B parent is PR #8, `feature/customer-console-ux` at `dfcc8d48668db35631bd54083e41f2fe1b56e0b0`. Its [pinned Preview](https://controlplane-28p5mgxr3-tle-error.vercel.app/console) and ControlPlane HQ remain unchanged. Earlier Phase 4B notes below are historical.

The stacked branch `feature/governance-activation` has application tree `4a70b63756ca5d120de4a18875f044a117ae38f4` at commit `177fd679595085589df7c1a9dc4dfd38b4051e70`. Subsequent documentation includes the frozen benchmark replays. [Implementation, migration review and screenshots](GOVERNANCE_ACTIVATION.md) · [Local results and limitations](QA_REPORT.md).

Workspace requests now use the existing hybrid engine, a mandatory local floor, explicit evaluation permissions, versioned owner evidence and a single release boundary. The default is Standard without evaluator permission. The initial implementation exercised migration 003 locally. The configuration checkpoint above supersedes that infrastructure status.

**Stop for owner review.** Git deployment is disabled for this branch. Separate approval is needed for deployment and any provider traffic. Verify the exact revision, host isolation, grants, customer sign-in, owner-only controls, withdrawal, intervention receipts and review isolation with disposable tenants. Leave production, the Phase 4B workspace and Phase 5 untouched.

---

# Phase 4B · Customer console review · 13 December 2026

The owner confirmed activation, sign-in and hosted acceptance of [Phase 4](https://controlplane-5913u585j-tle-error.vercel.app/console) on `feature/customer-console` at `3b6ce229df27a4a06199a18424106e4283ae8e35` (PR #7). The recovery notes below describe earlier checkpoints.

The stacked `feature/customer-console-ux` branch retains the twelve customer routes, legacy entry points and the existing backend. The tested application commit is `62c3c1e214023ade86d6db100870a1dfd63afd7a`. Later changes cover tests, screenshots and documentation. See the [visual comparison](CUSTOMER_CONSOLE.md#visual-comparison) and [local checks](QA_REPORT.md).

**Gate** — Local fixture checks passed. Phase 4B hosted acceptance remains open. No runtime dependencies, API changes, migrations or hosted credential changes are part of this work. Keep the Phase 4 deployment and owner workspace intact. Leave Phase 5 paused.

A future authenticated Preview requires a separately approved isolated database binding and the original provider encryption and receipt signing identities on the UX branch. Keep shared inference off. Do not transfer an existing scope on the strength of the Phase 4 approval. Confirm the deployment SHA, database identity, pinned public key and anonymous denial before running synthetic account checks. Use disposable workspaces for receipt, role and judgment tests. Do not run live inference.

---

# Phase 4 · Preview recovery in progress · 12 December 2026

The cd7851f Preview lacked an explicit branch database URL. Vercel logged a startup RuntimeError. The isolated database now has a dedicated runtime role, cp_console_preview. It can insert and select audit events without permission to update or delete them. The branch-specific Sensitive Preview URL targets controlplane_customer_console on br-noisy-waterfall-b8nak97d. Reuse the existing schema. No production or Phase 3 bindings changed.

Unconfigured Previews now return a static 503 before startup, regardless of demo mode. Customer error messages suppress backend details and offer retry. The judgment transaction locks the workspace before reading prior votes because the audit table is append-only for the runtime role. Keep hosted acceptance pending until the actual immutable deployment, signing identity, session and review checks are confirmed. Scope transfer requires explicit approval and restoration on failure as well as success. Keep Phase 5 paused.

# Phase 4 · Unified customer console · 12 December 2026

[Draft PR #7](https://github.com/VEDAVIKASD/ControlPLANE/pull/7) on feature/customer-console stacks on #6 at 28e2e09743deba63b5f2bb3306614de26bc22cf3. Tested application tree published at b60f6ab9da58ea2a461f94ab761a4cc6e32e94d0. [Architecture, parity, roles, evidence and owner configuration](CUSTOMER_CONSOLE.md) · [Regression report](QA_REPORT.md).

Private activation replaces the historical public registration instructions in DEVELOPER_ALPHA.md. Start at /activate, retain the recovery code privately, then use /login and /console. The Next.js workspace shell reuses FastAPI sessions, scoped keys, governance and ledger verification. Staff operations remain separate.

**Hosted acceptance deferred by owner.** [Application Preview](https://controlplane-mh11gj4z8-tle-error.vercel.app/console) built successfully. Backend preflight returned 500. The approved isolated Neon schema is installed, with no customer records. No Sensitive bindings were transferred. Keep the Phase 3B deployment pinned as historical evidence. Do not use its database or temporary grant procedure for this branch.

No live calls authorized. Retain 15 synthetic holdout misses, independent labeling, durable Preview key access, external receipt trust and production security and scale validation on the backlog. No production or merge approval.

# Phase 3B hosted review · 12 December 2026

[Draft PR #6](https://github.com/VEDAVIKASD/ControlPLANE/pull/6) · [Tested immutable Preview](https://controlplane-2nhdkzi4j-tle-error.vercel.app/developer) · [Evidence and exact configuration](QA_REPORT.md#hosted-results-on-b7632ff). Health verified b7632ffed1662baed3ab8204586d6cba27bc5eb1. The new authenticated Preview assessment route suppresses inference unconditionally. Live disclosure risk was blocked, a supported paraphrase passed and a contradiction was withheld for review. All 7 authorized calls consumed (5 judge, 2 generation). No further calls authorized.

Dedicated QA Neon branch br-blue-night-b8pfenc2, database controlplane_governance. All 16 chain links verified. Four new receipts matched Neon and rejected tampering. Cross-workspace isolation passed, all six temporary grants revoked. No production matches. The two temporary Vercel Sensitive scope changes were restored to feature/governance-intelligence. Only the pinned deployment above was tested with the original keys. Future builds need an approved way to bind those same keys. No rotation, merge or promotion. Stop for owner review. The 15 offline holdout misses remain open.

# Earlier Phase 3B offline checkpoint · 12 December 2026

Stacked branch feature/governance-reliability starts at PR #5 head 14966c36102aeb5a907213c1ad24225ee391ae69. Baseline 0dfd4889abe16e7618435d84aead2f570f2ec656 preserves the original engine. Implementation 607d7bd290ec7e991b5892e8b0c516f67499306a and tested follow-up 487abad3009ec23b6a8684fbab5c25b5315b582d add history checks, authority boundaries, atomic verification, source state, bounded mandatory routing, updated demo fixtures and audit metadata. No migration or key changes.

[Architecture and acceptance proposal](GOVERNANCE_RELIABILITY.md) · [Offline QA](QA_REPORT.md#phase-3b-offline-validation). Hold release. Fifteen reserved cases missed. Obtain independent labels and a fresh blind set before tuning on disclosed failures. The prior six calls are spent. No additional provider call, hosted acceptance, merge or production promotion occurred. Positive live input-risk detection remains open. Require approval and isolated infrastructure before the proposed seven-call maximum.

# Phase 3A · 12 December 2026

## Phase 3A hosted acceptance · draft PR #5

**Budget exhausted. Six of six external calls consumed.** The owner confirmed credential storage after the fix on `29b097eb56a48ef69df6a21b96e1f400ddea772d`. The [tested Preview](https://controlplane-qttavrwma-tle-error.vercel.app/developer) completed two workspace-owned Gemini Flash-Lite generations and four required semantic assessments. A synthetic sensitive input was blocked locally. A supported refund paraphrase passed. A conflicting refund claim was withheld and escalated. The release stays in review. See [QA_REPORT.md](QA_REPORT.md#hosted-acceptance-on-29b097e) for request IDs, exact metrics and verification results.

The isolated Neon database `controlplane_governance` on `br-autumn-shadow-b846y04h` matched all three events. Independent Ed25519 verification and hosted Governance South isolation checks passed. Three owner-approved test grants were revoked and each then returned 401. The owner account and saved credential remain in place.

Both live input assessments saw benign prompts. Harmful semantic input classification was exercised with a fixture, and the hosted sensitive input was stopped before external evaluation. A positive live semantic input-risk test needs separately approved budget. Timeout and malformed-assessment holds were verified locally. Keep private provisioning, synthetic public demos and customer-owned credentials. No further provider calls, production changes or merge are authorized by this run.

## Earlier Phase 3A implementation

Private provisioning and single-use activation shipped at `62661eecf9f0680d6efbf556a725a094a51219b4` after `442426d`. The developer console accepts dotted Gemini authorization keys through the existing manager-only encrypted credential endpoint.

Review branch `feature/governance-intelligence` starts from the accepted PR #4 head `be7b520f0499d1560385345dd346f2f35fe9f1e4`. Existing PRs remain separate. [Source audit and architecture](GOVERNANCE_INTELLIGENCE.md) · [QA and benchmark](QA_REPORT.md).

The opt-in gateway now records input risk, evidence-linked claim assessments and evaluator failures in the existing request commitment. The console, developer receipt and Gateway Demo read versioned findings. The public Preview offers eight recorded simulations. Branch-scoped configuration enables the isolated Preview backend. The isolated Neon database controlplane_governance has the existing ledger and developer schema. No historical migration or production action was performed.

Keep external evaluation off until customer data handling, provider eligibility and identities are authorized. The obsolete Phase 2 QA workspace has no active keys or invitations. Its single test member was reduced to viewer to prevent reissuance. Retire the old deployment through the owner before wider rollout. Stop for independent review.

# Developer Alpha checkpoint · 11 December 2026

PR #4 on feature/developer-platform is the active Phase 2 preview. Browser onboarding produced a real governed Gemini response and an independently verified Ed25519 receipt. The hosted request ID, tenant-isolation checks, signing public key and release limitations are recorded in [DEVELOPER_ALPHA.md](DEVELOPER_ALPHA.md).

## Historical Phase 1 recovery checkpoint

**Partially operational. Hold production promotion.** PR #2 is open in draft on fix/receipt-recovery. Its deployed head is 799823ed0e3e83291b0231f78b4d43be876b8212. Preview deployment dpl_3TUKVqMcEtzzStpTCCBQcnMqp9yS serves controlplane-gey684xk3-tle-error.vercel.app. Production was last observed on dpl_6rsLfJycaD4cEEg6ZFyQ3vrqhDMa at fc4bd3f. The local checkout began clean.

## What changed

The prior agent committed browser receipt grants and structured untrusted messages at 1342ae2. It subsequently added bounded provider transport, failure classification, deadlines and request-ID reservations at 799823e. The PR branch already had preview tenant credentials, provider/model settings and a database override. The existing controlplane_pr2 database on Neon branch br-weathered-lab-b8gpee5d contains audit_events, tenant_settings and request_reservations.

Local commits e5427fe and 27224b5 bind Vercel identity per request and test credential rotation, missing identity, deadline and cancellation. Local eb48067 fixes the mismatch between the console asset URLs and the build output. The corrected console build contains both files at the paths referenced by its HTML. Automatic approval review blocked the remote branch write. These fixes still need a hosted build.

## Release evidence and next actions

See QA_REPORT.md for measurements and SYSTEM_AUDIT.md for limitations. No paid inference request, new credential or infrastructure change was made in this verification pass. Seven-day key expiry and revocation do not apply. No explicit project, team or default AI Gateway budget was returned. Budget enforcement rejects subsequent requests after the threshold. The evidence does not establish a reservation against final cost for an admitted request.

1. Publish the local commits to the existing PR with explicit remote-write approval. Pin the preview model before the new deployment accepts traffic. The live catalog listed nvidia/nemotron-3.5-lightning-free with zero input and output prices and tool support. Recheck pricing and service availability at deployment time.
2. Confirm the new deployment revision, JavaScript/CSS MIME types, preview service origins and isolated database binding. Send one bounded live chat using runtime OIDC. Inspect the model response, provider identity, request ID, usage and timing. A credential failure before a POST has no inference latency.
3. Match that ID to a verified preview chain and check production for zero matches. Exercise the receipt after refresh, Back and unauthorized direct navigation. Use an authenticated console session to inspect the request and list. Complete responsive and keyboard checks.
4. If runtime authentication fails on the corrected deployment, use the authorized preview-only key only with its spending controls, restricted environment binding and revocation path verified. Review lint and the PostgreSQL contention check before marking PR #2 ready.
5. After recovery, implement authenticated workspace onboarding and tenant-scoped console sessions. Acceptance requires that two distinct tenants can inspect only their own governed requests and receipts.

## Canonical repository consolidation

This section supersedes the earlier PR #2 publication checkpoint. The destination is VEDAVIKASD/ControlPLANE, with main at fc4bd3f, and its PR #2 closed without merge. Historical source MohithChandra07/Control-Plane-AIC merged its PR #2 at 846ea6a. The recovery/consolidate-controlplane branch retains the original substantive commits and all three inspected local fixes. Keep the historical repository read-only. Verify the new branch's isolated bindings and exercise one complete hosted request before promoting or starting workspace onboarding.

Draft PR #3 was published to the canonical repository. Deployment dpl_FoZ9KGhpu4MMUKf7SM5Dvcu1UtTz and /healthz independently confirmed PR commit 224c184e689bcda393821f285f8694017414fbbd and the expected owner, repository and preview environment. Console JS and CSS returned the correct MIME types. The browser's bounded request 85c29dab-c2d8-4091-abea-6dfd15899e6f reached Vercel AI Gateway using invocation identity. The upstream returned HTTP 403 and the proxy returned 502. Neon recorded ERROR/provider_access in controlplane_pr2 (376.38 ms), with zero matching production rows. The unsigned receipt returned 403 and the unauthenticated console API returned 401. Successful inference, usage, an authorized receipt and operator inspection remain outstanding. The public model catalog lists zero token prices for the selected model. Team Gateway rules returned an empty list. Resolve the upstream access denial before promotion.

## PR #3 hosted recovery, 11 December 2026

Hold release. GitHub and the preview both contained af57f2b, one commit after afe5efe. The reported local object 203e52f was unavailable. The published changes cover request-scoped Gateway diagnostics, redaction and authenticated console status.

Preview c357839 reported the fixed Vercel Gateway model nvidia/nemotron-3.5-lightning-free. The live catalog listed zero input and output prices. One browser POST capped at 128 output tokens returned 502 after Gateway denied inference with 403. Neon recorded the payment_method hint, matching preview/project/audience claims and an authenticated credits GET returning 200. The team owner must resolve Gateway payment-method eligibility before testing successful output, usage and the submission browser's signed receipt. Billing configuration requires separate owner action.

Preview 44c0bf3 used the existing bearer digest lookup with a supplemental expiring reader scoped to demo-customer_support. The branch-specific sensitive setting CONTROLPLANE_PREVIEW_READERS_JSON holds digest-indexed entries with role, tenant and integer Unix expires_at. The verification grant was cleared from Vercel settings after testing. Immutable verification deployments enforce expiry at request time. See QA_REPORT.md for the hosted evidence.

## Gemini Developer API preview

The recovery branch supports direct Google Gemini Developer API inference through the native Interactions REST endpoint. The preview selects google_gemini. The provider selects a server-configured model, disables interaction storage, sends one synchronous request, and declares only application functions. The Vercel Gateway, Antigravity and OpenAI-compatible integrations remain selectable.

Configure the following under Vercel project controlplane, Settings → Environment Variables, target Preview, Git branch recovery/consolidate-controlplane. Google AI Studio must show the credential's project on the Free tier with billing disabled before the hosted test. Saving a key requires a fresh preview deployment to pick it up.

| Variable | Value |
| --- | --- |
| GEMINI_API_KEY | Owner-supplied Sensitive secret. Keep it on the server. |
| UPSTREAM_PROVIDER | google_gemini |
| GEMINI_MODEL | Defaults to gemini-3.5-flash-lite. Also accepts gemini-4-hydrogen. |
| GEMINI_API_VERSION | Defaults to v1beta. Also accepts v1. |
| GEMINI_THINKING_LEVEL | Flash-Lite defaults to minimal. Hydrogen defaults to low. Both support low, medium and high. Hydrogen also supports xhigh. |
| GEMINI_MAX_OUTPUT_TOKENS | Flash-Lite defaults to 1024 and Hydrogen to 256. The playground requests 1024. The provider applies the smaller of its configured ceiling and the requested max_tokens. |
| GEMINI_MAX_REQUEST_BYTES | Optional, defaults to 32768 serialized native request bytes. |
| GEMINI_TIMEOUT_SECONDS | Optional, defaults to 25. Maximum 35 within the gateway deadline. |

Use synthetic data for the free-tier test. The provider skips sampling controls and explicit caching. It never enables server-executed tools, including Search and Maps. For stateless function continuations, echo the governed assistant message including gemini_steps and send tool results with the matching tool_call_id. A schema request uses response_format.type=json_schema with json_schema.schema. Output remains subject to policy remediation.

Hold release until a Free-tier key is confirmed, the preview is redeployed, and a bounded success is matched to its Neon event, verified chain, authorized console and signed browser receipt after refresh. The earlier authorization findings apply to Vercel AI Gateway. Workspace onboarding, tenant key issuance and BYOP require separate post-recovery validation.
