CREATE SCHEMA bunseki_recovery;
REVOKE ALL ON SCHEMA bunseki_recovery FROM PUBLIC,anon,authenticated,service_role;
CREATE TABLE bunseki_recovery.codes(
 digest text PRIMARY KEY, account integer NOT NULL REFERENCES public.users(id), issued_by integer NOT NULL REFERENCES public.users(id),
 credential_stamp text NOT NULL, issued timestamptz NOT NULL DEFAULT clock_timestamp(), expires timestamptz NOT NULL DEFAULT clock_timestamp()+interval '15 minutes',
 revoked timestamptz, used timestamptz);
CREATE UNIQUE INDEX one_live_code ON bunseki_recovery.codes(account) WHERE used IS NULL AND revoked IS NULL;
REVOKE ALL ON bunseki_recovery.codes FROM PUBLIC,anon,authenticated,service_role;
ALTER TABLE bunseki_recovery.codes ENABLE ROW LEVEL SECURITY;
