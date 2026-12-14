-- Customer DB only. Owner-created projections. No grant on raw event fields.
BEGIN;
CREATE VIEW cp_workspace_status WITH (security_barrier=true) AS
SELECT w.id, w.provider_secret IS NOT NULL AS connected,
 (SELECT count(*) FROM platform_keys k WHERE k.workspace_id=w.id AND NOT revoked) active_keys,
 (SELECT count(*) FROM platform_keys k WHERE k.workspace_id=w.id AND revoked) revoked_keys
FROM platform_workspaces w;

CREATE VIEW cp_request_metrics WITH (security_barrier=true) AS
SELECT e.tenant_id, e.created_at, e.latency_ms,
 CASE WHEN e.decision IN ('ALLOW','MODIFY','BLOCK','ESCALATE','ERROR') THEN e.decision ELSE 'UNKNOWN' END decision,
 CASE WHEN e.decision='ESCALATE' THEN NOT EXISTS (
   SELECT FROM audit_events r WHERE r.tenant_id=e.tenant_id AND r.kind='human_review'
   AND r.action->>'reviewed_request_id'=e.request_id AND r.action->>'reviewed_claim_id' IS NULL
   AND jsonb_typeof(r.action->'agree')='boolean'
 ) ELSE false END pending,
 CASE WHEN e.action->>'error_code' LIKE '%timeout' THEN 'timeout'
      WHEN e.action->>'error_code'='provider_throttled' OR e.action->>'http_status'='429' THEN 'limited'
      WHEN left(e.action->>'error_code',9)='provider_' THEN 'provider' END fault,
 CASE WHEN e.action->>'http_dispatches' ~ '^[0-9]{1,9}$' THEN (e.action->>'http_dispatches')::int END generation,
 CASE WHEN e.action->>'failed_dispatches' ~ '^[0-9]{1,9}$' THEN (e.action->>'failed_dispatches')::int END generation_failed,
 CASE WHEN e.action#>>'{usage,total_tokens}' ~ '^[0-9]{1,12}$' THEN (e.action#>>'{usage,total_tokens}')::bigint END generation_tokens,
 CASE WHEN e.action->>'provider_ms' ~ '^[0-9]{1,9}([.][0-9]+)?$' AND (e.action->>'http_dispatches')::text <> '0'
 THEN (e.action->>'provider_ms')::float8 END provider_ms,
 CASE WHEN g->>'tokens' ~ '^[0-9]{1,12}$' THEN (g->>'tokens')::bigint END evaluator_tokens,
 CASE WHEN g->>'evaluator_dispatches' ~ '^[0-9]{1,9}$' THEN (g->>'evaluator_dispatches')::int END evaluations,
 CASE WHEN g->>'failed_evaluator_dispatches' ~ '^[0-9]{1,9}$' THEN (g->>'failed_evaluator_dispatches')::int END eval_failed,
 CASE WHEN g ? 'findings' THEN g->'findings' @> '[{"verdict":"EVALUATION_FAILED"}]' END assessment_failed,
 CASE WHEN g ? 'stages' THEN g->'stages' @? '$[*] ? (@.state == "failed" && (@.name == "Final enforcement" || @.name == "Local input" || @.name == "Local output" || @.name == "Evidence retrieval"))' END enforcement_failed,
 CASE WHEN g->'stages' @> '[{"name":"Receipt availability","state":"available"}]' THEN true
 WHEN g->'stages' @> '[{"name":"Receipt availability","state":"unavailable"}]' THEN false END signing,
 CASE WHEN jsonb_typeof(g->'input_ms')='number' AND jsonb_typeof(g->'output_ms')='number' AND jsonb_typeof(g->'deterministic_ms')='number'
 AND jsonb_typeof(g->'retrieval_ms')='number' THEN (g->>'retrieval_ms')::float8+(g->>'input_ms')::float8+(g->>'output_ms')::float8+(g->>'deterministic_ms')::float8 END governance_ms
FROM audit_events e JOIN platform_workspaces w ON w.id=e.tenant_id
CROSS JOIN LATERAL (SELECT e.action->'governance' AS g) report
WHERE e.kind='request' AND coalesce(e.action->>'demo_mode','false') <> 'true'
AND coalesce(e.action->>'source','gateway') NOT IN ('synthetic','playground');

-- Global interleaved chain. Only the overall linkage signal crosses this boundary.
CREATE VIEW cp_ledger_health WITH (security_barrier=true) AS
SELECT bool_and(prev_hash=expected AND hash ~ '^[a-f0-9]{64}$') linked FROM (
 SELECT prev_hash,hash,lag(hash,1,repeat('0',64)::varchar) OVER (ORDER BY id) expected FROM audit_events
) links;
REVOKE ALL ON cp_workspace_status,cp_request_metrics,cp_ledger_health FROM PUBLIC;
-- Written only by an independent customer-side verifier. No payloads or hashes.
CREATE TABLE cp_integrity_checks (
 checked_at timestamptz NOT NULL DEFAULT now(),
 events integer NOT NULL CHECK(events BETWEEN 1 AND 10000),
 valid_chain boolean NOT NULL,
 samples integer NOT NULL CHECK(samples BETWEEN 1 AND 100),
 matched integer NOT NULL CHECK(matched BETWEEN 0 AND samples)
);
REVOKE ALL ON cp_integrity_checks FROM PUBLIC;
COMMIT;
