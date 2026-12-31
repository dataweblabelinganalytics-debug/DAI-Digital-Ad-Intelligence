BEGIN;
SET LOCAL search_path TO dai_logging_v1;
CREATE TABLE IF NOT EXISTS media_asset(
 ws TEXT REFERENCES workspace(id), digest TEXT NOT NULL, size_bytes BIGINT NOT NULL,
 PRIMARY KEY(ws,digest));
CREATE TABLE IF NOT EXISTS media_revision(
 ws TEXT NOT NULL, version TEXT NOT NULL, rid TEXT NOT NULL, digest TEXT NOT NULL,
 previous_version TEXT, PRIMARY KEY(ws,version), UNIQUE(ws,rid),
 FOREIGN KEY(ws,rid) REFERENCES recording(ws,id), FOREIGN KEY(ws,digest) REFERENCES media_asset(ws,digest));
CREATE TABLE IF NOT EXISTS library_file(
 ws TEXT NOT NULL, storage TEXT NOT NULL, relative_key TEXT NOT NULL, stamp TEXT NOT NULL,
 version TEXT, state TEXT NOT NULL, reason TEXT, last_seen TEXT NOT NULL,
 PRIMARY KEY(ws,storage,relative_key), FOREIGN KEY(ws,version) REFERENCES media_revision(ws,version));
CREATE INDEX IF NOT EXISTS media_by_content ON media_revision(ws,digest);
CREATE INDEX IF NOT EXISTS files_by_version ON library_file(ws,version,state);
CREATE TABLE IF NOT EXISTS library_scan(
 ws TEXT REFERENCES workspace(id), storage TEXT, payload TEXT NOT NULL, PRIMARY KEY(ws,storage));
CREATE TABLE IF NOT EXISTS folder_rule(
 ws TEXT REFERENCES workspace(id), storage TEXT, folder TEXT, payload TEXT NOT NULL, PRIMARY KEY(ws,storage,folder));
CREATE TABLE IF NOT EXISTS qc_link(
 ws TEXT NOT NULL, child TEXT NOT NULL, parent TEXT NOT NULL, relation TEXT NOT NULL,
 kind TEXT NOT NULL DEFAULT 'review' CHECK(kind='review'), payload TEXT NOT NULL,
 PRIMARY KEY(ws,child,parent), FOREIGN KEY(ws,kind,child) REFERENCES object_store(ws,kind,id),
 FOREIGN KEY(ws,kind,parent) REFERENCES object_store(ws,kind,id));
CREATE TABLE IF NOT EXISTS qc_draft(
 ws TEXT NOT NULL, actor TEXT NOT NULL, rid TEXT NOT NULL, item TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(ws,actor,rid,item), FOREIGN KEY(ws,rid) REFERENCES recording(ws,id),
 FOREIGN KEY(ws,actor) REFERENCES membership(ws,uid));
CREATE TABLE IF NOT EXISTS airing_part(
 ws TEXT NOT NULL, occurrence TEXT NOT NULL, rid TEXT NOT NULL, mark TEXT NOT NULL, lo BIGINT, hi BIGINT,
 kind TEXT NOT NULL DEFAULT 'occurrence' CHECK(kind='occurrence'),
 PRIMARY KEY(ws,occurrence,rid,mark), UNIQUE(ws,mark),
 FOREIGN KEY(ws,kind,occurrence) REFERENCES object_store(ws,kind,id),
 FOREIGN KEY(ws,rid) REFERENCES recording(ws,id), CHECK(hi>lo AND lo>=0));
CREATE INDEX IF NOT EXISTS qc_queue ON object_store(ws,kind,state,rid,lo,id);
COMMIT;
