# Gate A corrective Preview

The corrective staff artifact uses only qa/staff-retirement and https://cp-ops-git-qa-staff-retirement-tle-error.vercel.app. Keep the accepted feature/internal-operations deployment and all its variable assignments unchanged. Stage via staff/stage.py. Verify project, separate alias, target, commit, Vercel Authentication on all deployments and anonymous rejection before any runtime bindings. Without the four branch settings the application must refuse startup. The operator credential never belongs in Vercel.

Only the three fixed UUID, email and role tuples in console/ops/core.py qualify. Never reuse an existing identity or change its role. Use the corrected application for invitations. Check the three addresses and IDs are absent before starting. A name collision is a stop condition. Enroll only synthetic identities with disposable factors, in separate private sessions. Record starting state, revisions and audit head. For each role verify the two approved denied changes and corresponding access_denied.change events, preserving revisions. Stop on the first unexpected response. Always retire created fixtures through Staff access with offboarding and the approval reference. Confirm no synthetic sessions remain and verify audit continuity. Discard temporary factors privately.

POST /api/ops/staff/{uid}/retire uses the security administrator boundary, confirmation, offboarding reason, reference and current positive revision. The staff transaction lock covers session validation, row lock, erasure, revocation and audit. The negative of the final positive revision denotes permanent retirement in the existing schema. Even the accepted build requires a matching positive revision for restoration. Suspended accounts are excluded from private recovery. The identical administrator retry at the original revision with the same justification returns success without a duplicate event. Ordinary suspension keeps its prior behavior. No staff migration, schema grant or production change is required. Direct database administrators remain trusted.

## Isolated staff reconstruction

This revision supersedes the shared staff database plan for Gate A. Reconstructed
from 3348f2d, without a claim of equivalence to the missing af6df33 object.
Use only controlplane_ops_qa, NOLOGIN cp_ops_qa_owner, runtime cp_ops_qa_preview
and private cp_ops_qa_operator. No access either way with permanent staff or
governance databases. Do not reuse credentials or MFA material. Bootstrap only
gate-a-admin-7f31@example.invalid via private operator with a user-held ticket
digest. Only the fixed three synthetic invitations are accepted in this build.
Keep the operator outside the deployment. Preserve the existing terminal
retirement protocol for all three fixtures and verify the chain before closure.

Stage only the 12 allowlisted files. Bind OPS_ORIGIN, OPS_DATABASE_URL,
OPS_MFA_KEY and OPS_MFA_KEY_SHA256 exclusively to the QA branch Preview
after confirming protection, alias, provenance and database isolation.
Keep the independent raw 32-byte MFA key backed up under the owner's verified
RSA-OAEP SHA-256 public key. Backup JSON uses fmt cp-ops-qa-mfa-v1, recipient
(lowercase hex SHA-256 of SPKI), ciphertext (standard base64, MGF1 SHA-256,
empty label) and sha256 (lowercase hex of the raw key digest). Verify recovery
before enrollment. Never store private keys, activation values or passwords here.

Disposable PostgreSQL 17.12 with SCRAM and TLS passed 23 cases in test_ops
and test_qa_retirement, including the new isolated bootstrap and invitation
checks. Hosted acceptance remains pending.
