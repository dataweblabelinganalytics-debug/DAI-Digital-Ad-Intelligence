# Exact Excel schema — expressreport

Keep these 32 columns in order. Null => blank Excel cell; preserve null reasons in audit. AI keys snake_case; Python derives non-AI columns. Definitions below are proposed MVP rules, not a supplied Nielsen taxonomy.

| # | Exact header | Owner | Rule |
|---:|---|---|---|
| 1 | Sr No | Python | Sequential after stable chronological sorting |
| 2 | Channel Name | Config | Verified source/channel metadata, not guessed |
| 3 | Content Type | AI | News / Discussion / Interview / Education / Entertainment / Sports / Gaming / Review / Vlog / Commercial / Promo / Other / Unknown (provisional) |
| 4 | Commercial | AI | Integer 1 or 0 when evidence supports; null if uncertain |
| 5 | Promo | AI | Integer 1 or 0 when evidence supports; null if uncertain |
| 6 | Brand Name | AI | Explicit advertised brand(s); not an ordinary content mention; null if absent |
| 7 | Product Name | AI | Explicit advertised product(s); no invention |
| 8 | Channel Code | Config | User-provided stable source/channel identifier |
| 9 | Week | Python | ISO week from actual Program Date; null if unknown |
| 10 | Week Day | Python | English weekday from actual Program Date |
| 11 | Program Date | Python/metadata | Actual broadcast programme date, not processing date |
| 12 | Channel Language | Config/Python | Configured source/channel language preferred; detected spoken language is separately stored, not silently substituted |
| 13 | Program Name | Config/AI | Programme schedule/metadata preferred; AI only if explicitly spoken or otherwise supplied as text evidence |
| 14 | Story | AI | Concise principal content topic/event; null if not applicable |
| 15 | Sub-Story | AI | Evidence-supported distinct angle; null if none |
| 16 | Story Genre | AI | Approved taxonomy when available; provisional descriptive genre or null |
| 17 | Sub-Story Genre | AI | Approved taxonomy when available; provisional or null |
| 18 | Sub-Story Category | AI | Approved taxonomy when available; provisional or null |
| 19 | Program Start Time | Python/metadata | Verified parent programme start; not clip start |
| 20 | Clip Start Time | Python/AI proposal | Resolved exact local offset; formatted HH:MM:SS |
| 21 | Program End Time | Python/metadata | Verified parent programme end; null if unknown |
| 22 | Clip End Time | Python/AI proposal | Resolved exact local offset; formatted HH:MM:SS |
| 23 | Duration (HH:MM:SS) | Python | Difference of rounded shared display boundaries |
| 24 | Duration (seconds) | Python | Integer seconds consistent with displayed time/duration |
| 25 | Geography | AI | Explicit location relevant to story; no inferred country/city |
| 26 | Story Format | AI | Evidence-supported format e.g. interview/report; provisional/null |
| 27 | LIVE status | AI | Live/Recorded only with explicit relevant evidence; otherwise null; not inferred from file type |
| 28 | Telecast Format | AI/config | Approved taxonomy pending; no guessing (e.g. repeat/original cannot be proven from transcript alone) |
| 29 | Personality | AI | Named persons discussed or explicitly identified in text, not guessed from voice |
| 30 | Guest | AI | Named guests explicitly identified as guests; not every named person |
| 31 | Anchor | Deferred | Always blank in MVP |
| 32 | Reporter | Deferred | Always blank in MVP |

Array values (brand, product, geography, personality, guest) are normalized arrays internally; Excel serialize stable unique values with `; ` separator. If absence is known for an applicable list, use []; unknown/not applicable use null and audit reason. Keep named spelling faithful to evidence. Distinguish programme context from per-clip evidence. Do not populate story fields for non-editorial ads/promos unless user later defines such rules. Never infer real-world channel identity or dates from visual content sent to AI; no video is sent.

## Platform-independent mapping
The workbook is the first report adapter, not the core schema. For YouTube/social/other digital sources use verified source or channel metadata in legacy Channel fields; Program Name may be the supplied video/episode title, otherwise null. Program Date and Program Start/End use verified parent content metadata when applicable; never use file creation or processing time as an unverified publication/telecast date. Story and Sub-Story represent the main topic and meaningful subordinate topic for non-news content. Telecast Format may be blank for non-TV content; do not force TV categories. Banner/logo appearances cannot be inferred from transcript. Keep future independent tracks separate; MVP exports main speech-derived timeline only.
