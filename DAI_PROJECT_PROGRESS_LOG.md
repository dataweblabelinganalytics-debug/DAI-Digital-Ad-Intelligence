# DCDS → Digital Ad Intelligence | Project progress and handoff

**Handoff date** 20 December 2026 · **Owner** AJ · **Current gate** G0 pending on the Windows repository

## Current status

This is a reviewed handoff of the three supplied Markdown files. The original log is retained verbatim below. New DAI development and tests belong to the Windows coding agent. Historical phase results have not been rerun on that machine during this handoff.

| Area | Last recorded evidence | Current action |
|---|---|---|
| Phase 1 • local ingest | Original log reports 6 tests and synthetic audio-offset coverage | Preserve CLI, manifests, original files and actual timestamps. Rerun baseline. |
| Phase 2 • transcription | Original suite grew to 30 tests. One synthetic first-word estimate was about 360 ms early. Cloud adapters were mocked. | Retain local ASR defaults, verify cached offline loading, compare against actual time references. |
| Phase 3 • segmentation | Original suite reached 64 tests. Real MiniLM smoke used synthetic bilingual text. A one-interval sample scored zero against an artificial midpoint. | Treat as proposal generation. Recheck offline ONNX loading. Measure real-media behavior separately. |
| G1 • hybrid detection | Windows implementation unverified | Add incremental visual, audio, text and placement evidence. |
| G2 • continuity and reuse | Windows implementation unverified | Exercise carry-forward, persistent jobs, repeat creatives and product identity. |
| G3 • provider and storage interfaces | Windows implementation unverified | Develop OpenAI and Gemini behind disabled gates. Prepare local database and Neon-compatible migrations. Mock all external paths. |
| G4 • validation | Pending | Run the agreed tests and QA loop, then record actual results. |

The 6, 30 and 64 totals describe successive test suites. Do not sum them. Earlier “stop” instructions are historical checkpoints. AJ authorized offline work through provider readiness. Only AJ can authorize a future real provider trial.

## Existing evidence and gaps

- The file set supplied for this handoff contained the three Markdown documents. The actual Windows repository and its local input folder were not mounted here. The Windows agent must check current local files before modifying anything.
- Prior Aaj Tak sample metadata in the separate workspace reported 126.920 s, 1920 × 1080 and 25 fps. A preliminary local FFmpeg pass yielded 3,173 frames. The previous visual report marked the tail after approximately 115.8 s unverified. These are separate observations. Verify actual end-of-file content, timestamps and decoder integrity before treating the tail as labeled. Neither the old report nor a decoded frame count is ground truth.
- No change to the Windows implementation was made by this handoff. No external AI inference, cloud database write or paid API test was run. Real Times Now performance, Hindi transliteration fidelity, overlay coverage and budget sufficiency remain unverified.
- The original report includes a promo description with surrounding brand imagery. Review simultaneous placements independently when making an evaluation set. Do not automatically inherit old single-track labels.
- Historical implementation details and engineering limitations in the original log remain useful. Interpret old defaults using the current product contract. Preserve original template bytes and original transcript text.

## Windows execution record to append for every gate

1. Date, local timezone, stage, status, revision and files changed.
2. Approved decision IDs covered, engineering assumptions, local tools and detector availability.
3. Exact PowerShell commands, versions, failures, fixes, retest totals and real run time.
4. Per recording: source identifier, channel if known, decoded duration, reviewed intervals, unknown intervals, actual artifacts and warnings. Use only supplied recordings. Test 2, 5 and 10 minute ranges when enough real footage exists. Mark shorter files honestly. Label any synthetic or looped stress test separately.
5. For human-labeled data, report one-to-one matched boundaries at stated tolerances, missed and extra boundaries, ad precision/recall, split/merge errors, start/end errors, product matches, overlay overlaps and duplicate counts. Report Roman Hindi examples with evidence. With no human reference, publish coverage, diagnostics and review candidates only. Do not invent accuracy.
6. Record cache hits, pending and completed items, invalid proposals, replay consistency, API attempts, spend, cloud writes and any blocked external paths.
7. Record reviewer mode, gate verdict, evidence, unresolved defects, next safe command and true blockers. Never print secrets.

## Original dated project history (verbatim)

