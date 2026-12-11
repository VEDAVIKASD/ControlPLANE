# Recovery audit · 10 December 2026

Production serves the Next.js showcase from commit `87abe130f956049425c017af0726b50c88a168c6`. Vercel associates the public alias with deployment `dpl_Ex6ftFkNV6qm7NzHE7ymTF5vs4Yp`. The root responded with HTML. Its ready state describes the frontend build.

| Priority | Evidence | Disposition |
| --- | --- | --- |
| P0 | The Next.js POST handler forwards to CONTROLPLANE_GATEWAY_URL. The production setting identifies controlplane-igmz4n8hc-tle-error.vercel.app. POST returned JSON containing the upstream GONE message with HTTP 410. Vercel lookup of that deployment returned deployment not found. | Replace with an independently verified stable gateway origin. Pointing it at the showcase would create a routing loop. |
| P0 | CONSOLE_BACKEND_URL absent from the project settings. The old Next build defaults to loopback. The public summary route returned HTTP 404 and DNS_HOSTNAME_RESOLVED_PRIVATE. | Recovery build returns JSON 503 when a backend is missing and supports separate stable origins. |
| P0 | The prior console trusted tenant parameters and allowed unauthenticated ledger reads and writes. | Hosted access requires a server-side credential bound to a tenant and role. Configure identity before exposing backend aliases. |
| P1 | Public /healthz and /app returned Next.js HTML 404. The root repository service map did not supply these live routes. | Add explicit showcase routing. /app uses the existing showcase console by default. Independent Vite hosting requires an app base path and static SPA fallback. |
| P1 | Ledger writes previously committed once per row and raced at the chain head. | Gateway commits request, claims and tool decisions together. PostgreSQL serializes the append. |
| P1 | Console automatically selected synthetic data on connection loss. Navbar displayed a constant connection claim. | Recovery console offers a separately selected synthetic view and removes the constant navbar claim. |
| P1 | npm audit reported critical findings in the deployed showcase dependency tree. | Hold release pending dependency upgrades and compatibility validation. |
| P2 | Per-process rate limiting, duplicate request handling, freshness of subsidiary dashboard panels and full approval workflows remain incomplete. | Require additional implementation and QA before release. |

The gateway loads configs/, data/corpus and data/tools.yaml, invokes its provider, and writes audit_events. The console backend uses the same schema for queries, feedback and tenant_settings. Both entry points require the repository root on the Python path. The Vite app and Next.js console are distinct clients. The old Render blueprint provisions a separate database and must not be applied to recover the existing Neon ledger.

## Recovery findings · 11 December 2026

The deployed provider captures VERCEL_OIDC_TOKEN at startup and reports a misleading missing UPSTREAM_API_KEY error. The local patch uses Vercel's invocation identity for a fixed Gateway endpoint, keeps it off shared provider state and rejects missing identity before inference. There was no observed upstream HTTP authentication denial for the two preview failures. The hosted signing path now rejects an unsigned receipt, but authenticated verification still requires a successful hosted request and matched database row.

A read-only production sample now contains 25 request rows marked antigravity, including six matching read timeouts. The ledger cannot allocate historical wait time between model inference and agent orchestration. Keep Antigravity experimental for interactive traffic. The historical 202-token remainder is unattributed. Cached and reasoning detail fields can overlap their parent counts and should never be added to the provider total.

## Hosted Gateway authorization, 11 December 2026

The diagnostic deployment established a payment-method eligibility denial at inference. The runtime credential could read the Gateway credits endpoint (200). Its decoded preview, project ID and team audience matched the deployment. The upstream completion returned 403 and the allowlisted message category was payment_method. No raw error body, authorization header or identity token was retained in this report. The response does not distinguish a missing payment method from one that the service considers ineligible. The catalog's zero price establishes the model rate, while the team must independently satisfy Gateway access requirements. The team owner controls that prerequisite.

The verification reader used the existing SHA-256 bearer registry format, tenant checks and read-only role. Its digest was scoped to the recovery branch's preview environment with an eight-minute lifetime. The sensitive base registry remained intact. The preview continued to enforce the submitter-grant requirement for the playground receipt.

## Direct Gemini preview boundary

The gateway uses a fixed Google HTTPS endpoint, sends the server credential in a header and permits one model. The Interactions request uses store=false. Untrusted tool-result messages still pass the gateway injection scan before translation. The adapter withholds recognized sensitive outbound input and accepts text, JSON schemas and declared application functions. It performs no tool execution. Native calls return through the tenant policy gate. Unregistered calls and policy-sensitive call arguments are withheld. A block or escalation withholds the entire batch.

Only opaque signature and step-order information accompanies the governed assistant message. Private thought summaries and raw upstream error details are discarded. Native output and thinking counts are separate; total usage comes from Google. Incomplete native generations with reported usage persist as errors. A 429 returns an audited throttle error without a retry or fallback. Database selection, tenant authorization, human review and signed receipts use the existing application paths.
