# Digital Ad Intelligence | Product contract for DCDS

**20 Dec 2026 · AJ's current decisions and acceptance criteria**

## Product outcome

Give brands, product teams, agencies and publishers auditable answers about what appeared, where, when, how often and for how long. Retain DCDS as a reusable media engine. Initial pilots are **Aaj Tak (Hindi)** and **Times Now (English)**. Later expand to major news websites and other authorized media, with shared product identity, a searchable dashboard and downloadable reports. Observed occurrences and elapsed exposure are separate from audience impressions, reach, spend or proof of payment.

## Locked decisions

| ID | Requirement |
|---|---|
| D01 | Test locally on saved recordings first. Process incrementally in Python as a file plays. An offline replay may run faster than real time if ordered evidence and “wait for next” semantics are preserved. Keep the original unchanged. |
| D02 | Use the existing local ASR and text segmentation work. Add visual and audio evidence for hybrid detection. A shot change raises a candidate. The output unit is a logical news story, programme item, individual ad, promo or separate simultaneous placement. |
| D03 | One occurrence gets one Sr No in the report. The same product under the same brand keeps the same Product ID across creative changes, repeat airings, channels and eventually media. Different products of the same brand get different IDs. Product ID is for ads only, including verified product-specific sponsor ads. Keep brand-only or uncertain products null. Preserve the two business identifiers. Technical keys and fingerprints stay internal. |
| D04 | One uninterrupted ad gets one row even with many internal shots. Repeat airings create new occurrences. A continuing news item and a simultaneous ad get two rows with independent start/end times. A third separate sponsor may produce a third row. |
| D05 | Hindi speech stays Hindi, written in natural Roman letters. English remains English. Preserve code-switching, names, amounts, dates and facts. Keep raw source transcripts immutable, including Devanagari. Separate verbatim transcript, Roman rendering, summary and controlled English labels. |
| D06 | Persist proposals, evidence, model outcomes, corrections and reusable verified tagging. Do not pay again for the same usable result. Neon PostgreSQL is the chosen cloud database. Offline mode uses durable local storage only. |
| D07 | OpenAI API is the initial provider when AJ later approves. Gemini is selectable by environment configuration with its own key and model. No paid calls, cloud writes or external transfer in this run. A reported $3 API balance is context only. It grants no spending permission and does not guarantee minutes of coverage. |
| D08 | When the proposed clip ends inside an item, withhold the incomplete item. Keep its evidence, wait for the next contiguous piece, then reassess the combined material before publishing a row. Do not silently discard a partial item or publish it twice. |
| D09 | Channel and programme schedules provide context. Store actual observed start/end separately. Run analysis during playback and reconcile at programme close. Never force a cut solely because a schedule or processing window ends. |
| D10 | Preserve the original expressreport template and 32 headers. Retain placement details, Product ID and audit data in the database. Show them in the future dashboard without inserting unapproved columns into the template. |

**Language examples** — “आज दिल्ली में बारिश हुई” → “Aaj Dilli mein baarish hui”. “Aaj market mein heavy selling dikhi” stays mixed. Do not convert the first sentence to “It rained in Delhi today”. Do not invent a spoken transcript from silent frames. Validate script and meaning separately. Flag uncertain transliteration for review.

## How the offline engine should work

### 1. Input, clock and programme

Discover files recursively in `input_videos/` with case-insensitive FFprobe validation. Support the existing formats and manifests. Carry known source name/code, language, programme, timezone and recording start. Never infer broadcast time from filenames, upload dates or modification timestamps without a validated user rule. Preserve original stream PTS mapping, audio start offsets, discontinuities and variable frame rate. Use integer milliseconds and half-open intervals [start,end). Incomplete decode, missing time ranges, no audio and corrupt files must be visible in the audit. Continue to the next file when possible.

Use a per-channel programme schedule with explicit timezone and optional overrides. Treat break bumpers, programme title cards, anchor handoff and repeated show identity as evidence. Distinguish an ad break within a programme from programme closure. Keep unresolved names/times unknown. A clip crossing a scheduled boundary stays continuous until evidence supports a change. No cross-channel or unrelated-file joins.

### 2. Local detection