The following historical snapshot is preserved for traceability. Its completion claims apply only to the past runs described. Append new work after the snapshot.

---
# Project progress log

## 2026-12-02 — Planning / not implemented
- Original Excel inspected: sheet `expressreport`, exact 32 headers, no data examples observed in initial rows. Template included unchanged.
- Proposed baseline: FFmpeg, faster-whisper, multilingual MiniLM, local hybrid segmentation, text-only AI, SQLite/SQLAlchemy, Excel export.
- Research references recorded; no model, benchmark, API or end-to-end implementation executed yet.
- Open decisions: user taxonomy; actual source/channel metadata and recording start source; API provider/model/key; expected languages; programme vs clip clock convention; ambiguous binary flag policy; hardware and acceptable accuracy/latency.
- Phase 1–6 status: NOT STARTED. Next: Phase 1 foundation.

## 2026-12-02 — Scope revision (planning only)
- User clarified universal digital video coverage and confirmed starting with normal transcription-based content detection.
- Removed TV-only scope; visual analysis, OCR, banners, logo/product appearance, speaker identification and live processing deferred.
- Proposed project name DCDS and generic configurable taxonomy; first report template unchanged.
- Revised documentation and all six Codex phase prompts. No code or runtime benchmark executed.

## 2026-12-02 — Phase 1 — VERIFIED
- Files added/changed: `pyproject.toml`, `.gitignore`, `.env.example`, `README.md`, `config/settings.yaml`, `config/sources.yaml`, `config/input_manifest.json`, `src/digital_content_detection/{__init__,__main__,cli,config,logging_utils,media}.py`, `tests/test_foundation.py`; added keep files under `input_videos/`, `output/`, `work/`, and `logs/`; updated this log and the implementation-status section of `PRODUCT_END_GOAL.md`. Original `templates/Template.xlsx` and all approved scope statements were left unchanged.
- Decisions/assumptions: Python 3.12 is the verified target. PyYAML is pinned for YAML configuration. FFmpeg's `aresample=async=1:first_pts=0` plus timestamp normalization aligns extracted audio to the selected video's timeline and represents a positive audio start offset as silence. Configured audio stream selection uses FFprobe's global stream index; unset chooses the first audio stream. Input manifest paths are project-root-relative unless absolute; supplied metadata is recorded verbatim and never inferred. Phase 1 creates no database and makes no API calls.
- Commands actually executed: `python --version` (3.12.10), `ffmpeg -version` / `ffprobe -version` (9.0.2), `python -m pip install -e .`, `python -m pip install -e '.[dev]'`, `python -m digital_content_detection doctor`, `python -m pytest -q`, `dcds --help`. Tests generated short local video fixtures with FFmpeg and exercised the installed CLI; no external media or API was used.
- Tests actually run: `6 passed` (`python -m pytest -q`). Coverage includes exact `expressreport` name/32 headers and empty data rows; FFprobe and 16 kHz mono WAV extraction from a Unicode/space path; preservation/recording of a synthetic 400 ms audio offset; no-audio handling; corrupt and unsupported files; multi-file CLI isolation and manifests; explicit later-phase command messaging. `doctor` reported Python, FFmpeg/FFprobe, configured paths and disabled API status all OK. No unexpected test failures.
- Observed outputs/log paths: each run writes `work/<run_id>/run_manifest.json`; successful/no-audio per-file artifacts are under `work/<run_id>/<file_id>/`; structured append-only events are in `logs/pipeline.jsonl`. Doctor confirms the configured database file is not created yet (expected; Phase 5).
- Blockers/limitations: no user video samples were supplied, so no real-footage timestamp, codec, ASR, throughput or accuracy benchmark was possible. Only a simple synthetic MP4 offset was tested; nonzero video start PTS, VFR, discontinuities, unusual codecs and broader container compatibility remain unverified. Phase 1 does not transcribe, segment, classify, store in a database, export Excel or implement resume. The doctor database check is diagnostic only. The original template was read and asserted; the test suite depends on the `dev` extra.
- Next step: stop here. Phase 2 may begin only on a subsequent user instruction; do not proceed automatically.
- Phase status: VERIFIED; Phase 2–6 NOT STARTED.

