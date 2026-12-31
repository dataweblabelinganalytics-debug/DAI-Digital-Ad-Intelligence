BEGIN;
CREATE SCHEMA IF NOT EXISTS dai_logging_v1;
SET LOCAL search_path TO dai_logging_v1;
CREATE TABLE IF NOT EXISTS workspace(id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS membership(
 ws TEXT REFERENCES workspace(id), uid TEXT NOT NULL, role TEXT NOT NULL,
 PRIMARY KEY(ws,uid));
CREATE TABLE IF NOT EXISTS recording(
 ws TEXT REFERENCES workspace(id), id TEXT NOT NULL, source_id TEXT NOT NULL,
 state TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(ws,id));
CREATE TABLE IF NOT EXISTS assignment(
 ws TEXT, rid TEXT, uid TEXT,
 PRIMARY KEY(ws,rid,uid), FOREIGN KEY(ws,rid) REFERENCES recording(ws,id),
 FOREIGN KEY(ws,uid) REFERENCES membership(ws,uid));
CREATE TABLE IF NOT EXISTS object_store(
 ws TEXT REFERENCES workspace(id), kind TEXT, id TEXT, rid TEXT,
 state TEXT, revision INTEGER NOT NULL, lo BIGINT, hi BIGINT, payload TEXT NOT NULL,
 PRIMARY KEY(ws,kind,id), FOREIGN KEY(ws,rid) REFERENCES recording(ws,id),
 CHECK((lo IS NULL AND hi IS NULL) OR (lo IS NOT NULL AND hi IS NOT NULL AND lo>=0 AND hi>lo)));
CREATE INDEX IF NOT EXISTS by_interval ON object_store(ws,rid,kind,lo,hi);
CREATE INDEX IF NOT EXISTS by_queue ON object_store(kind,state,ws,rid);
CREATE INDEX IF NOT EXISTS by_source_state ON recording(ws,source_id,state);
CREATE TABLE IF NOT EXISTS audit(
 event TEXT PRIMARY KEY, ws TEXT REFERENCES workspace(id), actor TEXT NOT NULL, instant TEXT NOT NULL,
 kind TEXT NOT NULL, entity TEXT NOT NULL, revision INTEGER NOT NULL, snapshot TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS replay(
 ws TEXT, actor TEXT, op TEXT, token TEXT, fingerprint TEXT NOT NULL,
 status INTEGER NOT NULL, result TEXT NOT NULL, rid TEXT,
 PRIMARY KEY(ws,actor,op,token), FOREIGN KEY(ws,actor) REFERENCES membership(ws,uid),
 FOREIGN KEY(ws,rid) REFERENCES recording(ws,id));
CREATE TABLE IF NOT EXISTS login(
 token TEXT PRIMARY KEY, ws TEXT, uid TEXT, csrf TEXT NOT NULL, expires BIGINT NOT NULL,
 FOREIGN KEY(ws,uid) REFERENCES membership(ws,uid));

COMMIT;
