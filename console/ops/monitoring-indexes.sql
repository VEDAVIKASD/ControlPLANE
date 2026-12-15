-- Optional local staff-owner upgrade. No permissions or new staff tables.
BEGIN;
SET LOCAL lock_timeout='3s';
CREATE INDEX ops_incident_history ON ops.audit(subject,seq) WHERE action LIKE 'incident.%';
CREATE INDEX ops_action_recent ON ops.audit(action,seq DESC);
CREATE INDEX ops_incident_rule ON ops.audit(((reason::jsonb)->>'rule'),seq DESC) WHERE action='incident.open';
COMMIT;