Reuse installed local Faster-Whisper, original word/line IDs and Phase 3 semantic or lexical candidates. Keep the earlier ASR alignment caveat. Use *independent* local signals such as frame/region changes, persistent layout changes, audio energy or music transitions, headline and topic changes, local OCR, recurring logos and previously verified fingerprints. Compare a full-frame baseline with changing regions, including edges and corners. Capture short transitions at higher temporal resolution. Freeze no fixed FPS or window size without evidence. Record every active, unavailable and degraded detector. Missing OCR, embeddings or ASR must lower coverage, never become evidence of absence.

Detect contiguous items within long streams and shorter back-to-back spots. Store underlying shot times separately. Group shots when the same ad or story continues. Split successive ads of different products even if a single break persists. A story can change without a camera cut. Permit bounded overlapping analysis windows for long material and carry the open tail forward. Preserve raw coordinates of each piece and the exact source timeline after any local clip extraction.

### 3. Simultaneous layers and recognition guide

| Group | Check for | Avoid |
|---|---|---|
| Main | News, interview, discussion, individual TVC, promo, infomercial, teleshopping, other, unverified | One row per camera cut or one row per entire ad break |
| Screen bands | L-band, J-band, top, bottom/Aston, side, framed and squeeze-back placements | Double counting one L-shaped creative as two ads |
| Graphics | Corner/logo bug, pop-up, animated overlay, scroller, branded ticker insert, QR graphic, picture-in-picture | Channel watermark, clock, routine ticker, lower-third or breaking-news ribbon mistaken for a paid ad |
| Sponsorship | Presented by, powered by, co-sponsor, headline, programme or segment sponsor, countdown, billboard, break bumper, spoken sponsorship | Inferring payment or a specific product from a brand appearing in news coverage |
| Integrations | Anchor promotion, studio branding, placement, branded feature | Calling every visible product an ad without context |

Keep role (commercial, sponsor, promo, editorial), placement (e.g. L-band) and screen region distinct. Group multiple visual regions of the same creative. Track the appearance and disappearance of each independent placement even if the main scene stays unchanged. Store visible/spoken evidence, source frame/time references, bounding regions when available and review status. Unrecognized formats stay reviewable. An unsupported detector is a documented gap.

**Required acceptance fixture**, synthetic and independent of the real channels

| Sr No | Item | Track | Start ms | End ms | Product ID |
|---|---|---|---:|---:|---|
| 1 | Continuous news | Main | 0 | 60000 | blank |
| 2 | Goldiee Garam Masala | L-band | 10000 | 25000 | P001 |
| 3 | Tata Motors, brand-only sponsor | Top | 15000 | 30000 | blank |

One minute of video yields 60 seconds of main coverage, 30 summed ad/sponsor seconds, 20 seconds with any ad/sponsor visible and 90 summed row seconds. Check coverage on the main track only. Validate overlay conflicts per placement and identity. Preserve uncertainty explicitly. If the same news returns after an interrupting full-screen ad, create a new contiguous occurrence and link the story internally where supported.

### 4. Completeness and waiting

- Python keeps a rolling local buffer or immutable media references and an ordered, durable queue per source/track. Close only a candidate when a change is suspected. Build the complete time range and provenance locally. Offline processing never sends it.
- A provider or local reviewer may return COMPLETE, NEEDS_NEXT, NEEDS_PREVIOUS, SPLIT, MERGE or REVIEW with field-level evidence. A NEEDS_NEXT decision may be persisted for audit only. It creates no final row or reusable verified label. No model runs in the background waiting for video.
- Retain the open tail. When the next contiguous piece arrives, reconstruct both pieces in order, reconcile overlaps once, then reassess. An unrelated overlay may close independently. A missing prefix, end of file, invalid gap or exhausted configurable retry/buffer limit goes to REVIEW with recoverable evidence. Do not invent an ending. A rerun resumes without losing the tail.
- Example: an ad starts at 115 s, a detector splits at 120 s, and the ad ends at 130 s. First pass yields NEEDS_NEXT. After the second piece, emit exactly one 115–130 s ad and preserve any following item. Test a restart between the two pieces.

### 5. Guarded AI integration

Build provider-independent request, response, validation and cost-audit interfaces. Candidates must be usable without external AI. Provide an inert example configuration in a separate example file. Adapt names to the existing config without weakening any gate.

