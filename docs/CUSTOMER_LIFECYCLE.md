# 15 December 2026 · Phase 5B Preview preparation

[Hosted activation gates, deployment isolation, custody and rollback](LIFECYCLE_PREVIEW.md) supersede earlier local-only and deferred-hosting instructions below. Phase 5A is hosted at 6711729 with synthetic write restrictions still pending. PR #11 incorporates that source through 108d444. The reported cb8d830 object was unavailable locally and on GitHub. The transport changes were reconstructed in 7bf02f7 (local build b2ac37d, identical Git tree). No new hosted service, migration, staff account or customer writes authorized by this document. No 5B hosted acceptance.

---

# Phase 5B · Local customer lifecycle

This branch stacks on the accepted Phase 5A source at `6d166ac4cc3128df34c8a19c7020505d10a7a04f`. Hosted Phase 5A Gate B is deferred. The Phase 5A deployment proposal describes an earlier artifact and cannot be used to deploy this branch. No hosting, billing or customer migration is authorized.

## Operator workflow

Use **Customers** in the standalone application after staff sign-in and MFA. Search by owner email or organization, select an owner and review the organization and workspace IDs. Results have 25 accounts per page. The status is the owner's access and setup state. No inference activity is needed.

| Staff role | Customer permissions |
|---|---|
| Viewer | None |
| Support | Read the directory and setup status |
| Provisioning admin | Support access plus new customer, new organization and new workspace |
| Security admin | All of the above, activation replacement, recovery, suspension, reactivation, terminal offboarding and audit explorer |

The staff session determines the actor and role. For changes, the operator confirms the action and supplies an approval reference. The schema enforces the action-specific reason. The backend checks organization ownership before adding a workspace and assigns only the existing owner. A new organization includes its first workspace with the existing customer_support policy. Provider credentials and shared inference access are never provisioned.

1. Independently verify the customer and their address using the approved relationship record. For a lost credential, verify identity through a separate established channel. Record the approval reference. The confirmation attests to a human check. The application cannot prove identity from a digest or a reference.
2. Have the customer open **/activate** in their own browser and choose **Generate private setup digest**. Only the digest is shared with the verified operator. The random 256-bit code stays in the tab until redemption, cancellation, timeout or navigation. Do not collect credentials, codes or screenshots of setup.
3. Use **New customer**, **Replace activation** or **Start recovery** with the new digest. After confirmation, the customer sets their password on the same page, stores the replacement self-service recovery code privately and signs in. Browser and server each limit private setup to 15 minutes. Lost tabs require a fresh digest and replacement. The existing customer self-service recovery flow remains available for active accounts.
4. Refresh the directory to see activation or expiry. **Action history** filters loaded staff audit pages by customer ID. Load older entries as needed. Correlate by operation UUID with the customer lifecycle event and the ledger request ID. Customer activation itself is recorded by the existing customer ledger.

## State transitions and limits

- New accounts start pending. Recovery immediately invalidates the prior password, recovery code, browser sessions, workspace keys and invitations. It pauses owned workspaces until activation. Successful activation consumes the ticket and advances the revision. New lifecycle tickets cannot reuse a previously committed lifecycle digest.
- Suspension blocks sign-in, activation, self-recovery and collaborator access to owned workspaces. Invalidate sessions of the affected account, keys created by it or belonging to its workspaces and invitations issued by it or tied to its workspaces. Other customers retain access to their own resources. Authorized work already in flight may complete.
- Reactivation restores access for a previously active customer. Credentials revoked during suspension stay revoked. Interrupted setup must be reissued. For suspected credential compromise use verified recovery before returning the account to the customer.
- Offboarding permanently disables the account, clears its credentials and activation, removes its memberships and all memberships of owned workspaces, and clears stored provider bindings in those workspaces. It preserves email, organizations, workspace records, governance and audit history. It does not erase historical data or rotate external provider keys.
- These rules apply to platform browser accounts and workspace keys. Independently configured service principals and historical provisioning credentials remain separate trust domains. Do not map standing service principals to managed customer workspaces or configure the legacy provisioner for this workflow.

## Service boundary

The staff ASGI service receives only the service signing seed, local port and test CA in addition to Phase 5A settings. The packaged staff app contains 14 files. The two additions are the typed contract and the HTTP client. No customer backend, ORM, SQL, provider or operator modules are packaged. The staff origin checks, session rules, MFA and append-only audit remain in force.

The private customer ASGI factory runs in a separate process on a loopback TLS listener. It accepts only POST /internal/v1/lifecycle and is never mounted in the public customer application. It rejects browser credentials and Origin. The staff service signs the complete command with an independent Ed25519 key. The customer service checks the signature, audience, 30-second issuance window, fresh nonce, signed role, action fields, resource ownership and revision. Neither browser supplies a service key. There is no free-form SQL, arbitrary URL, prompt, provider, impersonation or response retrieval interface. The customer service trusts the signer to attest the authenticated staff actor. A compromised signer is a privileged incident.

The staff service commits intent first and checks the session again before dispatch under the staff transaction lock. The client has a five-second deadline. The customer service atomically writes the command receipt, resource changes and hash-linked event. Each mutation has an operation UUID and fingerprint. Identical retries with fresh signed envelopes return the original result. Different content under the same UUID conflicts. A stale revision also conflicts. The staff audit distinguishes intent, denial, conflict, unknown outcome, success and reconciliation. A timeout or crash can leave an intent without a confirmed result. Inspect both records before retrying the identical command. There is no distributed transaction or automatic retry. Keep the original form open for an ambiguous result.

## Local reproduction

Follow the Gate A prerequisites in [operations acceptance](OPERATIONS_ACCEPTANCE.md). Install the Python development extra and the browser test dependencies. Use a non-root user and set PG_BIN, CHROMIUM and AXE_JS. Use clean build shells, no hosted credentials and a fresh staging directory.

```sh
(cd staff && npm ci --ignore-scripts && npm run build)
python staff/stage.py build/local-ops-5b
(cd showcase && npm ci --ignore-scripts && npm run build && npm run typecheck)
(cd console/frontend && npm ci --ignore-scripts && npm run build)
bash tests/ops-postgres.sh python -m pytest -q
node --test showcase/lib/receipt-access.test.mjs showcase/customer/verification.test.mjs
python -m bench.reliability.run
```

Run the local showcase in a separate terminal with `cd showcase && node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3145`. From the repository root run the following in order.

```sh
PYTHONPATH=. LIFECYCLE_BROWSER=1 bash tests/ops-postgres.sh python tests/browser/operations.py
PYTHONPATH=. python tests/browser/customer.py
```

[The disposable lab](../tests/lifecycle_lab.py) generates identities, verifies negative database and column grants, applies the base ledger schema and migrations 001–004 to a fresh customer database, and starts the private service with only its local database URL, CA and public verification key. The staff database uses the unchanged operations schema. Migration 004 adds account state and revision plus command receipts and nonce tracking. No changes to existing infrastructure. For rollback stop the lab, discard its disposable cluster and return to the accepted Phase 5A source. Never run an older application against an active lifecycle database because it would ignore suspension.

Before combined hosted acceptance, separately review service identity and routing, certificate and secret custody, signing key compromise response, role grants, retention, handling of ambiguous outcomes, private approval procedures and the new artifact. Both the staff client and local service factory reject Vercel environments. No hosted validation is implied.
