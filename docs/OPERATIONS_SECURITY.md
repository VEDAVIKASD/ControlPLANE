# 15 December 2026 · Phase 5B Preview preparation

[Hosted activation gates, deployment isolation, custody and rollback](LIFECYCLE_PREVIEW.md) supersede earlier local-only and deferred-hosting instructions below. Phase 5A is hosted at 6711729 with synthetic write restrictions still pending. PR #11 incorporates that source through 108d444. The reported cb8d830 object was unavailable locally and on GitHub. The transport changes were reconstructed in 7bf02f7 (local build b2ac37d, identical Git tree). No new hosted service, migration, staff account or customer writes authorized by this document. No 5B hosted acceptance.

---

# Phase 5B · Local customer access boundary

The [customer lifecycle contract and role matrix](CUSTOMER_LIFECYCLE.md) supersede the future-design section and limited-role equivalence below on this branch. Staff security administration remains restricted to security admins. Support has directory read access. Provisioning admins can additionally create customers, organizations and workspaces. Viewers have no customer access. The authenticated staff API checks each requested action before signing and the separate customer service verifies it independently. The 14-file package contains the contract and client but no customer service implementation. No operator secret or customer database connection belongs in the staff environment.

Phase 5A Gate B is deferred. The historical 12-file manifest and four hosted settings below apply only to Phase 5A. Do not deploy this branch using that procedure.

---

# Internal operations · Phase 5A Gate A

## Deployment boundary

The staff service has its own ASGI entrypoint, lifespan, PostgreSQL client, authentication router and static React build. The customer service has no operations routes. The customer Next application has no staff page. Both customer surfaces match the Phase 4C corrective tree. The staff build imports the customer theme CSS at build time. It imports no customer application or authentication logic.

The deployment is a clean output directory created by [staff/stage.py](../staff/stage.py). The 12-file allowlist contains the entrypoint, pinned direct Python dependencies, Vercel configuration, package markers, four staff modules, one HTML file and one bundled CSS and JS file each. Never upload the repository root, the build tools, the private operator or the migration. Runtime dependencies do not include the gateway, SQLAlchemy, dotenv, AI SDKs or customer backends. No service bindings are required.

The host serves /ops, two compiled assets, /api/ops-health (readiness and source revision), and registered /api/ops operations. Other paths return 404 on the trusted host. FastAPI documentation, redirects and fallback page routing are disabled. A dedicated origin, no third-party scripts, no-store responses, CSP, anti-framing and no-referrer headers keep enrollment on the staff host. Use Vercel Authentication for the staff Preview as an outer gate. Do not change protection on the customer project.

## Approved identity model

| Principal | Access |
|---|---|
| Anonymous staff visitor on the trusted host | Sign-in, submit an operator-approved activation or recovery ticket, finish MFA |
| Operations viewer, Support, Provisioning admin | Own overview, own session list and revocation, logout |
| Security admin | Member controls plus staff directory, invitations, role changes, suspension, return to pending, session invalidation and administrative audit |
| Private operator | First administrator bootstrap and identity-verified recovery from a separate private environment |

The three limited roles remain intentionally equivalent for now. Staff membership conveys no customer privileges. Privileged changes require a structured reason, approval reference and explicit confirmation. Self-management of privileged staff access is forbidden. Role changes require active targets. Suspension and role changes invalidate the target's sessions. Restoring a suspended identity returns it to pending for verified recovery.

## Startup and PostgreSQL

[Runtime checks](../console/ops/preflight.py) pin the intended Gate B host, port, database, operator, owner, restricted runtime role and browser origin. A Vercel runtime must be a Preview on feature/internal-operations with a full Git SHA. The operator URL, customer settings, supported inference credential prefixes and browser build variables fail runtime configuration. Review the environment inventory before deployment as variable names alone cannot prove secret provenance. Generate an independent high-entropy Fernet key in the approved secret channel. OPS_MFA_KEY_SHA256 is lowercase SHA-256 hex over the 32 decoded key bytes. A mismatched pin stops startup. A pin cannot prove a key has never been used elsewhere.

