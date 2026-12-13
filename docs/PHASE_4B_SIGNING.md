# Phase 4B Preview signing identity

This record applies only to Vercel Preview on `feature/customer-console-ux` in `tle-error/controlplane`. The isolated database started with zero accounts, provider ciphertexts and audit events on 13 December 2026. The UX Preview has its own Fernet key and Ed25519 identity. Its receipts are separate from Phase 4 and earlier deployments.

| Field | Value |
| --- | --- |
| Ed25519 public key, raw bytes in standard Base64 | `RWujbQIVsU0pN3VgsyfAToyiAW0tRXuku04wThy7DFA=` |
| SHA-256 of the decoded 32 bytes | `d29c9fa8548a0859b423192a50c004a323d0f4f174bd0882122022e193cddd81` |

Compare the deployed public key with this pre-deployment record before accepting test receipts. Keep a separate trusted copy of the fingerprint. An endpoint on the same service cannot independently authenticate its signer. No private key material is included.

The UX Preview gateway checks the application database connection during startup. It requires verified TLS with hostname matching, the expected database and role, append-only audit access, an enabled platform, disabled shared inference and a parseable provider encryption key. Failure stops startup with a sanitized stage name. No diagnostic route or database writes are required.
