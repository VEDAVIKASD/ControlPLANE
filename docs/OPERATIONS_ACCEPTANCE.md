# 15 December 2026 · Phase 5B Preview preparation

[Hosted activation gates, deployment isolation, custody and rollback](LIFECYCLE_PREVIEW.md) supersede earlier local-only and deferred-hosting instructions below. Phase 5A is hosted at 6711729 with synthetic write restrictions still pending. PR #11 incorporates that source through 108d444. The reported cb8d830 object was unavailable locally and on GitHub. The transport changes were reconstructed in 7bf02f7 (local build b2ac37d, identical Git tree). No new hosted service, migration, staff account or customer writes authorized by this document. No 5B hosted acceptance.

---

# Acceptance status · Phase 5B local only

Phase 5A Gate A is accepted. **Gate B is deferred by owner decision.** The hosted proposal below is preserved for the original Phase 5A commit. It does not authorize provisioning or deployment and does not describe the expanded Phase 5B package. Use [Phase 5B local reproduction](CUSTOMER_LIFECYCLE.md) for the disposable lab. Any combined hosted procedure requires new review.

---

# Operations acceptance · Gate A evidence and Gate B proposal

14 December 2026. Gate A covers local engineering only. This document does not authorize deployment, administrative provisioning or configuration changes.

## Local reproduction

Use Python 3.12, a current Node runtime, the project development dependencies, Playwright, Pillow and zxing-cpp. Set CHROMIUM and AXE_JS to trusted local browser and axe-core paths. Build in a clean environment without secrets. Use a non-root account with PostgreSQL tools and OpenSSL. PG_BIN points at the directory containing initdb and pg_ctl. The test wrapper generates ephemeral credentials and a CA with a loopback-only server certificate, starts a new SCRAM cluster, runs the supplied command and removes the cluster. Never point tests at a hosted database.

```sh
(cd staff && npm ci --ignore-scripts && npm run build && npm audit)
python staff/stage.py build/cp-ops
bash tests/ops-postgres.sh python -m pytest -q
PYTHONPATH=. bash tests/ops-postgres.sh python tests/browser/operations.py
node --test showcase/lib/receipt-access.test.mjs showcase/customer/verification.test.mjs
(cd console/frontend && npm run build)
(cd showcase && npm run build && npm run typecheck)
python -m bench.reliability.run
```

Use a fresh staging directory each time. Run the existing customer browser regression with the production showcase build listening on 127.0.0.1 port 3145 and PYTHONPATH=. The staff browser needs no Next process. The artifact smoke test supports OPS_TEST_PYTHON pointing at a clean interpreter with staff/requirements.txt and the HTTP test client installed. For local tests only, replace target constants in memory with disposable names, loopback and the lab CA. No production certificate bypass, customer configuration or hosted credentials required.

## Eligibility decision before any hosted work