The connection uses explicit parsed fields and a certifi CA bundle, hostname verification, mandatory certificate verification and TLS 1.2 or newer. No DSN query options or fragments are allowed. Runtime preflight uses a read-only transaction. It checks database and session identity, NOLOGIN owner, role memberships, elevated flags, database and schema privileges, customer database exclusion, table owners, column shapes, primary keys, direct grants, column grants, public access and the immutable audit trigger and function body. The service runs the same preflight before serving a request if a serverless adapter omits lifespan. Configuration is rechecked on each request. Database catalog checks occur at cold start. Recheck after a privilege change.

## Private activation and recovery

1. The verified owner opens the approved /ops origin in a private browser, selects **Use activation or recovery code**, then **Generate private activation**. Web Crypto generates 256 random bits, encoded as a 43-character base64url code. Only the SHA-256 digest of that code is displayed for handoff. Generation sends no request. Keep this tab open. Use **Copy digest** and share only that digest with the verified operator. The code stays in memory until redemption or clearing. A reload discards it.
2. Verify the requester, email, action and digest over the approved authenticated channel. A digest is not proof of identity. Record an approval reference. The private operator runs one command from a trusted checkout with only OPS_OPERATOR_URL for database access. The digest is entered through a hidden prompt. No code file is generated. The example address and references below are placeholders.
3. The operator confirms successful registration. The owner sets a private password of 15–128 characters in the same tab. The browser submits the original code over HTTPS to the staff API for one-time redemption. The API replaces its digest with a short-lived challenge digest and issues an encrypted-at-rest TOTP seed. Charting or QR services are never called. Scan the locally rendered QR with an authenticator app or enter the private manual key. Submit the current six-digit code. Do not capture or transmit secret-bearing screens.
4. Both browser generation and database registration have 15-minute limits. Finish promptly. If the original tab or setup is lost after registration, use verified recovery with a fresh digest. For subsequent staff invitations, the existing security-admin invitation flow still issues a one-time code for confidential delivery.
5. Recovery requires identity verification against pre-established records through an independent channel. Require a second reviewer for privileged recovery. The CLI flag records operator attestation, with no automated identity proofing or enforced dual approval. Recovery atomically invalidates the password, old factors, tickets and sessions. It preserves the role and cannot restore suspended staff. Sign in only after fresh MFA enrollment.

```sh
python -m console.ops.operator bootstrap admin@example.test SEC-100 --confirm
python -m console.ops.operator recover admin@example.test SEC-101 --identity-verified --confirm
```

The operator runs outside Vercel. Bootstrap refuses an existing directory. The owner never needs SQL, a database password or an operator session. If no trusted operator execution channel exists, stop before provisioning.

## Enforcement and evidence

- Passwords use Argon2id. PyOTP verifies the current 30-second step once. Encrypted seeds are bound to staff UUIDs. Session tokens, tickets and challenges are stored as digests. Use accurate clocks.
- Allow five attempts per account or ticket/challenge and 80 aggregate attempts per five-minute window. Successful attempts count. Shared limits can affect legitimate access during saturation.
- Enforce exact Host, same-origin fetch metadata when present, X-CP-Ops and exact Origin with bounded JSON on writes. No bearer credentials or cross-origin grants. A Secure, HttpOnly, SameSite Strict, host-only __Host-cp_ops cookie is replaced after MFA. Sessions expire after 15 minutes idle or eight hours absolute. Logout removes server state and clears the cookie.
- A transaction advisory lock orders privilege checks, revisions, operator actions and audit inserts. Stale updates return 409. Audit failures roll back mutations. The audit explorer loads 100 rows per page. SHA-256 linkage includes sequence, actor, target, reason, action, time and prior hash. Use console.ops.core.verify on the complete ascending sequence. Check the head against an independent checkpoint for truncation detection. Database owners can rewrite a chain. External anchoring remains future work.
- A compromised runtime database writer is outside HTTP RBAC protection. TOTP is susceptible to phishing. Review privileged invitation controls, lock contention, availability limits, recovery identity proofing and independent audit anchoring before production.

## Future customer lifecycle boundary — design only

A later customer-owned service should expose explicit operations such as approved workspace creation, accept a short-lived audience-bound service identity with actor, tenant, operation, expiry and approval reference, independently authorize the requested change and require idempotency. Record correlated append-only events on both sides. Return only minimal statuses and identifiers. Do not forward staff cookies, accept arbitrary SQL, pass provider secrets, or give this service access to customer databases. No such endpoint, binding or credential exists in Phase 5A.

See [Gate B proposal and local test instructions](OPERATIONS_ACCEPTANCE.md).
