-- Customer owner only. Preserve request_reservations as permanent replay tombstones.
BEGIN;
SET LOCAL lock_timeout = '3s';
SELECT 1 FROM cp_request_metrics LIMIT 0;
CREATE TABLE cp_admissions (
 workspace text NOT NULL, rid text NOT NULL, account text NOT NULL, credential text NOT NULL,
 provider text NOT NULL, started timestamptz NOT NULL DEFAULT clock_timestamp(),
 generation integer NOT NULL CHECK(generation>0), evaluator integer NOT NULL CHECK(evaluator>=0),
 outcome text CHECK(outcome IN ('ok','failed','interrupted')), finished timestamptz,
 PRIMARY KEY(workspace,rid), CHECK ((finished IS NULL)=(outcome IS NULL))
);
CREATE INDEX cp_admit_ws ON cp_admissions(workspace,started DESC);
CREATE INDEX cp_admit_actor ON cp_admissions(account,started DESC);
CREATE INDEX cp_admit_key ON cp_admissions(credential,started DESC);
CREATE INDEX cp_admit_age ON cp_admissions(started);
CREATE TABLE cp_failures (
 hour timestamptz NOT NULL, status integer NOT NULL CHECK(status BETWEEN 400 AND 599),
 total bigint NOT NULL DEFAULT 1,PRIMARY KEY(hour,status)
);
-- Freeze the last legacy ID while writers are drained. Missing new proofs must fail closed.
LOCK TABLE audit_events IN SHARE MODE;
CREATE TABLE cp_receipt_cutover (
 singleton boolean PRIMARY KEY CHECK(singleton), legacy_through bigint NOT NULL CHECK(legacy_through>=0)
);
INSERT INTO cp_receipt_cutover SELECT true,coalesce(max(id),0) FROM audit_events;
CREATE TABLE cp_signed_receipts (
 event_id bigint PRIMARY KEY REFERENCES audit_events(id), receipt jsonb NOT NULL
);
CREATE INDEX cp_recent_requests ON audit_events(created_at DESC,tenant_id) WHERE kind='request';
CREATE INDEX cp_pending_review ON audit_events(tenant_id,(action->>'reviewed_request_id'))
 WHERE kind='human_review';
CREATE INDEX cp_request_lookup ON audit_events(tenant_id,request_id,id) WHERE kind='request';
REVOKE ALL ON cp_admissions,cp_failures,cp_signed_receipts,cp_receipt_cutover FROM PUBLIC;
COMMIT;