## 2026-12-02 — Phase 2 — VERIFIED WITH DOCUMENTED LIMITATIONS
- Files added: `src/digital_content_detection/transcription/` (common schemas, adapter interface/registry, config, timestamp normalization/validation, chunking, metrics, manager, and Faster-Whisper/AssemblyAI/Deepgram/Sarvam/Groq/OpenAI/Google Cloud/Azure adapters); `tests/test_transcription.py`; `docs/TRANSCRIPTION_ENGINE.md`.
- Files changed: `pyproject.toml`, `.env.example`, `config/settings.yaml`, `src/digital_content_detection/cli.py`, `src/digital_content_detection/logging_utils.py`, `tests/test_foundation.py`, `README.md`, `PRODUCT_END_GOAL.md`, `prompts/02_transcription.md`, and this log. Phase 1 CLI compatibility is tested. Original `templates/Template.xlsx` was not modified.
- Decisions/assumptions: Faster-Whisper small CPU/int8 remains the default; local transcription works with cloud disabled. Optional cloud ASR sends extracted audio only and requires explicit cloud authorization. Paid usage is independently gated; the app's duration ledger cannot verify an external account quota, so a provider-side hard limit or explicit paid authorization is required. No automatic provider fallback. Cloud SDKs are not required for REST adapters; Google uses optional `google-auth`/Application Default Credentials. All provider adapters normalize to the same millisecond-based transcript schema. The Deepgram adapter opts out of its Model Improvement Program by default; cloud data retention remains account/provider specific and is documented per provider.
- Dependencies installed/verified: faster-whisper 1.2.1, ctranslate2 4.8.2, PyYAML 6.0.3, python-dotenv 1.0.1, psutil 7.2.2, google-auth 2.49.1, pytest 8.x. `python -m pip install -e '.[transcription-local,transcription-metrics,dev]'` succeeded. An earlier Google optional-extra install emitted a non-fatal pre-existing environment conflict: installed `google-genai` reported missing `distro` and `websockets`; it did not affect this CLI or tests.
- Commands actually executed: compile check `python -m compileall -q src`; full test suite `python -m pytest -q`; `python -m digital_content_detection doctor`; `python -m digital_content_detection providers`; `python -m digital_content_detection models`; `python -m digital_content_detection transcription-config`; synthetic Phase 1 ingest; local Faster-Whisper transcription; repeated CLI transcription for cache reuse; and a direct local VAD-on/VAD-off comparison against the same WAV.
- Automated tests actually run: final full suite `30 passed in 3.33s`; `python -m compileall -q src` and `doctor` succeeded. Tests cover the original six Phase 1 behaviors plus provider registry/config/lazy loading, local model/device validation, timestamp conversion and invalid ranges, chunk offsets/overlap dedup, normalized TXT/JSON/JSONL IDs, no-speech and cache reuse, model fingerprint invalidation, cloud/paid gates, credentials, mocked normalizers for all implemented cloud adapters, Deepgram default MIP opt-out, asynchronous AssemblyAI resume, safe errors/raw/cache redaction, and doctor/network isolation. No paid API tests were executed. An earlier intermediate run had two assertion failures (exception type expectation and too-wide timestamp tolerance); both test expectations were corrected based on the implemented contract, then the full suite passed. No unresolved test failures.
- Real integration sample: Windows SAPI generated “The quick brown fox jumps over the lazy dog. This is a local speech recognition test.”; FFmpeg muxed the WAV to an MP4 with an audio offset; Phase 1 ingest succeeded (run `20261202T081944Z-52ce2dcd`, one ingested). Faster-Whisper small CPU/int8 produced 2 English segments and 16 timestamped words with language confidence 0.998; output status completed and structural timestamp validation passed. Example artifacts: `work/e99af0632b545a91/transcription/4971e80d7456ec36d696d7b488d40de3aa7800721771f1d91ad4fc2f37edad94/`.
- Measured first-load run: 6.855 seconds audio; elapsed 69.375 seconds including 54.859 seconds model initialization (RTF 10.12); process CPU 38.594 seconds; average CPU 55.6% of one logical CPU; peak RSS 618,749,952 bytes. This is one short synthetic sample on the current Windows host, not a throughput promise. A second CLI run reused the cache and did not transcribe again.
- Observed warnings/issues: Hugging Face download was unauthenticated (public model; rate-limit warning) and Windows did not support cache symlinks, so the download cache may use more disk. The extracted WAV retained initial silence (first non-zero sample at 485 ms), but Faster-Whisper estimated the first word at 140 ms on this generated clip (roughly 360 ms early). This remains a timing accuracy limitation, despite valid ordering/range checks; manually labeled recordings are needed before relying on ASR timestamps as precise boundaries. Explicit silence intervals are not emitted. Cloud providers are mock-tested only; no credentials/live requests were available. The Google adapter is synchronous inline only; Sarvam batch/diarization is not implemented. Video/chunk processing is sequential, and independent CLI processes do not share a loaded model or transactional usage ledger.
- Logs/artifacts: ingestion manifest `work/20261202T081944Z-52ce2dcd/run_manifest.json`; local model weights under `work/models/`; transcript, text, JSONL, raw response and metadata under the transcription directory above; pipeline events under `logs/pipeline.jsonl`. The generated sample and model files remain under ignored work paths for reproducibility.
- Phase status: VERIFIED WITH DOCUMENTED LIMITATIONS. Phase 3 (logical content segmentation) is not started; stop here until a separate user instruction.

