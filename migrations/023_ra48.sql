BEGIN;
CREATE SCHEMA ra48;
REVOKE ALL ON SCHEMA ra48 FROM PUBLIC;
CREATE TABLE ra48.study (
 version text PRIMARY KEY CHECK(version='RA48-v1'),
 period bigint NOT NULL REFERENCES public.academic_periods,
 course bigint NOT NULL, parallel bigint NOT NULL, cohort bigint NOT NULL UNIQUE,
 bank text NOT NULL, phase text NOT NULL DEFAULT 'CERRADO'
 CHECK(phase IN ('CERRADO','PRE','INTERVENCION','POST','FIN')),
 FOREIGN KEY(course,period) REFERENCES public.courses(id,academic_period_id),
 FOREIGN KEY(cohort,parallel,course) REFERENCES public.cohorts(id,parallel_id,course_id)
);
CREATE TABLE ra48.members (
 uid integer PRIMARY KEY REFERENCES public.users, enrollment bigint UNIQUE NOT NULL REFERENCES public.enrollments,
 version text NOT NULL REFERENCES ra48.study, provenance text NOT NULL
);
CREATE TABLE ra48.events (
 id bigserial PRIMARY KEY, actor integer NOT NULL REFERENCES public.users,
 event text NOT NULL, detail text NOT NULL, stamp timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE ra48.decisions (
 id bigserial PRIMARY KEY, uid integer NOT NULL REFERENCES ra48.members,
 accepted boolean NOT NULL, document text NOT NULL, stamp timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE ra48.results (
 attempt bigint PRIMARY KEY REFERENCES public.assessment_attempts,
 uid integer NOT NULL REFERENCES ra48.members, moment text NOT NULL CHECK(moment IN ('PRE','POST')),
 revision bigint NOT NULL DEFAULT 0, scores jsonb, omissions integer, confirmed boolean NOT NULL DEFAULT false,
 UNIQUE(uid,moment)
);
CREATE UNIQUE INDEX ra48_single ON public.assessment_attempts(user_id,source_key)
 WHERE source_key IN ('RA48-v1:PRE','RA48-v1:POST');
CREATE VIEW ra48.authorized_results AS
 SELECT r.* FROM ra48.results r WHERE r.scores IS NOT NULL AND
 (SELECT d.accepted FROM ra48.decisions d WHERE d.uid=r.uid ORDER BY d.id DESC LIMIT 1) IS TRUE;
REVOKE ALL ON ALL TABLES IN SCHEMA ra48 FROM PUBLIC;
COMMIT;
