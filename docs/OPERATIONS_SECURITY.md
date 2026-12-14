# Internal operations · Phase 5A

## Trust boundary

The Next.js page at `/ops` uses the customer theme and a distinct staff shell. Only its sign-in shell and static assets are public. The browser requests staff data after authentication. This phase adds no customer lifecycle, support impersonation, provider access, traffic dashboard or billing features. Session counts come from the authenticated user's own records.

The existing console service routes `/api/ops/*` through a separate FastAPI router. Only declared operations and explicitly classified endpoint names are accepted. Staff endpoints resolve no customer principal, workspace role, service bearer or platform cookie. They use a separate asyncpg connection. The staff cookie does not authorize a gateway request or a customer API. Never use the staff database role for customer data.

| Principal | Authority |
|---|---|
| Unauthenticated | Submit private enrollment ticket, complete enrollment, submit password plus TOTP |
| Operations viewer, Support, Provisioning admin | View own session overview, inspect and revoke own sessions, log out |
| Security admin | All member controls plus staff directory, invite, change roles, suspend, restore to pending, revoke staff sessions, inspect administrative events |
| Private database operator | Initial bootstrap when the directory is empty, identity-verified factor reset |

The first three roles are separate stored identities with an intentionally identical permission set in this phase. Grant no speculative customer permissions. Self-promotion, self-suspension and self-directed administrative changes are denied. Role changes require an active target. A security admin can issue a new security-admin invitation. Restrict that role carefully.

## Deployment prerequisites for a future approved Preview

No hosted configuration was made in this phase. Use a dedicated staff origin with HTTPS and a dedicated empty operations PostgreSQL database. Restrict the staff host to the operations UI, necessary static assets and operations API at ingress. Keep customer content off this origin. Route the browser and API through the same origin with the original trusted Host. Check real proxy header behavior before acceptance. Disable logging of request bodies, cookies, response bodies and sensitive query parameters.

The following settings belong only to the console API on the Preview branch `feature/internal-operations`. Do not expose them to browser builds. All values below are descriptions or placeholders.

| Variable | Required value |
|---|---|
| OPS_ORIGIN | Exact HTTPS origin such as `https://ops.example.test`, without trailing slash |
| OPS_DATABASE_URL | Sensitive dedicated runtime PostgreSQL DSN. Connection uses verify-full TLS with a trusted root |
| OPS_MFA_KEY | Sensitive independent Fernet key for staff authenticator seeds |

Use no existing signing, customer encryption or inference secrets. With settings missing the staff API returns 503. The customer application still has its own startup and connection requirements. Logical separation in this branch does not provide process isolation against compromise of the shared API service. A dedicated service boundary remains advisable before production.

Apply [schema.sql](../console/ops/schema.sql) once under a database owner in the new empty operations database. This is independent of the customer migration sequence. There is no auto-migration. Restrict database connect and schema creation. The runtime must be a non-owner without CREATE, superuser, CREATEROLE or inherited privileged roles. Example grants use the placeholder SQL identifier `ops_runtime`.

```sql
GRANT USAGE ON SCHEMA ops TO ops_runtime;
GRANT SELECT, INSERT, UPDATE ON ops.staff TO ops_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.sessions, ops.throttle TO ops_runtime;
GRANT SELECT, INSERT ON ops.audit TO ops_runtime;
```

Keep operator access separate from the service login. A named operator requires schema usage, SELECT/INSERT/UPDATE on staff, SELECT/DELETE on sessions and SELECT/INSERT on audit. Restrict execution and access to the operator DSN through private administrative tooling. The application role necessarily writes authentication state. A compromised database writer is outside the HTTP RBAC boundary.

## Enrollment and recovery procedure

Use a secure operator environment with its own verified OPS_DATABASE_URL. Never transmit tickets by URL, ordinary email, source control or shared logs. Use a private directory outside the checkout. The example address, ticket reference and file paths below are placeholders.

```sh
python -m console.ops.operator bootstrap admin@example.test SEC-100 /private/new-ticket --confirm
python -m console.ops.operator recover admin@example.test SEC-101 /private/reset-ticket --identity-verified --confirm
```

