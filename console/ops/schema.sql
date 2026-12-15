-- Apply once as the owner of a dedicated, empty operations database.
BEGIN;
CREATE SCHEMA ops;
REVOKE ALL ON SCHEMA ops FROM PUBLIC;
CREATE TABLE ops.staff (
 id uuid PRIMARY KEY,
 email text NOT NULL UNIQUE CHECK (email = lower(email)),
 role text NOT NULL CHECK (role IN ('viewer','support','provisioning_admin','security_admin')),
 state text NOT NULL CHECK (state IN ('pending','enrolling','active','suspended')),
 revision integer NOT NULL DEFAULT 1,
 password_hash text,
 factor bytea,
 last_step bigint NOT NULL DEFAULT -1,
 ticket text UNIQUE,
 deadline bigint,
 CHECK (state <> 'active' OR (password_hash IS NOT NULL AND factor IS NOT NULL AND ticket IS NULL))
);
CREATE TABLE ops.sessions (
 id uuid PRIMARY KEY,
 staff_id uuid NOT NULL REFERENCES ops.staff,
 digest text UNIQUE NOT NULL,
 issued bigint NOT NULL,
 touched bigint NOT NULL
);
CREATE INDEX ON ops.sessions(staff_id);
CREATE TABLE ops.throttle (
 bucket text PRIMARY KEY,
 hits integer NOT NULL,
 until_time bigint NOT NULL
);
CREATE TABLE ops.audit (
 seq bigint PRIMARY KEY,
 recorded bigint NOT NULL,
 actor text NOT NULL,
 action text NOT NULL,
 subject text NOT NULL,
 reason text NOT NULL,
 previous text NOT NULL,
 hash text UNIQUE NOT NULL
);
CREATE FUNCTION ops.immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Append only'; END
$$;
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON ops.audit
FOR EACH STATEMENT EXECUTE FUNCTION ops.immutable();
REVOKE ALL ON ALL TABLES IN SCHEMA ops FROM PUBLIC;
COMMIT;