The prior assessment found TLE Error on Hobby. [Vercel Terms §4](https://vercel.com/legal/terms) limits this plan to personal or non-commercial use. A [Vercel staff response on SaaS prototypes](https://community.vercel.com/t/is-hobby-plan-suitable-for-a-saas-prototype/7205) distinguishes experimentation from intent to charge. The proposed evaluation has no real customers, customer data or payments, but it validates staff infrastructure for a sales-led product with commercial intent. No clear exemption for this particular use was established. Obtain written Vercel confirmation or review another eligible arrangement before proceeding. No upgrade, billing change, support submission or assumption of permission. Review the terms on content handling as well. Use synthetic QA accounts and disposable test-only factors before any personal enrollment.

## Proposed Gate B sequence

1. Recheck approval, plan eligibility, quotas and exact reviewed SHA on draft PR #10. Preserve the Phase 4C project deployment, permissions, existing keys and all historical records. Stop on any mismatch.
2. Use existing Neon project controlplane-phase4c-preview (weathered-meadow-29902981), branch preview/feature/governance-activation (br-dark-cherry-aqv8dvxq), PostgreSQL 18, direct host ep-dry-meadow-aqe53e4h.c-8.us-east-1.aws.neon.tech on port 5432. Reuse compute only. No cloned branches. Shared account administrators remain trusted. This is a Preview boundary.
3. Create cp_ops_owner as NOLOGIN. Create cp_ops_preview and cp_ops_operator as restricted SQL login roles with unique random passwords. No admin memberships, CREATEDB, CREATEROLE, superuser, replication, BYPASSRLS or grant options. Avoid the default elevated Neon role creation flow. Do not print or persist passwords in SQL histories. Use an approved secret-safe administrative connection. Create a new empty database controlplane_internal_operations owned by cp_ops_owner. Revoke PUBLIC database access before allowing logins. Verify the operator and runtime lack CONNECT on controlplane_governance_activation. Do not change existing databases.
4. In the new database only, revoke PUBLIC CREATE on the public schema. Apply [schema.sql](../console/ops/schema.sql) once as cp_ops_owner. Restrict privileges as below. The runtime has no schema creation, database TEMP, table ownership or audit mutation permissions. The separate operator stays outside the deployment.

```sql
REVOKE ALL ON DATABASE controlplane_internal_operations FROM PUBLIC;
GRANT CONNECT ON DATABASE controlplane_internal_operations TO cp_ops_preview, cp_ops_operator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA ops TO cp_ops_preview, cp_ops_operator;
GRANT SELECT, INSERT, UPDATE ON ops.staff TO cp_ops_preview, cp_ops_operator;
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.sessions, ops.throttle TO cp_ops_preview;
GRANT SELECT, DELETE ON ops.sessions TO cp_ops_operator;
GRANT SELECT, INSERT ON ops.audit TO cp_ops_preview, cp_ops_operator;
```

5. Verify the stored grants, trigger definition, database and role identity, restricted-role denial in both directions and CA/hostname validation over the direct endpoint. Access to the empty default database through existing PUBLIC grants may persist. Stop if any protected data is reachable.
6. Create only the dedicated cp-ops Vercel project in TLE Error with Vercel Authentication, automatic deployment disabled, no inherited shared variables or storage integrations. No repository-wide import or initial production build. Confirm the exact branch alias and branch-scoped secret support before loading any secrets. Use the following four values on **Preview, feature/internal-operations only**. All angle-bracketed fields are placeholders.

| Setting | Value |
|---|---|
| OPS_ORIGIN | https://cp-ops-git-feature-internal-operations-tle-error.vercel.app |
| OPS_DATABASE_URL | postgresql://cp_ops_preview:&lt;URL-encoded-password&gt;@ep-dry-meadow-aqe53e4h.c-8.us-east-1.aws.neon.tech:5432/controlplane_internal_operations |
| OPS_MFA_KEY | &lt;fresh URL-safe base64 encoding of 32 random bytes&gt; |
| OPS_MFA_KEY_SHA256 | &lt;lowercase SHA-256 hex of the decoded bytes&gt; |

Store DSN and key as Sensitive. Protect the pin independently in change review. Only the private operator may use OPS_OPERATOR_URL with the same host, port and database and its separate cp_ops_operator identity. Never provide the operator URL to Vercel. No URL query parameters. No other application secrets. Use Vercel-provided system variables for target, Git ref and commit.

7. From a clean reviewed checkout rebuild, stage and hash the 12 files. Use an explicit Preview file deployment of that directory with the canonical repository, commitRef feature/internal-operations, exact commitSha and clean source metadata. Use the FastAPI preset, no customer project bindings, no public fallback and no paid machine. Verify the assigned alias, effective environment metadata, source attribution, original Host, Origin and body length through the actual proxy. Stop if the host, Git metadata or Preview protection differs. Do not adopt forwarded host headers or broaden accepted origins.
8. Verify /api/ops-health, strict TLS, untrusted host/Origin rejection, anonymous and customer credential denial, absence of customer and gateway routes, no cache, CSP, cookie attributes and prevented framing. Only after these checks, verify the real administrator's identity and deliver the [digest-only workflow](OPERATIONS_SECURITY.md). Use separate synthetic accounts for recovery, role, replay, concurrency, expiry and revocation tests. Verify the audit chain, compare its head with an independent checkpoint, clean up temporary sessions and suspend temporary staff. Leave the approved administrator intact.
9. Reconcile the resulting deployment, logs, grants and evidence without private payloads. No customer provisioning, provider calls, production promotion or merge. Budget target under an eligible included plan is one new Vercel project, one Preview build, one database, three roles, no extra Neon project or branch and zero paid usage. Recheck limits first. Stop before any billable action.
