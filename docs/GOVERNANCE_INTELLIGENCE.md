# Governance intelligence · Phase 3A review

The audited baseline is `be7b520f0499d1560385345dd346f2f35fe9f1e4`. New checks default off. No changes to authentication, customer provisioning or historical rows.

## Source trace at the accepted commit

| Path and entry point | Behaviour and boundaries |
| --- | --- |
| gateway/main.py · create_app, gateway/routes/chat.py · _complete | Loads YAML policies, process-local cost breaker, provider, shared corpus and database. Rejects streaming and multiple choices. Resolves principal or scoped workspace key, binds tenant and policy, reserves request ID, applies appetite and estimates prompt cost. Reservations reject reuse rather than replaying a prior response. |
| gateway/access.py and gateway/platform_access.py | Hosted service roles use bearer digests. Workspace keys require live scope, membership and builder role. Human sessions use separate expiring cookies. Workspace Fernet ciphertext binds the provider key to its workspace ID. Shared Gemini requires both a feature switch and an exact allowlist match. |
| detectors/injection.py and _neutralize_untrusted_messages | Regex matches only tool/function text and redacts matched spans before inference. A user message containing the same phrase does not trigger this scanner. Neither neutralization nor a clean scan proves absence of injection. |
| gateway/providers/gemini.py · request_body, completion | Native Gemini history, function mapping, schema support, input-size and regex PII checks before HTTP. Other adapters do not share that exact filter. Real provider generation is external. The separate demo route uses SyntheticDemoProvider. No baseline external governance judge. |
| detectors/tier0.py and policy/engine.py · evaluate | Score is the maximum of 0.9 for a quick PII match and 0.4 plus 0.05 per digit capped at 0.7 if digits occur, otherwise zero. Below the policy tier1_trigger (0.3 in customer_support), output passes without extraction. Appetite scales thresholds in policy/appetite.py. A digit-free store-credit assertion illustrates the blind spot. |
| detectors/claims.py, detectors/pii/regex_pii.py | Sentence regex with offsets skips questions and fragments shorter than 15 characters. Tier 1 checks email, phone, government ID, bank, card, IBAN and selected API-key patterns plus heuristic toxicity and bias. A short sensitive answer can escape claim-level remediation. |
| detectors/hallucination/{corpus,claim_verifier}.py | Splits markdown paragraphs under data/corpus (refunds, support hours, synthetic contacts). Global, single best keyword intersection divided by smaller set size. Below 0.34 abstains. Negation mismatch or non-subset numbers contradict with score 0.9. Matching numbers or overlap at least 0.6 can support. No units, entailment, time validity or disagreement resolution. Compare 30 and 90 days in bench/phase3/v1.tsv. |
| policy/engine.py · _annotate_claim, _render_claim | Ranks remediations and reconstructs spans. Unverifiable handling follows policy. Contradiction crosses tier2_trigger (0.6 in customer_support) to escalate, not to invoke an NLI model. Otherwise removes. Hard PII can block. Fail-open escalation may retain text in legacy mode. The block_trigger setting is not a universal hard gate. |
| gateway/routes/chat.py and policy/tool_gate.py | One optional escalation generation on a flagged routed response with distinct models. Tool checks consult the sink catalog, policy and ledger/taint.py by tenant and conversation. Disabled gating or unknown tools ordinarily pass the legacy gate. Gemini adds unknown-tool and sensitive argument checks. Taint matching is heuristic. |
| ledger/audit.py, ledger/receipt.py and console/backend/main.py | Request, claim and tool rows append transactionally using canonical predecessor hashes. Request action includes provider measurements. Verification checks up to 10,000 prefix rows through the request, then optionally signs its commitment. Later child rows are outside that prefix. Human reviews append agreement data. No queue assignment, paused run resumption or execution authorization follows a vote. |
| showcase/app/api/gateway, showcase/components/sections/GatewayDemo.tsx, showcase/app/developer/page.tsx and console/frontend/src/components/EventDetailDrawer.tsx | The public proxy scopes a demo service token and cookie grant, checks persistence separately and exposes a limited receipt. Developer reads workspace detail and verification. Vite drawer reads request action, legacy claim/tool rows and reviews. Marketing charts are historical snapshots, not live calibration. |

## Opt-in operation

In gateway/intelligence.py, the server maps workspace IDs to **local** or **required** using CONTROLPLANE_SCRUTINY (JSON object). No request can select mode or evaluator. Unlisted workspaces retain the original flow. A malformed configuration stops processing. Use only approved synthetic inputs until the deployment and data controls have been reviewed.

