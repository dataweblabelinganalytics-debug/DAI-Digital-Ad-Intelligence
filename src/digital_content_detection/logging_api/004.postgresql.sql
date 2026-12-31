BEGIN;
SET LOCAL search_path TO dai_logging_v1;
CREATE TABLE IF NOT EXISTS provider_attempt (
 ws TEXT NOT NULL, id TEXT NOT NULL, rid TEXT NOT NULL,
 kind TEXT NOT NULL DEFAULT 'review' CHECK(kind='review'), review_id TEXT NOT NULL,
 event_key TEXT NOT NULL, provider TEXT NOT NULL CHECK(provider IN ('openai','gemini')),
 model TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
 ('QUEUED','IN_FLIGHT','CANCELLED','HELD','UNCERTAIN','INVALID','STALE','SUGGESTED')),
 lo BIGINT NOT NULL CHECK(lo>=0), hi BIGINT NOT NULL CHECK(hi>lo),
 cost_usd INTEGER NOT NULL DEFAULT 0 CHECK(cost_usd=0),
 payload TEXT NOT NULL,
 PRIMARY KEY(ws,id), UNIQUE(ws,event_key), UNIQUE(ws,review_id),
 FOREIGN KEY(ws,rid) REFERENCES recording(ws,id),
 FOREIGN KEY(ws,kind,review_id) REFERENCES object_store(ws,kind,id)
);
CREATE INDEX IF NOT EXISTS by_dispatch ON provider_attempt(ws,state,rid);
COMMIT;