## 2026-12-02 — Phase 3 — VERIFIED WITH DOCUMENTED LIMITATIONS
- Files added: `src/digital_content_detection/segmentation/` (text normalization and timestamped analysis units, lexical features, semantic ONNX encoder and embedding cache, configurable scoring/interval engine, artifact/cache manager, and ground-truth evaluator); `tests/test_segmentation.py`; `docs/LOGICAL_CONTENT_SEGMENTATION.md`.
- Files changed: `pyproject.toml`, `config/settings.yaml`, `config/transition_phrases.yaml`, `.env.example`, `src/digital_content_detection/cli.py`, `src/digital_content_detection/segmentation/engine.py`, `src/digital_content_detection/segmentation/configuration.py`, `src/digital_content_detection/segmentation/manager.py`, `src/digital_content_detection/segmentation/semantic.py`, `src/digital_content_detection/segmentation/text.py`, `tests/test_foundation.py`, `README.md`, `PRODUCT_END_GOAL.md`, `docs/RESEARCH.md`, `prompts/03_segmentation.md`, and this log. Original `templates/Template.xlsx` was not modified.
- Decisions: the system remains universal and platform/genre neutral. Phase 3 only reads timestamped transcript text; it performs no frame analysis, OCR, visual/audio-only detection, external AI calls, classification, clip export, database work, or Excel work. Hybrid/semantic/lexical strategies are available. The selected multilingual MiniLM model runs locally on CPU/ONNX; lexical mode works without model packages. Semantic-to-lexical fallback is off unless explicitly enabled. The model is a candidate generator, not an accuracy guarantee. A 0.8/0.1/0.1 local smoother preserves strong isolated peaks; a synthetic bilingual integration run then accepted the topic change at 8 s and kept adjacent same-topic English/Hindi material together.
- Dependency resolution: the first trial pin to Sentence Transformers 6.0.1 conflicted with its ONNX extra's Transformers constraints. The optional extra now pins Sentence Transformers 5.1.2 with ONNX; `python -m pip install --progress-bar off -e '.[segmentation-semantic]' -v` succeeded on Python 3.12.10. Installed: sentence-transformers 5.1.2, transformers 4.57.6, optimum 2.1.0, optimum-onnx 0.1.0, scikit-learn 1.9.1; ONNX Runtime was already available. First install took several minutes while replacing existing packages. No unresolved dependency resolver error.
- Commands actually executed: `python -m compileall -q src tests`; final `python -m pytest -q`; `python -m digital_content_detection doctor`; `python -m digital_content_detection segment --help`; `python -m digital_content_detection segment-eval --help`; `python -m digital_content_detection segment --file-id e99af0632b545a91 --force`; actual `segment-eval` CLI invocation against a temporary reference; direct SentenceTransformer ONNX CPU embedding run; and real MiniLM inference through the hybrid segmentation engine on a synthetic English/Hindi transcript.
- Tests actually run: final full suite after configuration and code fixes `64 passed in 12.14s`; compile check and doctor succeeded. Tests cover transcript immutability/normalization, Hindi combining marks, timestamp validity, word and segment-only unit granularity, ownership and context, no-speech/unobserved ranges, lexical and mocked-semantic decisions, sensitivity and smoothing, phrase cues, fallback gates, cache/versioning, all output formats, config checks, stable IDs, and one-to-one F1/Pk/WindowDiff evaluation. An initial implementation run had 20 failures caused by a method call signature, overly lenient timestamp validation, and Unicode mark removal; those defects were fixed. A later test found one stale sensitivity assertion after semantic scores were corrected to span 0–1; the fixture was updated. Final inspection caught and removed a duplicate YAML model revision that would have overridden the pinned revision. No current failing tests.
- Real model smoke: the actual `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` model loaded on CPU with ONNX, returned 384-dimensional vectors, and resolved revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. On four synthetic English/Hindi texts, related-English cosine was 0.491, unrelated-English cosine 0.119, and cross-language related cosine 0.966. Cold first-run total wall time was 132.379 s (model initialization 76.147 s; embedding call 614 ms). A later warm synthetic hybrid pass over four 4-second units took 47.275 s including 15.393 s model initialization, 2.95 RTF, and peak RSS 1,221,996,544 bytes; it accepted one boundary at 8,000 ms and emitted two intervals. This synthetic run is only a runtime/behavior smoke, not a representative accuracy benchmark. A pre-smoother run missed that same boundary; the changed smoother was re-run and accepted it.
- Real pipeline and evaluator runs: `segment` processed the existing Phase 2 synthetic video into one continuous interval. That transcript had only one analysis unit, so no embedding comparison was needed and its result is not a segmentation-accuracy test. The evaluator CLI ran on the generated interval against a temporary synthetic midpoint reference, reporting the expected 0 F1 and one missed boundary. Outputs are under `work/e99af0632b545a91/segmentation/`; model/cache outputs are under ignored `work/` paths.
- Observed warnings and limitations: Hugging Face warned that Windows symlinks are unavailable and cache storage may use more disk. Sentence Transformers warned that several ONNX exports exist and selected `onnx/model.onnx` by default. Full segmentation inference measured peak RSS around 1.22 GB in this environment. A local-files-only warm-cache attempt before cache routing was corrected failed to locate the ONNX model; the loader now aligns `HF_HUB_CACHE` with the configured model cache, but an offline-only reload after that change has not been separately verified. The application still honors Phase 2 timestamps as supplied; the existing synthetic ASR sample has a known roughly 360 ms early first-word estimate. No user-provided or manually labeled representative videos were available; therefore language/genre boundary precision, recall, false split/merge rates, and timestamp quality remain unknown. Visual-only content cannot be detected from transcript text.
- Errors during implementation: a temporary synthetic test transcript exceeded its declared duration and was correctly rejected; a smoke script then used Windows cp1252 to read UTF-8 JSON containing Hindi and failed after the segmentation job had written outputs. Both were harness/data issues, not product errors. Final integration was rerun with valid timestamps and UTF-8 handling and completed.
- Phase status: VERIFIED WITH DOCUMENTED LIMITATIONS. Phase 4 (text-only AI extraction/classification) has not started. Stop here; do not proceed automatically.

