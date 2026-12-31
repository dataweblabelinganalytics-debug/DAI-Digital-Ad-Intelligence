# Phase 2 — Multi-provider timestamped transcription engine

## Approved scope

Implement transcription only for the universal Digital Content Detection System. Input is locally ingested video audio; default processing is local Faster-Whisper `small`, CPU/int8, VAD and word timestamps. Optional speech-to-text providers are AssemblyAI, Deepgram, Sarvam, Groq, OpenAI, Google Cloud and Azure. Cloud audio upload is off by default and requires explicit authorization and configured usage controls. This approved scope supersedes any earlier instruction in this prompt requiring local ASR only.

Use provider-independent adapters and a normalized timestamped transcript schema. Retain source/audio hashes, provider/model/config/version, detected language and available evidence, provider capabilities, stable segment/word IDs, integer millisecond timestamps, warnings/errors, and processing/resource metrics. Preserve video-relative time, including input audio offsets and silence; make unsupported timing or silence evidence explicit. Provider scores are native and not comparable accuracy probabilities. Do not infer speaker identity or role.

Cache completed results by source/audio/timeline/provider/model/settings/schema/adapter; support force-reprocess, partial chunk retry/resume, and persisted asynchronous job IDs. Restore chunk timestamps globally and deduplicate overlap conservatively while preserving legitimate repetition. Write normalized JSON, TXT, JSONL, metadata and a locally retained raw provider response with secrets, authorization and temporary URLs redacted. Process inputs sequentially by default.

Cloud calls must use only the explicitly selected provider after checking cloud authorization, provider credentials, size/duration limits, request timeouts/retries, and paid-use controls. A local duration ledger is not a provider balance or guarantee of free use. Never fall back to another provider automatically. Do not upload the original video. Keep transcription independent of later text-only classification AI.

## Verification requirements

Use mocked deterministic tests for all cloud response adapters and error/authorization paths; never issue paid API requests in unit tests. Run actual local Faster-Whisper inference against a supplied sample or clearly identified generated speech, and record output, timestamps, elapsed time, RTF and measured CPU/memory where available. Verify cache reuse, output schema consistency, secret redaction, and existing Phase 1 behavior. Record provider live-test status honestly. Document observed timestamp alignment errors separately from structural timestamp validation.

## Strict phase boundary

Phase 2 implements transcription and transcript artifacts only. Do not implement logical content segmentation, ad/news/promo classification, text AI extraction, OCR, visual detection, database storage, Excel reporting, web UI, or live ingestion. Keep the universal product scope and original Excel template unchanged. Update `PRODUCT_END_GOAL.md`, `PROJECT_PROGRESS_LOG.md`, `README.md`, this prompt, and a dedicated transcription technical document with actual test results and limitations. Stop after Phase 2; Phase 3 requires a separate instruction.
