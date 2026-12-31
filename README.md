# Digital Ad Intelligence (DAI)

Current Windows Studio workflow ke liye [second PC setup](SECOND_PC_SETUP.md) se shuru karo. Working data [private encrypted release](https://github.com/dataweblabelinganalytics-debug/DAI-Digital-Ad-Intelligence/releases/tag/dai-handoff-20261231) mein hai. Key owner se separately lo. Ek time par ek hi PC par changes karo. Git clone mein videos, weights aur user database nahi hain.

| Kaam | Guide |
|---|---|
| CPU, RAM, CUDA, OCR aur Large V3 | [Hardware](HARDWARE_SETUP.md) |
| Backup, encryption aur restore | [Database transfer](DATABASE_MIGRATION.md) |
| Hash verification aur recording IDs | [Original media](VIDEO_IMPORT_GUIDE.md) |
| Laptop par wapas laana | [Return aur rollback](RETURN_TO_ORIGINAL_PC.md) |
| Tested scope aur limits | [Verification](GITHUB_MIGRATION_REPORT.md) |

Restore aur verification ke baad PowerShell se `.\start.ps1` chalao. [Local Studio](http://127.0.0.1:8011/) mein existing paused jobs dekho. Resume manually karo. Neeche DCDS ke purane CLI aur development instructions hain. Working Studio profile ke liye upar ka setup use karo.

## Digital Content Detection System (DCDS)

DCDS is a universal, local-first digital video intelligence system. The product goal is platform-independent; the first MVP is deliberately limited to recorded local video, timestamped speech processing and text-derived content intervals. It is not a TV or news monitoring product. See [PRODUCT_END_GOAL.md](PRODUCT_END_GOAL.md) and [PROJECT_PROGRESS_LOG.md](PROJECT_PROGRESS_LOG.md) for accepted scope and implementation status.

## Setup (verified on Python 3.12.10 / Windows)

Prerequisites: Python 3.12, FFmpeg with `ffmpeg` and `ffprobe` on `PATH`. Phase 1 has no model download, database, or API requirement.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[transcription-local,transcription-metrics,dev]"
python -m digital_content_detection doctor
```

Copy local videos into `input_videos/`, then run:

```powershell
python -m digital_content_detection ingest
```

Ingestion scans recursively by default (configurable in `config/settings.yaml`), hashes each supported source, probes streams with FFprobe, and extracts the selected audio stream as mono 16 kHz PCM WAV under `work/<run_id>/<file_id>/`. Inputs are read only. Per-file and run manifests are JSON; pipeline events append to `logs/pipeline.jsonl`. Unsupported extensions, corrupt files and videos without audio are recorded and do not stop the remaining files. A non-empty optional JSON manifest (configured at `paths.manifest` or passed explicitly) can select files and attach verified metadata:

```json
{
  "files": [
    {"path": "input_videos/example.mp4", "metadata": {"source_name": "Example", "source_type": "creator_video", "platform": "web"}}
  ]
}
```

Pass it with `python -m digital_content_detection ingest --manifest config/input_manifest.json`. Metadata is recorded as supplied; dates, channels and platforms are not inferred. Configuration paths are relative to the project root unless absolute. Stream choice can be set with `media.audio_stream_index` (the global FFprobe stream index); otherwise the first audio stream is used and recorded.

`doctor` checks Python, FFmpeg/FFprobe, configured paths, the active transcription provider and local model dependency/device configuration. It does not download model weights, upload audio, or call a provider. SQLite and Excel remain later-phase work.

## Timestamped transcription (Phase 2)

After ingesting local videos, run local Faster-Whisper transcription:

```powershell
python -m digital_content_detection transcribe
```

The default is Faster-Whisper `small` on CPU with `int8`, word timestamps and VAD enabled. The first run downloads model weights. Select another local model with `--model medium` or `--model large-v3`; inspect identifiers with `python -m digital_content_detection models`. Successful, no-speech and partial results are stored under `work/<video_id>/transcription/<fingerprint>/`, including normalized TXT, JSON and JSONL, metadata and provider response artifacts. Identical completed jobs reuse the cached transcript; `--force` creates a new output version.

Optional cloud adapters exist for AssemblyAI, Deepgram, Sarvam, Groq, OpenAI, Google Cloud and Azure. Cloud remains disabled until `ALLOW_CLOUD_TRANSCRIPTION=true`; paid requests have a separate guard. Provider keys/options and current limitations are documented in [docs/TRANSCRIPTION_ENGINE.md](docs/TRANSCRIPTION_ENGINE.md). Cloud adapters are not live-tested.

Inspect provider support or redacted configuration with:

```powershell
python -m digital_content_detection providers
python -m digital_content_detection transcription-config
```

## Logical content intervals (Phase 3)

From existing timestamped transcripts, the local segmentation engine proposes universal logical content intervals using multilingual MiniLM embeddings, Unicode lexical signals, configurable transition phrases, and transcript-gap evidence. No frame analysis, visual labels, external AI, or genre-specific assumptions are used. Candidate evidence and uncertainty are reviewable, source transcript IDs remain linked, and unobserved timeline ranges are explicit. The semantic model downloads on first use; lexical strategy runs without it:

```powershell
python -m pip install -e '.[segmentation-semantic]'
python -m digital_content_detection doctor
python -m digital_content_detection segment
python -m digital_content_detection segment --strategy lexical --file-id VIDEO_ID
```

For a labeled reference, run `python -m digital_content_detection segment-eval --prediction PATH\logical_segments.json --reference PATH\ground_truth.json`. The ground-truth JSON requires `schema_version`, `video_id`, `duration_ms`, and `boundaries_ms`. Output artifacts, settings, evaluation limitations, and review behavior are documented in [docs/LOGICAL_CONTENT_SEGMENTATION.md](docs/LOGICAL_CONTENT_SEGMENTATION.md). No representative labeled footage is available yet, so segmentation accuracy is not established.

Phases 1–3 implement local ingestion, timestamped transcription, and proposed text-derived logical content intervals. External text-only extraction, database storage, and Excel reporting remain later phases. The product remains universal digital content detection; speech-only intervals cannot establish visual-only content. See [PRODUCT_END_GOAL.md](PRODUCT_END_GOAL.md) and [PROJECT_PROGRESS_LOG.md](PROJECT_PROGRESS_LOG.md). Tests: `python -m pytest -q`.

## Digital Ad Intelligence offline pilot

From the project root use `python -m digital_content_detection.dai`. See [DAI replay and evidence](docs/DAI.md) for the G0–G4 contract, dependencies, review workflow and limits. Earlier phase restrictions describe the original CLI.