## Entry template (append after each phase)
- Date/time, phase, status: NOT STARTED / IN PROGRESS / BLOCKED / VERIFIED
- Files added/changed:
- Decisions/assumptions:
- Commands actually executed:
- Tests actually run / passed / failed / skipped and reasons:
- Observed outputs/log paths:
- Blockers/limitations:
- Next step:


---

## Current Windows run entries

Append real G0–G4 results here. No Windows implementation or validation is claimed by this handoff.

G0–G4 Windows execution is recorded in PROJECT_PROGRESS_LOG.md under the DAI headings. See docs/DAI.md for replay, evidence, independent QA and limitations.

## G5 · 20 December 2026 IST

See [progress checkpoints](PROJECT_PROGRESS_LOG.md), [test report](docs/DAI_G5_1HR_TEST_REPORT.md) and [independent review](docs/DAI_G5_INDEPENDENT_QA.md). Offline full decode and three clip lengths completed. 103 local tests passed. Low recall blocks production use. No new milestone or live processing authorized.

## G6.1 · development and offline regression

See PROJECT_PROGRESS_LOG.md and [G6.1 validation](docs/DAI_G6_1_DETECTION_REPORT.md). Catalog-free proposals improved the sampled evaluation. Historical recall remained below 70%. The hour produced 104 unknown candidates. No verified identities, paid inference or production synchronization. G6.2 remains outside this run.