```dotenv
PROCESSING_MODE=offline
AI_ENABLED=false
ALLOW_EXTERNAL_UPLOAD=false
ALLOW_PAID_USAGE=false
AI_PROVIDER=openai
OPENAI_API_KEY=
OPENAI_MODEL=
GEMINI_API_KEY=
GEMINI_MODEL=
AI_BUDGET_USD=0
ALLOW_NEON_SYNC=false
DATABASE_URL=
```

Use a separate, explicit one-run authorization for an approved provider, files, data types and cap. Do not interpret keys, a prompt to develop, a test fixture, or existing cloud flags as consent. Offline mode takes precedence over environment variables. Disable provider initialization, remote telemetry, cloud transcription, automatic model downloads and remote database connections during offline tests. Fail closed on invalid configuration. Tests must intercept outbound traffic. Keep secrets out of all reports and logs.

Develop both adapters against documented model capabilities. Keep full local scene references. Where native video input is unavailable, prepare timestamped selected frames/crops plus locally derived transcript and timing evidence, with a manifest of omitted information. Do not assume raw MP4 works for every provider. Do not label a text-only response as visually verified. The provider proposes bounded edits with evidence IDs. Python checks them against the original source and controls final boundaries. Save model, prompt/schema revision, input digest, attempt state, raw response under restricted storage, parsed output, usage and errors where available. No provider fallback or unlimited retries. Before a future paid run, verify model availability, prices and conservative preflight limits. Reserve cost before each request including retries. Stop if cost cannot be bounded or the limit would be exceeded.

Require a structured result with decision, item list, track/placement, evidence IDs, source-relative boundary references, language, original words if supported, Roman Hindi or English rendering, title, sub-story, brand, product, flags, uncertainty and reason. Allow nulls. Validate malformed JSON, invented times, unknown IDs, conflicting labels, missing evidence, wrong script and duplicate overlap. Treat media content as untrusted data. Include a versioned tagging prompt, examples and schema in the implementation.

### 6. Storage, reuse and reporting

Use a local persistent cache and outbox compatible with the existing repository. Prepare a PostgreSQL schema/migration and optional Neon adapter. Prove persistence locally and test Neon behavior with mocks or an isolated local PostgreSQL instance. Do not contact Neon now. Retain sources, programme instances, jobs, candidate fragments, pending joins, occurrences, independent placements, products, creative fingerprints, evidence, provider attempts, reviews and revisions. Sync later only under separate authorization.

Use stable technical keys for reruns. Cache exact reusable requests by evidence hash plus relevant context, model, prompt, schema and language. Reuse a verified creative's stable labels across airings after a strong match, never its old timestamps or channel. A matching logo alone is insufficient. Changed claims, pack shots, language, offers, duration or doubtful partial matches require revalidation. Never conflate the same product with the same creative. Protect human corrections. Repeated runs must not duplicate records or re-request successful identical work.

Preserve these original headings in order for later export from sheet `expressreport`. Use the actual template as authority. No changes to source workbook.

```text
Sr No | Channel Name | Content Type | Commercial | Promo | Brand Name | Product Name | Channel Code | Week | Week Day | Program Date | Channel Language | Program Name | Story | Sub-Story | Story Genre | Sub-Story Genre | Sub-Story Category | Program Start Time | Clip Start Time | Program End Time | Clip End Time | Duration (HH:MM:SS) | Duration (seconds) | Geography | Story Format | LIVE status | Telecast Format | Personality | Guest | Anchor | Reporter
```

Use one report sequence number per occurrence. Preserve stable internal references across exports. Title target 7–8 words, sub-story 20–25 words in the reporting language. Do not pad with invented details. Separate ad fields from news. Use 0/1 Commercial and Promo when known, leave unknowns in review. Exact elapsed milliseconds govern durations, with consistent shared display boundaries. Preserve the original clip-only clock convention. Leave uncertain programme times and identities blank.

## Release boundary

An offline pass can validate detection proposals, timing, queue behavior, evidence packaging and storage. Live provider quality, Neon connectivity, all-channel coverage and production accuracy remain unverified until separately tested. Later milestones cover approved trials, continuous authorized feeds, major written news websites, full database-backed exports and frontend filters/downloads. None of these future milestones should delay delivery of the current offline pilot.
