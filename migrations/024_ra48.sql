BEGIN;
CREATE TABLE ra48.lessons(
 lesson smallint PRIMARY KEY CHECK(lesson IN (1,2)),
 opened timestamptz NOT NULL DEFAULT clock_timestamp(),
 teacher integer NOT NULL REFERENCES public.users,
 version text NOT NULL
);
CREATE TABLE ra48.progress(
 uid integer REFERENCES ra48.members, lesson smallint REFERENCES ra48.lessons,
 step integer NOT NULL DEFAULT 0, failures integer NOT NULL DEFAULT 0,
 streak integer NOT NULL DEFAULT 0, transfer boolean NOT NULL DEFAULT false,
 transferred boolean NOT NULL DEFAULT false, guided boolean NOT NULL DEFAULT false,
 finished boolean NOT NULL DEFAULT false, revision integer NOT NULL DEFAULT 0,
 last_seen timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(uid,lesson)
);
CREATE TABLE ra48.learning(
 id bigserial PRIMARY KEY, uid integer NOT NULL, lesson smallint NOT NULL,
 revision integer NOT NULL, version text NOT NULL, skill text NOT NULL, task text NOT NULL,
 answer smallint CHECK(answer BETWEEN 0 AND 2), correct boolean, hypothesis text,
 aid_before integer NOT NULL, aid_after integer NOT NULL, autonomous boolean NOT NULL,
 active_seconds integer NOT NULL CHECK(active_seconds BETWEEN 0 AND 90),
 intervention text, teacher integer REFERENCES public.users,
 stamp timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(uid,lesson) REFERENCES ra48.progress, UNIQUE(uid,lesson,revision)
);
CREATE VIEW ra48.authorized_learning AS
 SELECT l.* FROM ra48.learning l WHERE
 (SELECT d.accepted FROM ra48.decisions d WHERE d.uid=l.uid ORDER BY d.id DESC LIMIT 1) IS TRUE;
REVOKE ALL ON ra48.lessons,ra48.progress,ra48.learning,ra48.authorized_learning FROM PUBLIC;
COMMIT;
