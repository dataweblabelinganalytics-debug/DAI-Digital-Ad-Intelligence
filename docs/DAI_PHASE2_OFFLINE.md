# DAI | Offline Phase 2

28 December 2026. AJ ne project ki v2 brief ke Phase 1 changes ke baad offline Phase 2 explicitly authorize kiya. Is release mein local analysis suggestions ko insaan verify karta hai. Output ko automatic final ad count ke roop mein use na karein.

## PowerShell se start karein

```powershell
Set-Location -LiteralPath 'P:\Media Project'
.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --port 8011
```

[Backend status](http://127.0.0.1:8011/) aur [JSON status](http://127.0.0.1:8011/api/v1) local hain. Status mein simulation false aur external_ai false check karein. Frontend alag hai. Ek hi profile ke liye ek worker chalayein. Existing 8010 demo ko stop ya modify karne ki zarurat nahi hai. Ctrl+C se apna server rokein.

- [OpenAPI](../contracts/v2/openapi.json) aur [examples](../contracts/v2/examples/) frontend handoff hain. Auth, local-only cookie, CSRF, permissions, If-Match, idempotency aur uploads [integration guide](DAI_PHASE1_INTEGRATION.md) ke same hain. Local login demo@demo.local runtime bootstrap use karta hai. Public access, external proxy aur production login support nahi hain.
- Python 3.12, FFmpeg, FFprobe aur existing project extras logging-api, dai, transcription-local use hote hain. Local speech ke liye work/models ka Faster-Whisper small snapshot use hota hai. Windows OCR ke liye installed WinRT language support chahiye. No model download. Dono enabled by default hain. Local diagnostics ke liye server launch se pehle `$env:DAI_LOCAL_ASR='0'` ya `$env:DAI_LOCAL_OCR='0'` se expensive step disable kar sakte hain. Missing components aur disabled steps job warnings mein dekhein. Disabled speech ya missing speech ko silence ka proof na maan lein.
- Offline database aur private media `work/dai/phase1/offline-analysis` mein hain. Folder ka parent existing sandbox path guard se aata hai. Simulation ka sandbox alag hai. Profile marker accidental mixing reject karta hai. Old mock records ya brands offline store mein import nahi hote. SQLite script order 001, 002, 003 hai. PostgreSQL counterparts unexecuted hain. SQLite backups ke liye maintenance guide mein sandbox ki jagah offline-analysis use karein. Media bhi independently preserve karein.
- V2 example marks mein actual recording ka media_version aur valid times bhejein. POST /submissions par server selected revisions capture karta hai. Worker overlapping selections ko group karta hai aur expensive decode se pehle SQLite write lock release karta hai. Running job restart par resume ho sakta hai. Stale revision par publication block hoti hai.
- POST /products sirf offline profile ka admin operation hai. Confirmed catalog entry ka example `{"brand_name":"Example","product_name":"Pack A","reason":"Reviewer verified the label"}` hai. Exact named product / variant ka workspace-scoped Product ID reuse hota hai. Unknown brand ya variant ke liye catalog entry mat banayein. Brand-only sponsor mein product_id null rakhein.
- GET /reviews aur GET /evidence/{id} se source time, playback, OCR, word timing, raw transcript, Roman rendering aur available match evidence inspect karein. EDIT mein complete corrected item aur selected evidence bhejein. Role, placement, category aur sentiment independent hain. Non-null sentiment ke liye named target aur support zaroori hain. Selection-only, weak graphic aur insufficient-evidence rows par blind acceptance blocked hai. Uncertain results ko review mein rakhein. Human correction, decision, proposal aur original inputs alag persist hote hain.
- Incomplete mark mein `incomplete:true` use karein. WAITING_CONTEXT par same recording ke adjacent matching saved mark ke saath old revision ko resubmit karein. Automatically next file ya unselected footage nahi padhi jati. Separate recording joins aur automatic perfect cut-off inference available nahi hain.

## Local pipeline

Source PTS aur aligned preview ke through selected frames aur audio ko recording clock par map kiya jata hai. Private analysis cache mein low-resolution frame samples, PCM, optional OCR frames, feature arrays aur sealed result hain. Sampling nominally four visual observations per second hai. Main scene ko inspect karte hue temporal boundaries, acoustic changes aur separately moving panels ke liye existing G6.1 detector reuse hota hai. Bounded stationary graphics par extra review suggestions banti hain. Logo, ordinary ticker ya news speech khud paid ad ka proof nahi hain. Supplied regions matching ke liye hints hain. Independent panels ko full-screen audio identity inherit nahi hoti.

A completed Faster-Whisper transcript must match source SHA-256, timeline, validated metadata and model. Sirf selected words use hote hain. Otherwise local CPU int8 model with VAD and word timestamps runs when available. Devanagari, Roman Hindi approximation, English and mixed text separately available hain. Roman transliteration approximate hai. Uncertain spelling ke liye source check karein. Raw recognition aur existing transcript ke results different ho sakte hain. Segment boundaries cross karne wale words omit ho sakte hain.

Only verified, non-simulated creatives participate in matching. Review separates visual-region samples, spectrum, visible text, source speech and Roman token sequence similarity. Automatic suggestions deliberately conservative hain. Exact sampled picture plus a supporting signal or a bounded overlay can suggest a prior identity. This does not prove every unsampled frame matches. Different text, duration, competing identities or weakly similar material stays in review. Changes to price, pack or small text can be missed. Same source event rerun cannot overwrite prior classified rows. A new airing gets a separate occurrence. Split, merge and changed placement need fresh evidence before reuse. No automatic sentiment, payment claim or unsupported identity.

Provider level par `DAI_PROVIDER=openai` ya `gemini` aur matching `DAI_OPENAI_MODEL` / `DAI_GEMINI_MODEL` optional settings hain. Server locally request shape aur digest prepare karta hai. Both adapters use worker_v2.json. Recorded fixture responses are decoded and checked for basis, interval, duration, schema, evidence and sentiment rules. Text-only payloads, no live transport, keys, costs or external uploads. CLIP times normalize once. Provider suggestions cannot publish independently. Live provider schema compatibility and accuracy remain untested.

## Verification

```powershell
.\.venv\Scripts\python.exe -B phase1.py --test
.\.venv\Scripts\python.exe -B phase1.py --test tests/test_logging_v2.py tests/test_offline_analysis.py
.\.venv\Scripts\python.exe -B phase1.py contract_v2
```

Last command regenerates versioned contract, worker schema and examples. Historical tests also need installed legacy optional dependencies. Private test evidence remains under [work/dai/phase2/run01](../work/dai/phase2/run01/) and [work/dai/phase1/v2-logging](../work/dai/phase1/v2-logging/). Do not send those folders to frontend or cloud.

### Real local measurements

AAJ_TAK_1HR.mp4 par selected windows mein visual and audio detector with speech and OCR disabled was compared to pre-existing G5 holdout annotations. Same source ke overlapping samples hain. Inke counts ko add na karein. The measured task is one-to-one temporal matching at intersection-over-union at least 0.5, across ad types. Only candidates with more than half their duration in known labeled time are eligible. Unknown/unreviewed time excluded. The detector never reads the evaluation labels. These are timing checks on this recording, without an independent new holdout.

| Window | Cold extraction and detector | Cached | All review candidates | Matched | Extra in scored time | Missed |
|---|---|---|---:|---:|---:|---:|
| 00:58:00 to 01:00:00 | 00:00:16 | 00:00:00 | 14 | 13 | 0 | 2 |
| 00:47:00 to 00:52:00 | 00:00:39 | 00:00:00 | 14 | 7 | 1 | 4 |
| 00:50:00 to 01:00:00 | 00:01:41 | 00:00:01 | 36 | 17 | 2 | 5 |

Times rounded to HH:MM:SS. Cold measurements cover the core detector. Replaying sealed features with the additional stationary overlay rule produced 0, 1 and 9 extra unscored graphic candidates respectively. Candidate totals include these. Scored results did not change. The 10-minute case contained two merged detections under the reference overlap diagnostic. Peak process working set for the benchmark was 183,693,312 bytes. See bench-120.json, bench-300.json, bench-600.json, panel_scored.json. No general brand, category, sentiment, language or placement accuracy claim.

AAJ_TAK.mp4 was uploaded through the offline API. Preparation took 00:04:01 on this run. The first 00:02:00 selected span with ASR disabled and local OCR enabled yielded 12 candidates in 00:01:01. An intermediate replay during source changes missed the cache. A stable 00:00:30 run with cached transcript and OCR took 00:00:21 then 00:00:02 after reopen. Same 8 proposed events, 29 words within event bounds, 20 OCR observations. Final reopen repeated both cache hits. These are unverified proposals.

An independent fresh Faster-Whisper small CPU run on 00:00:30 of the original recording with OCR took 00:07:44 during concurrent processing. It returned 15 words and OCR processed 30 frames. The pre-existing local transcript had 32 in-bound words for that interval. No manual transcript reference was available. Speed and text consistency remain important limitations. Cached results are much faster. End-to-end wall times vary with machine load and selected options.

### Synthetic and simulated checks

Separate tests cover repeated airings and replay, protected correction, a changed price / pack signal, interrupted marks, stale completion, main spots with simultaneous silent L-band and corner graphic, independent transcript and overlay identity, unassessed sentiment and both mock provider envelopes. The six CSV header test is in memory only. No Phase 3 dashboard, live ingest, production reports, hosted deployment, actual UI integration or Neon connection was performed.
