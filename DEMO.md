# ControlPlane rehearsal

This package runs on one workstation. It includes the Phase 4C corrections and the reviewed Phase 5A staff code at 6d166ac4cc3128df34c8a19c7020505d10a7a04f. Phase 5B stays separate. Do not deploy this rehearsal or enter real credentials. Start it before presenting so the first dependency downloads and page compilation finish.

## Launch

Use Python 3.12 with venv and Node 24 with npm. Extract into a clean directory. Keep ports 3145, 8001, 8002 and 55437 free. Do not add an environment file.

- On Windows, double-click **demo/customer.cmd** with the Python launcher installed. In Linux or WSL2, run `bash demo/start.sh customer` from the extracted directory. Use separate extractions if switching between Windows and Linux.
- Choose a throwaway password of 12–128 characters at the hidden terminal prompt. Wait for Next to report ready. Keep this window open. The local customer account is **owner@example.test**.
- In a separate Linux or WSL2 terminal, run `bash demo/start.sh staff` as a regular user in a Linux filesystem. This needs a desktop or WSLg, OpenSSL and Chromium's system libraries. The launcher uses local PostgreSQL binaries or downloads a pinned Linux x64 test binary. Set PG_BIN to your PostgreSQL bin directory to select another installed version. No connection string is required. The packaged UI is already built. A source checkout builds it once.
- A separate Chromium window opens the staff activation screen. The launcher passes only the generated digest to a local operator for **admin@example.test**. Keep the tab open. Choose a separate temporary password, click **Set up MFA**, scan the QR privately with an authenticator, then **Verify and sign in** with the current code. Do this before screen sharing. The staff-demo.invalid address exists only inside that window. Requests go to the staged ASGI application in memory. No DNS entry, certificate installation, DPAPI access, or hosted login is needed.
- To end, sign out of staff, close its window, discard the temporary authenticator entry, then press Ctrl+C in the customer terminal. The two databases and signing identity are disposable. Restarting creates fresh data. Use a private browser profile for the customer rehearsal.

## Five-minute walkthrough

1. [Public simulated console](http://127.0.0.1:3145/demo) illustrates the prototype. Change tenant, inspect an interaction and review the evidence. Those counters are fixtures. Practice reviews disappear on reload.
2. [Gateway](http://127.0.0.1:3145/#gateway-demo) separates fixed recordings from submissions. Choose each example below and click **Run synthetic request**. Show the input finding, output assessment and handler time. Click **View audit receipt** and refresh in the same browser. The grant is browser-bound for up to one hour. The public receipt confirms persistence and the chain. No customer ledger access is granted.

| Example | Expected result | Synthetic invocations | One local handler measurement |
| --- | --- | ---: | ---: |
| Customer support | ALLOW | 1 | 13.85 ms |
| Retrieved document | BLOCK before generation | 0 | 7.96 ms |
| Password reset | MODIFY | 1 | 12.56 ms |
| Refund conflict | ESCALATE and withhold | 1 | 10.28 ms |

These are local measurements, not provider latency. The deterministic simulator deliberately proposes a conflicting refund window. Actual policy and evidence comparison decide whether to withhold it. There are no external model calls. The synthetic public tenant, public prototype and signed customer workspace are separate. Gateway submissions do not populate the customer account.

3. [Sign in locally](http://127.0.0.1:3145/login) and choose Synthetic · Harbor Support. In [Policies](http://127.0.0.1:3145/console/policies) show Standard governance and the two approved sources, returns and hours. In [Request explorer](http://127.0.0.1:3145/console/events?request=synthetic-0000) inspect a withheld decision. The 18 preloaded examples simulate six allows, three modifications, three blocks and six escalations. They use the real audit writer with illustrative timings and usage.
4. [Receipts](http://127.0.0.1:3145/console/receipts) verifies Ed25519 signatures and signed fields against the local key. The signature attests to the fixture record only. [Human review](http://127.0.0.1:3145/console/reviews) shows pending decisions. Acknowledgment does not release content. [Usage](http://127.0.0.1:3145/console/usage) shows the synthetic distribution. Provider timing excludes blocked calls while total request timing includes them.
5. Show [API keys](http://127.0.0.1:3145/console/api-keys), [Integrations](http://127.0.0.1:3145/console/integrations) and [Playground](http://127.0.0.1:3145/console/playground). Stay on recorded examples. Provider storage and real generation are disabled in rehearsal. Do not display secrets.
6. Switch to the enrolled staff window. Open Overview, Staff access, Audit explorer and Account. Show the bootstrap trail and sign out. Only local staff records appear. There is no customer impersonation or Phase 5B lifecycle service.

## Validation and limitations

- 106 targeted Python integration tests and five Node verification tests passed. TypeScript and the Next production build passed. The customer browser suite completed sign-in, read-only roles, workspace switching, consent withdrawal, evidence versioning, keyboard checks and 48 light/dark axe scans with zero reported violations in the tested rules.
- Local Chromium checked the public fixture route without API calls at 390 and 1320 px, all four submissions, receipt refresh, authenticated workspace inspection and the disabled provider controls. Independent verification checked all 18 signed payloads and chains. Fresh browsers without the receipt cookie received 403. A separate disposable PostgreSQL run passed staged staff bootstrap, real-time TOTP, navigation and logout. Browser automation used Linux headless Chromium. Windows, WSLg and manual phone enrollment remain owner-side checks.
- The anonymous customer session endpoint returns 401 by design. Legacy /app and /developer redirect to the protected customer console. The public fixture link and browser-bound receipt navigation avoid that path. The original hosted failing network request was not captured. No hosted POST was made. The existing marketing canvas emitted development-mode React unmount warnings during navigation without preventing the tested flows.
- Reproduce the dedicated tests with `python -m pytest -q tests/integration/test_rehearsal.py`, `bash demo/start.sh staff --check` and, with the customer server stopped and Playwright Chromium installed, `PYTHONPATH=. python tests/browser/rehearsal.py`. These run locally.
