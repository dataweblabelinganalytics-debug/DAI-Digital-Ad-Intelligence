BEGIN;
SET LOCAL search_path TO dai_logging_v1;
CREATE TABLE IF NOT EXISTS taxonomy_option(
 version TEXT NOT NULL, group_name TEXT NOT NULL, code TEXT NOT NULL, label TEXT NOT NULL,
 display_order INTEGER NOT NULL, active INTEGER NOT NULL, requires_note INTEGER NOT NULL,
 PRIMARY KEY(version,group_name,code));
INSERT INTO taxonomy_option VALUES
('v2', 'scopes', 'CB', 'Commercial Break', 0, 1, 0),
('v2', 'scopes', 'ITEM', 'Single Item', 1, 1, 0),
('v2', 'scopes', 'RANGE', 'Inspect Range', 2, 1, 0),
('v2', 'positions', 'FS', 'Full Screen', 0, 1, 0),
('v2', 'positions', 'LB', 'L-Band', 1, 1, 0),
('v2', 'positions', 'INT', 'Interstitial', 2, 1, 0),
('v2', 'positions', 'VT', 'Vertical Bar / Tower', 3, 1, 0),
('v2', 'positions', 'BB', 'Bottom Bar / Aston', 4, 1, 0),
('v2', 'positions', 'IN_SCENE', 'In-Content', 5, 1, 0),
('v2', 'positions', 'RIB', 'Ribbon / Top Expand-Close', 6, 1, 0),
('v2', 'positions', 'JB', 'J-Band', 7, 1, 0),
('v2', 'positions', 'TB', 'Top Band', 8, 1, 0),
('v2', 'positions', 'SB', 'Side Band', 9, 1, 0),
('v2', 'positions', 'FR', 'Frame', 10, 1, 0),
('v2', 'positions', 'SQ', 'Squeeze-Back', 11, 1, 0),
('v2', 'positions', 'BUG', 'Corner Logo', 12, 1, 0),
('v2', 'positions', 'POP', 'Pop-Up', 13, 1, 0),
('v2', 'positions', 'SC', 'Branded Scroller', 14, 1, 0),
('v2', 'positions', 'PIP', 'Picture-in-Picture', 15, 1, 0),
('v2', 'positions', 'SPOKEN', 'Spoken', 16, 1, 0),
('v2', 'positions', 'OTHER', 'Other Position', 17, 1, 0),
('v2', 'positions', 'UNKNOWN', 'Unknown Position', 18, 1, 0),
('v2', 'surfaces', 'LAPTOP', 'Laptop', 0, 1, 0),
('v2', 'surfaces', 'STUDIO_WALL', 'Studio Wall', 1, 1, 0),
('v2', 'surfaces', 'JERSEY', 'Jersey', 2, 1, 0),
('v2', 'surfaces', 'OTHER', 'Other', 3, 1, 0),
('v2', 'types', 'SP', 'Sponsorship', 0, 1, 0),
('v2', 'types', 'PP', 'Product Placement', 1, 1, 0),
('v2', 'types', 'BM', 'Brand Mention', 2, 1, 0),
('v2', 'types', 'QR', 'QR Graphic', 3, 1, 0),
('v2', 'types', 'PR', 'Promo', 4, 1, 0),
('v2', 'types', 'ST', 'Studio Branding', 5, 1, 0),
('v2', 'types', 'OT', 'Other', 6, 1, 1),
('v2', 'types', 'UNK', 'Uncertain', 7, 1, 0),
('v2', 'ad_categories', 'PRODUCT_BRAND', 'Product Ad / Brand', 0, 1, 0),
('v2', 'ad_categories', 'GOVERNMENT', 'Government Ad', 1, 1, 0),
('v2', 'ad_categories', 'TEASER', 'Teaser (Brand Pre-Launch)', 2, 1, 0),
('v2', 'sentiments', 'POSITIVE', 'Positive', 0, 1, 0),
('v2', 'sentiments', 'NEGATIVE', 'Negative', 1, 1, 0),
('v2', 'sentiments', 'NEUTRAL', 'Neutral', 2, 1, 0)
ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS classification_revision(
 ws TEXT NOT NULL, kind TEXT NOT NULL, entity TEXT NOT NULL, revision INTEGER NOT NULL,
 rid TEXT NOT NULL, lo BIGINT NOT NULL, hi BIGINT NOT NULL, origin TEXT NOT NULL,
 placement TEXT CHECK(placement IN ('FS', 'LB', 'INT', 'VT', 'BB', 'IN_SCENE', 'RIB', 'JB', 'TB', 'SB', 'FR', 'SQ', 'BUG', 'POP', 'SC', 'PIP', 'SPOKEN', 'OTHER', 'UNKNOWN')),
 surface_code TEXT CHECK(surface_code IN ('LAPTOP', 'STUDIO_WALL', 'JERSEY', 'OTHER')),
 ad_category TEXT CHECK(ad_category IN ('PRODUCT_BRAND', 'GOVERNMENT', 'TEASER')),
 sentiment TEXT CHECK(sentiment IN ('POSITIVE', 'NEGATIVE', 'NEUTRAL')),
 sentiment_target TEXT, sentiment_evidence TEXT,
 taxonomy_version TEXT NOT NULL DEFAULT 'v2',
 PRIMARY KEY(ws,kind,entity,revision),
 FOREIGN KEY(ws,kind,entity) REFERENCES object_store(ws,kind,id),
 FOREIGN KEY(ws,rid) REFERENCES recording(ws,id),
 CHECK(hi>lo AND lo>=0),
 CHECK(surface_code IS NULL OR kind='annotation' OR placement='IN_SCENE'),
 CHECK((sentiment IS NULL AND sentiment_target IS NULL AND sentiment_evidence IS NULL) OR
       (sentiment IS NOT NULL AND sentiment_target IS NOT NULL AND sentiment_evidence IS NOT NULL
        AND length(trim(sentiment_target))>0 AND length(trim(sentiment_evidence))>0)));
CREATE TABLE IF NOT EXISTS annotation_position(
 ws TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind='annotation'), entity TEXT NOT NULL,
 revision INTEGER NOT NULL, code TEXT NOT NULL CHECK(code IN ('FS', 'LB', 'INT', 'VT', 'BB', 'IN_SCENE', 'RIB', 'JB', 'TB', 'SB', 'FR', 'SQ', 'BUG', 'POP', 'SC', 'PIP', 'SPOKEN', 'OTHER', 'UNKNOWN')),
 PRIMARY KEY(ws,kind,entity,revision,code),
 FOREIGN KEY(ws,kind,entity,revision) REFERENCES classification_revision(ws,kind,entity,revision));
CREATE INDEX IF NOT EXISTS by_placement ON classification_revision(ws,kind,placement,rid,lo,hi);
CREATE INDEX IF NOT EXISTS by_category ON classification_revision(ws,kind,ad_category,rid,lo,hi);
CREATE INDEX IF NOT EXISTS by_sentiment ON classification_revision(ws,kind,sentiment,rid,lo,hi);
COMMIT;
