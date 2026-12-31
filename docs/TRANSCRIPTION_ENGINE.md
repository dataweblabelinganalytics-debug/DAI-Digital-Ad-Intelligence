# Phase 2 — Multi-provider timestamped transcription

## Scope and architecture

Phase 2 adds provider-independent speech transcription to the universal Digital Content Detection System. It accepts the audio WAV produced during Phase 1 ingestion and writes versioned artifacts below `work/<video_id>/transcription/<fingerprint>/`. It does not segment logical content or classify, extract entities, call a text model, write to a database, or generate Excel reports. The original `templates/Template.xlsx` is not changed.

The transcription boundary is a common adapter interface and normalized `ProviderResult`/`SpeechSegment`/`Word` schema. The registry loads provider modules lazily; provider-specific timestamp units, response shapes, request IDs, and language confidence are normalized before writing artifacts. Local inference is the default. Cloud providers share explicit authorization, duration and byte caps, bounded retries/timeouts, request accounting, and provider job state where supported. There is no automatic provider fallback.

## Install and run locally

Python 3.12 and Phase 1's FFmpeg/FFprobe requirements apply. Install the default local engine and tests with:

```powershell
python -m pip install -e ".[transcription-local,transcription-metrics,dev]"
python -m digital_content_detection doctor
python -m digital_content_detection models
python -m digital_content_detection transcribe
```

The default is Faster-Whisper `small`, CPU, CTranslate2 `int8`, two CPU threads, one model worker, beam size 5, multilingual transcription, VAD filtering, and word timestamps. `doctor` checks dependencies/configuration and does not download model weights or contact providers. The first real transcription downloads model weights unless `local_files_only` is enabled. Supported Faster-Whisper identifiers are listed by `dcds models`; availability depends on the installed Faster-Whisper version and local resources. Model path, revision, device, compute type, language, VAD, beam size, and threading are configurable in `config/settings.yaml` and the environment variables shown in `.env.example`.

To choose another local model or process only a selected video, use:

```powershell
python -m digital_content_detection transcribe --provider faster_whisper --model medium --file-id <video-id>
python -m digital_content_detection transcribe --provider faster_whisper --model large-v3
python -m digital_content_detection transcribe --force
```

`--force` writes a new fingerprinted output version, preserving prior results. Without it, the same completed provider/model/audio/configuration reuses a validated cache. Incomplete chunk results and asynchronous AssemblyAI job IDs are retained for resume. Audio is divided into configured chunks only when required by a provider cap or local chunk configuration; timestamps are restored to video-relative milliseconds and exact coincident overlap words are deduplicated.

## Providers and implemented limits

Adapters below are implemented and deterministic response normalization/validation is unit-tested. Cloud adapters have **not** been live-tested: no cloud keys/account were supplied and tests make no cloud requests. Limits describe the adapter currently implemented; provider plans and service limits can change.

| Provider | Default model | Implemented adapter behavior | Timestamp/size limits represented |
| --- | --- | --- | --- |
| Faster-Whisper | `small` | Local CPU/GPU inference, model reuse per process, VAD, word timing, language detection | Local WAV input; no service cap |
| AssemblyAI | `universal-2` | Upload, asynchronous transcript job, polling and persisted job ID; optional diarization | Up to 2.2 GB / 10 hours represented in capabilities |
| Deepgram | `nova-3` | Pre-recorded REST transcription; optional diarization setting | Up to 2 GB / 9 minutes represented |
| Sarvam | `saaras:v4` | Synchronous REST, word-timestamp request; Hindi language options | Synchronous 30-second request cap; batch REST/diarization not implemented |
| Groq | `whisper-large-v3-turbo` | OpenAI-compatible transcription endpoint | 25 MB request cap; adapter requests verbose word/segment timing |
| OpenAI | `whisper-1` | OpenAI transcription endpoint with verbose timing | 25 MB request cap; timestamp granularities supported by Whisper endpoint |
| Google Cloud | `long` | Speech-to-Text v2 synchronous request with ADC and project/location | Inline request capped at 9 MB / 55 seconds; batch/GCS flow not implemented |
| Azure | Fast Transcription | Resource endpoint, key auth or configured region, optional locale | 300 MB / 2 hours represented; fast-transcription REST only |

Provider capability records are inspectable with `python -m digital_content_detection providers`. Capability declarations are not a promise that every model/locale/account supports every feature. Word timestamps are required by default; a provider that cannot return them is rejected when that requirement is enabled. Provider-native scores are retained but are not calibrated or comparable accuracy estimates. Speaker IDs, when returned, are provider IDs only; no identity/role inference is performed.

