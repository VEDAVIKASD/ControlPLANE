# Phase 5D update

See [production readiness](PRODUCTION_READINESS.md) for the bounded incident register, local scheduled scans, global pre-commit failure counter, configurable monitoring window, retention and independent archive verification. The Phase 5C descriptions below are historical.

# Phase 5C · Local operations monitoring

Base: draft #11 at `ac8265c857b35e0dd5b8abc5ab0cd3b23e733b0c`. The staff application still runs independently. See [customer lifecycle](CUSTOMER_LIFECYCLE.md) for private service setup. The Phase 5A artifact and its hosted prerequisites remain separate.

## Operator workflow

1. Complete staff sign-in and MFA. **Overview** shows the current portfolio, service responses, unresolved and recent incidents, daily activity, decisions, control failures, usage and latency. Refresh reads a new snapshot. A five-minute-old snapshot is stale. A failed customer read leaves staff access and incident history usable.
2. **Customers** supports owner email, organization or workspace name and organization or workspace ID. Select a customer and a workspace. Setup state and suspension follow the controlling owner. See key counts, presence of a stored integration, last activity, governance and the last ten lifecycle actions associated with that workspace. No provider connection is made.
3. **Incidents** supports filtering and inspecting attributed history. Security administrators can open an incident, acknowledge it and then resolve it with a recovery or false-alarm reason. Every transition requires confirmation and an approval reference. Refresh after a conflict and inspect the history before retrying.
4. **Evaluate thresholds** runs an explicit, confirmed platform scan. It requires a fresh snapshot. There is no scheduled poll, external paging, automatic remediation or auto-resolution.

| Capability | Viewer | Support | Provisioning admin | Security admin |
|---|---|---|---|---|
| Platform snapshot and incident history | Yes | Yes | Yes | Yes |
| Customer directory and scoped metrics | No | Yes | Yes | Yes |
| Incident changes and threshold scans | No | No | No | Yes |

## Trust boundaries and contract

The browser uses the existing exact-origin, CSRF-protected staff API. Customer sessions and API keys have no authority. The staff backend obtains actor and role from its session, records intent, releases the staff transaction lock for remote reads and rechecks session and role before disclosure or mutation.

- POST `/api/ops/monitor` accepts only `overview` without selectors or `workspace_metrics` with both account and workspace UUIDs. The private customer service validates ownership through the organization. Wrong pairs return a conflict. Empty or inaccessible scopes never fall back to global data.
- The private service reuses the Phase 5B audience, Ed25519 command signature, expiring nonce, TLS verification and role checks. Each read runs in a read-only repeatable-read transaction after nonce consumption. Snapshot parsing forbids extra fields, mismatched scope and timestamps outside 60 seconds. No customer service is mounted in the staff deployment.
- GET `/api/ops/incidents` reads the incident register. POST `/api/ops/incidents/change` and `/api/ops/incidents/scan` append to the existing hash-chained staff audit under its transaction lock. Revision and state must match. History holds staff UUIDs, service, severity, rule, measured count, time, fixed reasons and references. Free-text customer payloads are excluded.
- One active manual incident per service and one per detection rule. A resolved threshold incident stays suppressed on identical consecutive breaches. A changed count or a clear scan followed by recurrence can reopen a new incident. Audit replay currently reads all incident transitions. Load-test and paginate before high-volume operation.

## Reading the measurements

- Current owner counts are distinct organization owners. Pending setup and recovery are grouped as onboarding. Key counts describe revocation state. Stored credentials do not establish external availability.
- Activity includes committed customer requests from today and the previous six UTC dates. Synthetic and demo playground sources, claim rows and review rows are excluded. Interventions are MODIFY, BLOCK and ESCALATE divided by total recorded requests. Errors count ERROR decisions. Unknown decisions suppress aggregate success and intervention rates. Uncommitted requests and pre-ledger HTTP failures are outside this denominator.
- Pending reviews cover all outstanding request-level escalations. Only a matching same-workspace request-level review with a boolean decision closes one. Assessment findings and failed control stages are distinct from failed HTTP dispatches.
- Usage totals become unavailable if any included row lacks the corresponding measurement. Generation and evaluator dispatches, failed attempts and tokens remain separate. Provider availability is observational. Timeouts, throttle codes and provider errors come from recorded error classifications. The gateway probe tests liveness only.
- Discrete latency percentiles require 2, 20 and 100 samples for P50, P95 and P99. Handler, generation with dispatch, and governance use their own samples. Governance sums recorded input, retrieval, output and deterministic durations when all four exist. This excludes persistence and unmeasured work.
- Receipt readiness comes from recorded stage status. Global hash linkage checks predecessor continuity from genesis and hash format. Independent checks are optional and shown separately. The customer-side Python function `ledger.integrity.check(sessions, pinned_public_key, captured_receipts)` takes a dedicated async session factory, independently pinned Ed25519 public key and 1–100 captured receipt objects. It rehashes the complete visible ledger (1–10,000 rows), verifies signatures and compares exact signed claims with committed requests. Only check time, counts and chain outcome persist. No private key, sample, request identifier or hash is exported to staff. Results cover only the checked snapshot and supplied samples. Detecting tail truncation requires an external checkpoint.

## Local migration and configuration

Apply `ledger/migrations/005_operations_metrics.sql` once after the existing customer schema and migrations 001–004 in the disposable customer database. The owner creates three security-barrier views and one results table. Grant the private lifecycle role SELECT on `cp_workspace_status`, `cp_request_metrics`, `cp_ledger_health` and `cp_integrity_checks` only in addition to the existing lifecycle grants. Keep the verifier separate on the customer side with SELECT on audit_events and column-level INSERT on cp_integrity_checks(events, valid_chain, samples, matched). No UPDATE or DELETE. The staff role has no customer database connection. No staff migration is needed.

The existing local service identity, CA and port are unchanged. Optional `OPS_GATEWAY_PORT` probes HTTPS on 127.0.0.1 using `OPS_LIFECYCLE_CA` without redirects or proxy inheritance. A missing probe is unavailable. Thresholds accept integers 1–1,000,000.

| Setting | Default |
|---|---:|
| OPS_THRESHOLD_ERRORS | 5 |
| OPS_THRESHOLD_TIMEOUTS | 3 |
| OPS_THRESHOLD_LIMITED | 5 |
| OPS_THRESHOLD_EVAL_FAILED | 3 |
| OPS_THRESHOLD_ENFORCEMENT_FAILED | 1 |
| OPS_THRESHOLD_UNSIGNED | 1 |

Broken links and integrity check failures within the last five minutes trigger critical incidents. Missing measurements are not evidence of health.

## Reproduction and hosted gates

Use the existing lab dependencies and a disposable local PostgreSQL installation. Run from the repository root with PG_BIN, PYTHONPATH, CHROMIUM and AXE_JS configured as in the lifecycle lab.

```sh
(cd staff && npm run build)
bash tests/ops-postgres.sh python -m pytest -q
node --test showcase/lib/receipt-access.test.mjs showcase/customer/verification.test.mjs
# With the local Next production server on 127.0.0.1 port 3145
LIFECYCLE_BROWSER=1 bash tests/ops-postgres.sh python tests/browser/operations.py
python tests/browser/customer.py
```

Hosted use remains blocked. Resolve hosting eligibility and obtain separate approval for Phase 5A and 5B first. Review private service transport, isolated grants, actual origins, key custody, independent verification inputs, retention, query plans and scan cadence before any hosted migration. The loopback factory rejects hosted configuration. No new hosted variables, databases or jobs were created.