1. Bootstrap once after approval. The command serializes initialization, refuses an existing directory and writes a single high-entropy ticket to a new mode-0600 file. Subsequent invitations use Staff access with a role, reason, approval reference and explicit confirmation.
2. Hand the single-use ticket to the verified person over an approved confidential channel. Remove the private file after handoff. The invitation UI displays it once. Ticket lifetime is 15 minutes, including MFA setup.
3. At /ops choose **Use activation or recovery code**. Set a password of 15–128 characters. Enter the displayed private setup key in a time-based authenticator and prove possession with its current six-digit code. Do not capture screenshots of secret-bearing screens. An interrupted setup requires fresh operator verification.
4. For recovery independently verify identity against staff records over a pre-established channel, document the approval and require a second reviewer for privileged resets. The CLI flag records the operator's attestation. It cannot perform identity proofing or enforce a second reviewer. Never rely on an inbound email alone.
5. Reset invalidates previous password, MFA material, pending ticket and sessions atomically. The role is preserved. Suspended staff cannot recover until an authorized administrator explicitly returns them to pending. Recovery always requires fresh enrollment. No password-only sign-in or fallback code exists.

## Enforcement and evidence

- Argon2id hashes passwords. PyOTP verifies the current 30-second TOTP step only. Keep server clocks synchronized. The accepted step is consumed under a PostgreSQL transaction lock. Fernet protects seeds and binds each decrypted value to a staff UUID. Tickets, challenges and session tokens are stored as SHA-256 digests.
- The database rate limiter allows five attempts per normalized account or ticket/challenge and 80 aggregate attempts in a five-minute window. Successful attempts also count. Throttling can affect legitimate staff during deliberate saturation. Add ingress limits and availability monitoring before exposing the service.
- The API requires a matching host, an operations header, same-origin fetch metadata when present and exact Origin plus bounded JSON for writes. No cross-origin grants. The Secure, HttpOnly, SameSite=Strict, host-only `__Host-cp_ops` cookie is replaced after MFA. Server expiration is 15 minutes idle or eight hours absolute. Session revocation and role changes are checked on subsequent requests. Sign-out deletes the session and clears the cookie.
- A database-wide transaction advisory lock serializes staff actions, including the operator command, and keeps privilege checks, changes and audit inserts in one commit. Stale revisions return 409. This deliberately favors correctness for a small staff population. Review lock contention and connection capacity before wider use.
- Administrative writes require a confirmation, structured reason and approval reference. Authentication events and denials have fixed categories. The audit explorer loads 100 newest rows at a time and filters loaded rows. Entries include actor, target, action, reason, time, sequence and SHA-256 linkage. Runtime UPDATE, DELETE and TRUNCATE are prohibited. A trigger also rejects those statements. No customer ledger or receipt key is reused.
- To verify linkage, supply all rows ordered by seq ascending to `console.ops.core.verify`. Compare the final hash and count with an independently protected checkpoint for truncation detection. Database owners can override triggers and rewrite a chain. External anchoring is pending. Staff TOTP is replay-limited but susceptible to phishing. Security-key MFA, independent review of privileged grants, origin isolation and operational monitoring remain production considerations.

## Local validation

Start a fresh disposable PostgreSQL cluster on loopback with SCRAM authentication, a postgres superuser and no customer data. Set `OPS_TEST_PG_PORT` and `OPS_TEST_PG_PASSWORD_FILE` to its port and the path of its protected password file. The fixture creates a unique database and restricted role for each lab. Destroy the entire disposable cluster after the run. Staff tests skip without the explicit port. The fixture overrides the connection factory to use loopback without TLS. It never reads a hosted connection string.

Run `python -m pytest -q` with the test settings. Build showcase and start Next locally on 127.0.0.1 port 3145. With Playwright, CHROMIUM and AXE_JS set to local executables/assets, run `PYTHONPATH=. python tests/browser/operations.py` and `PYTHONPATH=. python tests/browser/customer.py`. The operations browser harness uses an HTTPS test origin, intercepts API requests into the real FastAPI application and serves assets from the local build. It blocks external traffic. It cannot validate hosted TLS, Vercel routing or external identity verification.