## Cloud setup, privacy and usage controls

Cloud speech-to-text is optional and disabled by default. Cloud selection alone cannot upload audio. First place only the selected provider's credential in `.env` or the process environment. Set the provider options in `config/settings.yaml` (for example Google project/language codes or Azure endpoint/region). Then set:

```dotenv
ALLOW_CLOUD_TRANSCRIPTION=true
ALLOW_PAID_TRANSCRIPTION=false
```

With paid use disabled, the configuration also requires an externally configured provider-side hard spending limit and a local `free_quota_max_minutes` cap. `cloud_usage.jsonl` conservatively reserves audio duration before a new upload; it does not query provider account balances or reliably distinguish free from paid calls. Configure a provider-side hard cap yourself. If no such account-level restriction is in place, explicitly setting `ALLOW_PAID_TRANSCRIPTION=true` is required. `max_audio_duration_seconds`, `max_cloud_audio_bytes`, request timeouts and retry limits can further restrict usage. Retries are bounded; no adapter silently switches providers.

Only the extracted audio file is sent to the explicitly selected transcription provider after checks pass; the original video and later-phase text-classification content are not sent by this subsystem. Check each service's current retention, region, privacy, and deletion terms before sending sensitive recordings. Credentials are read from environment and omitted from configuration output. Raw provider responses and cache entries redact credential fields, authorization values, and temporary audio URLs. Transcripts and raw responses remain local output artifacts; secure the project directory appropriately.

Example provider selection (after provider-specific configuration and authorization):

```powershell
$env:TRANSCRIPTION_PROVIDER = "deepgram"
$env:TRANSCRIPTION_MODEL = "nova-3"
python -m digital_content_detection transcribe
```

Cloud activation and paid use are separate controls. `doctor` does not send test requests. `transcription-config` prints selected options with secrets redacted.

### Provider data handling and retention

These service-side practices are separate from DCDS's local files and can change. Read the provider's current terms and account settings before upload. The adapter does not automatically delete cloud transcripts or call vendor deletion endpoints.

