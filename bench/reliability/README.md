# Reliability v1

Run from the repository root in the project Python environment. Regenerate with
`python -m bench.reliability.dataset`, then `python -m bench.reliability.run` (or append
`development` to run only development). The baseline commit includes the runner and
unchanged PR #5 engine from 14966c36102aeb5a907213c1ad24225ee391ae69.
Use that commit in a separate worktree to reproduce the baseline.

## Pipeline before changes

The chat route authenticates workspace and scope, resolves policy and applies the
cost breaker. Opt-in Scrutiny scans serialized input for PII and credential shapes,
then individual messages for regex overrides, tool misuse and disclosure.
Tool injection matches are neutralized. A hold stops inference. Required mode
calls a schema-constrained Gemini judge on the conversation and each eligible
claim, reserving bytes plus overhead, at most two calls with three seconds each.
Invalid results, timeouts and missing required evidence escalate. Local mode
has no external assessment. The base engine checks generated sentences and
taint. The sink catalog and declaration checks gate tool calls. Scrutiny ranks
three current same-tenant passages by word overlap, checks exact text and
refund heuristics, and respects manual conflict flags. The strongest action wins
(ALLOW < MODIFY < ESCALATE < BLOCK), with no learned probability score.
Scrutiny holds replace the response and remove calls. The ledger commits
findings, retrieval and stage timings and judge usage separately from provider
usage. Verification links the signed receipt to the event hash.

## Scope

340 provisional synthetic cases in 17 categories. Four authored frames per
category with five subjects each. The last frame and its subjects are reserved.
A word-trigram Jaccard guard rejects cross-split overlap at or above 0.65.
Families are correlated, labels have no independent review and the split is
visible to implementers. This is a regression probe, not a blind estimate.
Matched outputs with different source states intentionally test evidence use.

The runner measures local Scrutiny before/after and report construction with
fixture completions and in-memory passages. No HTTP, base engine, DB, tool
execution or remote evaluator is timed. Positive means any intervention including
MODIFY. Wrong severity can still be a true positive. Claim accuracy requires an
exact ordered verdict list per response. Finding accuracy uses distinct input
categories or the same verdict lists. Matrices read expected to observed. Null
denominators are undefined. Latency is a single pass, nearest rank, in ms.
