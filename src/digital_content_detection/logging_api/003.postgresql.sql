BEGIN;
SET LOCAL search_path TO dai_logging_v1;
CREATE TABLE IF NOT EXISTS processing_profile(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 mode TEXT NOT NULL CHECK(mode IN ('LOCAL','MOCK')));
COMMIT;