| Provider | Service-side consideration for this adapter | Control/limitation |
| --- | --- | --- |
| Faster-Whisper | Inference is local after model download; local model cache, transcripts and raw output remain in the project directory. | Delete local work artifacts/model cache using your own retention policy. |
| AssemblyAI | This adapter uses asynchronous pre-recorded transcription. Current documentation says uploaded audio is deleted on a short schedule, but transcript artifact retention depends on account TTL/contract and may be indefinite without a TTL. | Adapter does not set TTL or call transcript deletion. Configure account TTL and use AssemblyAI's transcript deletion API if needed; transcript IDs are saved in chunk/job metadata. See [retention details](https://support.assemblyai.com/articles/2240096256-does-assemblyai-offer-zero-data-retention) and [deletion API guidance](https://support.assemblyai.com/articles/5002683824-can-i-delete-the-transcripts-i-have-created-using-the-api). |
| Deepgram | Pre-recorded requests now set `mip_opt_out=true` by default. Deepgram documents that opt-out prevents retaining audio/text/transcripts after the response; request metadata/usage logs remain. | Account-wide or per-request MIP controls are provider-managed. A config override exists but opting in may change retention/model-improvement handling. See [Deepgram data handling](https://developers.deepgram.com/trust-security/your-data). |
| Sarvam | The adapter sends audio to synchronous speech-to-text; no STT-specific retention behavior was verified from the public docs reviewed for this implementation. | Confirm the current Sarvam agreement and retention controls with your account representative before upload. The published [Document AI retention page](https://docs.sarvam.ai/doc-ai/resources/data-retention) is for a different product and should not be assumed to govern STT. |
| Groq | Inference requests can be retained for system reliability/abuse monitoring for up to 30 days; account Zero Data Retention controls are documented. | Confirm organization data controls/ZDR eligibility before upload. See [Groq data controls](https://console.groq.com/docs/your-data). |
| OpenAI | API content may appear in abuse-monitoring logs, documented as retained up to 30 days by default; Zero Data Retention/Modified Abuse Monitoring depend on account eligibility and endpoint treatment. | Confirm the current audio endpoint's eligibility in platform Data Controls. The configured `whisper-1` model is deprecated with a documented shutdown date of 2027-02-26; model migration is needed before that date. See [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data) and [speech-to-text model guidance](https://developers.openai.com/api/docs/guides/speech-to-text). |
| Google Cloud | This adapter uses synchronous Speech-to-Text. Google documents that synchronous audio is processed in memory and not stored by default; data logging is opt-in. Request metadata may be temporarily logged. | Keep data logging disabled unless explicitly approved; configured endpoint/location and regional processing need separate review. See [Cloud STT data use](https://docs.cloud.google.com/speech-to-text/docs/v1/data-usage-faq). |
| Azure | This adapter uses fast transcription. Microsoft documents no service-side retention for fast transcription; optional audio/transcription logging is a separate feature. | Keep logging disabled unless approved. This adapter does not enable it. See [Speech data privacy](https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/speech-service/speech-to-text/data-privacy-security). |

These summaries are implementation guidance, not contractual privacy assurances. Provider live behavior has not been tested by DCDS.

## Artifacts and normalized schema

Successful, no-speech, and partial outputs include:

```text
transcript.json
transcript.jsonl
segments.jsonl
transcript.txt
transcription_metadata.json
raw_provider_response.json
chunk_results/<chunk>.json
```

The JSON includes schema version, video/source hashes, duration and audio-timeline mapping, provider/model, detected language and available confidence, provider capabilities, timestamped segments and words, stable `L000001`/`W000001` IDs, quality indicators, warnings/errors, and processing metadata. Internal times are integer milliseconds and half-open event intervals are normalized against video duration. TXT/JSONL IDs match the JSON. The JSONL aliases currently contain one normalized segment per line; `segments.jsonl` is the canonical segment stream.

The metadata file includes the cache fingerprint, provider adapter version, requested/actual model, chunk and request counts, elapsed time, real-time factor, CPU seconds, average process CPU percent of one logical CPU, peak resident memory when `psutil` is installed, and a redacted configuration. Missing metrics are null/empty rather than estimated. Silence intervals are currently unavailable and explicitly reported as such; silence gaps are not filled with fabricated text. A no-speech response is a valid empty transcript.

Confidence values are provider-native. Word/segment timestamps represent the provider's estimate. Millisecond serialization precision does not imply millisecond recognition accuracy. VAD may omit or move silence boundaries; manually label representative content to quantify timing quality before using it as ground truth.

## Validation and observed local run

The automated provider tests use mocks and cover registry/configuration, timestamp normalization and validation, chunk offsets/overlap deduplication, output consistency, secret redaction, cache reuse/invalidation, cloud/paid guards, AssemblyAI job resume, provider normalizers, and Phase 1's media behavior. No automated test submits cloud audio.

On 2026-12-02, a local synthetic speech clip was created with Windows SAPI, muxed to MP4 with an audio offset, ingested, and transcribed using the real Faster-Whisper `small` model on CPU/int8. The recognized text was:

```text
The quick brown fox jumps over the lazy dog.
This is a local speech recognition test.
```

The generated video duration was 6.855 seconds; output had 2 speech segments and 16 words, English language confidence 0.998, and timestamp validation passed. Initial measured run time was 69.375 seconds (RTF 10.12, including 54.859 seconds model initialization). `psutil` measured 38.594 process CPU seconds, average 55.6% of one logical CPU, and 618,749,952 bytes peak RSS. These values describe one synthetic, short first-load run on the current Windows host; they are not a throughput or accuracy guarantee. The transcript's first word was placed at 140 ms while the extracted WAV's generated speech onset was about 500 ms. This observed roughly 360 ms early estimate is recorded as a timing limitation requiring manually labeled evaluation; timestamp validation checks ordering/range, not semantic alignment accuracy.

Run tests and inspect the preserved example with:

```powershell
python -m pytest -q
python -m digital_content_detection providers
python -m digital_content_detection transcription-config
```

## Known limitations and Phase 3 boundary

- Cloud adapters are mock-tested only; account credentials, billing behavior, provider-side limits, current regional availability, and live response drift remain unverified.
- Google is synchronous inline only; Sarvam is synchronous only. No GCS/Google batch or Sarvam batch flow is included.
- The configured `max_concurrent_videos` is reserved for configuration compatibility; this implementation processes files and chunks sequentially. A single manager reuses its local model, but separate CLI invocations reload it.
- Local/cloud usage accounting is a local conservative duration ledger, not a billing system or provider quota query. It has no transactional locking for concurrent independent DCDS processes.
- Short synthetic English speech does not establish multilingual, noisy-audio, long-recording, VFR, discontinuity, diarization, accuracy, or throughput performance. The actual run exposed timestamp estimate error as described above.
- Explicit silence/speech spans are not generated; only word and segment estimates are normalized.
- `transcribe` processes existing Phase 1 ingestion manifests. It does not discover or ingest new videos itself.

Phase 2 does not implement logical content segmentation, classification, AI extraction, OCR, visual recognition, database persistence, Excel reporting, web interfaces, or live ingestion. Do not begin Phase 3 without a separate instruction.