## 30 December 2026 · Selected-only offline routing

See [implementation and verification](docs/DAI_ROUTING_AUDIT.md) and PROJECT_PROGRESS_LOG.md. 233 distinct passing cases across runs. Both mock providers skipped known airings. Normal operator database checked and desk running. Live integrations and production Neon remain disabled.

Follow-up routing fix covers a known overlay in a different submitted job, including a late overlay after queueing. Consolidated 233 passes plus separate regression, 234 distinct passes across invocations. See docs/DAI_ROUTING_AUDIT.md and work/dai/routing-20261230/verified.json.

## 30 December 2026 · Approved multichannel phases 1–3

See `DAI_MULTICHANNEL.md` and `docs/DAI_MULTICHANNEL_RELEASE.md`. Read the complete 9-page reference PDF and user prompt. Delivered the recording library/database, professional three-screen QC workflow and final verification/handoff. Six MP4s are registered (05:02:08 combined); name-based channel/time values remain inferred. Migrations and restore ran on isolated copies, original DB decisions/reports/media/template/G6.1 checksums are preserved. Complete regression passed 244 tests in 275.27 s. Dedicated acceptance passed 10 tests plus final parent-gate focused test. Browser checked all three screens, timeline/overlay, and import health. The local dashboard is live on 8011.

Whisper Large V3 stays local and is selected-range only. One 6-second Times Now interval completed with real inference (96,000 samples, 9 words, 49.88 s inference). Aaj Tak's selected 5-minute run stopped at a safe guard after one cumulative minute of real sealed coverage; remaining four minutes were not transcribed. A spy harness separately verified selection/union/replay routing, not ASR quality. No full-hour processing or accuracy estimate. No OpenAI/Gemini requests, external data transfer, production Neon connection, or spend (USD 0.00). Existing QC decisions were neither made nor edited by the developer. Independent reviewer found no blocker in the final nested-parent gate.


## 31 December 2026 | Resource-aware scheduler release

Large V3 CPU INT8, 3 threads, VAD and word timestamps retained. Persistent single model worker, adaptive 1/2/4 checkpoint budget, independent QC publication, selected-range ASR, resumable sensor repair, stage telemetry, bounded retries and all five Studio modes implemented. Source, operator guide and evidence in docs/DAI_ORCHESTRATOR.md and docs/DAI_ORCHESTRATOR_VERIFICATION.md. Backups and logs in work/dai/orch31. Operator DB, 38 speech seals, 4 reports, 12 paused jobs and 73 reviews preserved. No automatic resume, cloud calls, Neon connection or spending.

253 tests passed in the full run. After explicit ASR status in After QC rows, 33 relevant tests passed. Chrome verified resume, pause, cancel and partial QC with a simulated guard only in the copied profile. Real English and Hindi cache intervals replayed with zero model starts. Real one-minute cold attempt exposed partial QC in 13.84 s. At ASR admission 781 MiB RAM and 1,804 MiB free commit triggered BACKOFF. No successful fresh inference, speedup claim or five-minute run. Existing server on 8011 was left for operator restart. Stop it with Ctrl+C then run `.\.venv\Scripts\python.exe -B .\phase1.py --offline-analysis --port 8011` from the project directory. Select Low memory, check physical and commit headroom, resume one short paused interval manually.

## 2026-12-31 | Private GitHub handoff

Encrypted snapshot 18:04:58 IST verified against live business revision. Six recording registrations, five available originals, one historical Missing, 61 cache hits with decode blocked, seven paused jobs, 85 resolved and 141 open reviews. Selected work remaining 00:22:23. Login sessions excluded. No operator edits or job resumes. Private release pair independently re-downloaded and SHA-256 verified. Standalone Windows clone, two media scans, Excel/CSV, browser and simulated return tested. Full suite 253 passed before legacy cache compatibility fix. Focused 23 passed afterwards and nine handoff tests with return case passed. See [migration report](GITHUB_MIGRATION_REPORT.md) and [second PC instructions](SECOND_PC_SETUP.md). Actual second PC and fresh inference not tested.
