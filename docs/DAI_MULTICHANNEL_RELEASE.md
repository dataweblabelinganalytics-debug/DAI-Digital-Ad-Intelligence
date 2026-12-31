# DAI Multichannel Milestone · Final Release Report

Date: 2026-12-30 (local project time)
Status: Phases 1–3 implemented and locally verified, with the Large V3 resource limitation below.

## What shipped

- Workspace scoped multi-platform/channel recording library, nested folder discovery, rescan, fingerprint and revision handling, metadata assignment and import health.
- Three-screen local studio: Recordings, QC queue and review/logging workspace; existing `/desk/` remains available. Saved marks remain separate from explicit offline submission. Drafts, bounded inspect playback, range controls, field history, review actions, split/merge links, and cross-recording airing links are integrated.
- Additive SQLite migration 005 and PostgreSQL-compatible migration. Local operations are active; PostgreSQL/Neon, cloud media and external OCR/AI adapters remain inactive.
- Reports retain RAW proposals and produce After QC outcomes/history on the existing workbook template. CSV support, stable IDs, HH:MM:SS formatting and split/merge provenance remain available.
- One-click Windows launcher and safe stop command. Existing G6.1 detector was not changed.

## Data and migration evidence

- Six input MP4s scanned and registered. Total duration is 05:02:08. Aaj Tak and Times Now folder/name assignments and 2026-12-29 times are marked inferred; confirm broadcast metadata in the UI before treating those clock values as verified. Two standalone Aaj Tak recordings have no assigned date.
- Working profile retains its existing proposals and decisions: 69 Python proposals, 3 approved, 37 corrected, 29 rejected, 0 pending; 40 verified occurrences, 31 stored creatives and 4 stored reports. The baseline review database was backed up before migration. An isolated restore matched original row hashes, scanned six files on first pass and zero changes on the second. SQL rollback rehearsal and isolated migrations passed.
- Original video, Excel template and G6.1 engine hashes match `protected.json`; original operator profile/report data hashes match the pre-run baseline. Testing and browser verification used a disposable restore. No test decision was written into the working profile.

## Tests and browser checks

- Final full project regression: **244 passed**, 275.27 s; zero reported failures, errors or skips. Result: `work/dai/multi-20261230/release.xml` / `release.log`.
- Dedicated multichannel acceptance: **10 passed** in `accept4.log`; the follow-up nested-parent gate test also passed after the last guard change. Parent-child overlays need a verified overlapping parent, and a parent cannot be reopened while a linked child remains active. Independent QA read the final gate and found no blocker.
- Browser exercised disposable restored data at desktop width: recordings/import health, filtered QC queue, review workspace/player and overlay. Screenshots: `recordings-live.png`, `qc-live.png`, `workspace-live.png`, `overlay-live.png`, `imports-live.png` in the same evidence folder. Existing saved decisions were viewed but not changed.
- RAW and After QC Excel/CSV reopened on isolated data. Counts and history matched stored records, rejected items remained available and original report template hash stayed unchanged.

## Selective Whisper evidence and limit

Whisper Large V3 is retained locally (int8 CPU). Registration, discovery, startup, open/play, mark save and report requests did not trigger ASR. Test A registered a one-hour input with zero model loads and zero ASR files. Actual Large V3 ran on selected source intervals only: Times Now 00:00:10–00:00:16 completed 00:00:06 with 96,000 samples, 9 words, 49.88 s inference and 61 s job wall time. For Aaj Tak 00:10:00–00:15:00, two guarded runs sealed only 00:00:36 and 00:00:24 (five 12-second chunks, 60 seconds of actual speech coverage total) then paused safely for insufficient memory/timeout. The 5-minute selection was therefore **not completed by real Large V3**. These inference calls took about 360 s in aggregate for those 60 seconds of audio. Saved seals survived resume/restart.

The isolated ASR-spy harness separately exercised 5-minute selected audio boundaries and 8-minute overlap union math, plus same-range replay and registration-no-analysis. That verifies routing/coverage arithmetic and decode interval selection, not transcription quality. Actual Large V3 cache replay reused the sealed 00:10:00–00:11:00 coverage with zero new model processing; repeated submission sent zero new packets. Cache/union manifests are in `trace.jsonl` and `real-reuse.json`. No complete recording was transcribed. The resource-limited 5-minute test remains a runtime limitation for this host; the operator can continue from the saved guarded checkpoint when resources permit.

## Safety and run state

- Local dashboard is running at [http://127.0.0.1:8011/](http://127.0.0.1:8011/) and compatibility desk at [http://127.0.0.1:8011/desk/](http://127.0.0.1:8011/desk/). API health reports `running`, `simulation=false`, `external_ai=false`.
- Provider attempt count in the active profile is zero. OpenAI/Gemini were not called, external data was not sent, Neon was not contacted, and API spend was USD 0.00.
- Startup: `Start DAI.cmd` or PowerShell `.\.venv\Scripts\python.exe -B launch_dai.py --no-browser`. Safe stop: `Stop DAI.cmd` or `.\.venv\Scripts\python.exe -B launch_dai.py --stop`.
- No operator QC was performed during this milestone. The existing human-approved/corrected/rejected data is preserved. Detection accuracy was not calculated.

## Evidence map

- Local planning references were the supplied brief and DAI_Multichannel_Prompt.pdf.
- Inventory/database/browser and hash evidence: `work/dai/multi-20261230/live-checks.json`, `live.log`, `before.json`, `protected.json`, `restored.log`.
- Full regression: `work/dai/multi-20261230/release.xml`, `release.log`.
- Selective routing and actual ASR: `work/dai/multi-20261230/trace.jsonl`, `real-reuse.json`, `guarded2.log`, `guarded3.log`, `guarded4.log`.
- User setup/workflow notes: `DAI_MULTICHANNEL.md`.