- T0 keeps existing authentication, budget, isolation, output policy and tool gate. Enabled paths also withhold whole-message sensitive matches, unsupported formats and unregistered or undeclared calls. A held input produces an audited response with zero inference calls. Existing policy severity is a floor. A held output replaces the response and omits raw claim rows.
- T1 runs bounded conversation patterns, including contextual disclosure and indirect injection, plus sentence-level lexical matching and a narrow refund concept rule. This is a CPU heuristic. No pretrained embeddings or broad semantic guarantees. Analyzer and Retriever are replaceable interfaces. Unverifiable is distinct from contradicted.
- T2 runs only under required mode for releasable input and eligible claims. Evaluator returns data, never an action. Strict Assessment rejects extra fields, bad types, invalid stage/verdict pairs and foreign passage offsets. GeminiJudge sends structured JSON separately from system instructions with storage disabled and no tools. A recognized unsafe passage is withheld. This reduces exposure but does not guarantee model resistance to novel instructions. Confidence is not calibrated.
- Policy blocks injection, prohibited tool intent and explicit violations. Uncertainty, contradictions, required missing evidence, exhausted budgets, invalid results or evaluator failure trigger a hold for review. The local unknown verdict follows policy. Skips remain visible. T3 indicates a request for review only. It never asserts a human executed a check.
- Limits include 32 messages, 32,000 JSON characters, 16,000 output characters, eight extracted claims, three passages per claim, two evaluator attempts (one input and at most one output), three seconds each, a 30-second evaluation horizon and 192 generated tokens per assessment. A 4,800-unit conservative byte-plus-overhead reservation is an estimate, not billed tokens. Additional eligible claims exhaust the budget and hold. No evaluator retries. Existing gateway inference and handler deadlines remain 35 and 45 seconds.

### Credentials and data

Human sessions and gateway keys cannot select evaluator credentials. For required mode, CONTROLPLANE_EVALUATORS explicitly maps a workspace to **workspace** (its decrypted inference connection) or **dedicated** (its own entry in the server-only CONTROLPLANE_EVALUATOR_KEYS secret map). No evaluator fallback to the environment Gemini inference key or a different tenant. Only Gemini Flash-Lite is accepted by this adapter. Workspace inference still needs its original valid provider setup. Never provision keys through customer prompts.

Before enabling external evaluation, confirm customer authorization for the conversation, tools, claims and passages, provider retention, region and contract. The store flag does not establish retention compliance. Disable the evaluator connection to fail closed under required mode. Remove the workspace from scrutiny configuration only for an approved return to legacy behaviour.

CONTROLPLANE_PASSAGES is a server-managed JSON array. Example synthetic row:

```json
{"tenant":"example-workspace","source":"returns.1","version":2,"current":true,"conflict":false,"text":"Refunds go to the original payment method."}
```

Only tenant-matching current rows participate. Source and version identify a retrieved passage. Configured conflicts force abstention. No ingestion pipeline, automated expiry or general conflict detection. Evidence text stays out of new findings. The inherited deterministic corpus remains shared and must contain public material only. Document presence cannot prove truth.

### Contract and accounting

Responses add controlplane.governance version 1, identical to the hash-protected request action.governance. The envelope carries request ID, final decision, level, review request, timings, attempts and separate evaluator tokens. Finding IDs refer to stage-local message/claim/tool positions. Reasons are controlled strings. Model text and arbitrary explanations never become evidence. Legacy claims and tools remain separate. Ed25519 verifies the request commitment, not factual correctness. The browser reports backend verification and signature issuance. It does not independently validate signatures.

Deterministic timing covers legacy processing around inference. Input and output include local checks and optional judge time, with output retrieval measured separately. Provider time and usage remain inference-only. API audit_ms and handler_ms include commit time and cannot be included in their own committed row. Missing usage is unknown. Do not sum overlapping nested measurements.

### Model options and next gate

The local analyzer has no network or dependency cost but limited coverage. A compact MiniLM-style encoder could rank paraphrases without sending text out, but similarity cannot distinguish support from contradiction. A small CPU NLI cross-encoder could compare indexed pairs with more compute and packaging overhead. Evaluate model licensing, cold starts, adversarial documents and calibration before adopting either. Gemini reuses existing transport but introduces data export, quota and latency. Only its transport contract has been tested here. No external model quality comparison or training was performed.

Next, freeze a larger independently adjudicated holdout with varied domains, benign controls and unseen wording. Measure local and authorized remote evaluators separately, including disclosure risk and abstentions, before broadening coverage.
