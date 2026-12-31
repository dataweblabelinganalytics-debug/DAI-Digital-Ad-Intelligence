# Phase 3: local logical content segmentation

## Scope

This component proposes logical content intervals from an existing timestamped transcript. It is platform- and genre-neutral: a local video may be a creator upload, podcast, tutorial, entertainment program, sports recording, advertisement, or another digital video. It does not assume broadcast schedules, channels, news stories, or television breaks.

Phase 3 reads transcript text and timestamps only. It does not inspect video frames, detect scene cuts, run OCR, classify ads, identify speakers, or call an external AI service. Transition words are evidence, not semantic labels. No content category, sponsor identity, or visual-only event is inferred.

## Processing

`dcds segment` discovers the latest completed, no-speech, or partial transcript per video under `work/<video_id>/transcription/`. It builds stable analysis units from word timestamps where available. Segment-only input remains at segment granularity; the engine does not invent internal word times or split long un-timestamped text. Unicode-normalized text is used only for analysis; original transcript text and source IDs remain in outputs.

Strategies:

- `hybrid` (default): multilingual sentence embeddings plus lexical change, configured transition cues, and transcript-gap evidence.
- `semantic`: embeddings only.
- `lexical`: Unicode word and character n-gram similarity plus transition and transcript-gap evidence. It runs without model dependencies and is useful as a baseline.

Hybrid scores are weighted only across available signals and normalized to 0–1. Local smoothing and peak checks reduce repeated nearby candidates. A cue phrase by itself cannot force a cut; contextual evidence is required. Sensitivity profiles select configured thresholds, not guaranteed accuracy settings. If the requested semantic engine fails, the job fails by default. `AUTO_SEGMENTATION_FALLBACK=true` explicitly allows a warning-bearing lexical fallback.

The model default is `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, pinned in `config/settings.yaml` to revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. Its model card describes a 384-dimensional model supporting 50 languages under Apache-2.0. The configured Sentence Transformers ONNX extra is pinned to 5.1.2 for the supported Transformers 4.x dependency range. Embeddings run locally on CPU. Model weights may download on first use unless `local_files_only` is enabled. No silent backend switch is made. See the [model card](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) and [Sentence Transformers documentation](https://sbert.net/docs/sentence_transformer/usage/onnx.html).

## Timeline and review behavior

Output intervals cover the media timeline from 0 to `video_duration_ms`, with adjacent endpoints shared. Only transcript-covered units are owned by an interval; context is separately marked and never changes word ownership. Boundary times are placed in the gap between adjacent analysis units (or the touching timestamp if there is no gap), with the full uncertainty interval preserved. Unobserved leading, internal, and trailing intervals are listed independently; a transcript gap is not reported as confirmed acoustic silence. Missing audio-to-video timeline mapping, partial transcripts, overlapping/uncertain units, and short weak intervals require review.

The segmentation layer honors the upstream transcript timestamps as supplied. Phase 2's current offset/timestamp accuracy has not been validated against representative labeled footage; plausible range checks do not prove timestamp accuracy. Read [TRANSCRIPTION_ENGINE.md](TRANSCRIPTION_ENGINE.md) for that known limitation.

## Commands and configuration

```powershell
python -m pip install -e '.[segmentation-semantic]'
python -m digital_content_detection doctor
python -m digital_content_detection segment
python -m digital_content_detection segment --strategy lexical --sensitivity conservative --file-id VIDEO_ID
python -m digital_content_detection segment --force
```

`doctor` checks configuration and installed runtime packages without downloading weights. Configure model/backend/thread count, analysis unit lengths, context sizes, score weights, thresholds, cache, explicit fallback, review thresholds, and the transition phrase dictionary in `config/settings.yaml`; selected options can be overridden through `.env`. If overriding `EMBEDDING_MODEL`, also pin its matching `EMBEDDING_MODEL_REVISION`. The phrase list in `config/transition_phrases.yaml` is versioned and contains English, Devanagari Hindi, and romanized Hindi examples. Extend it for the project's evaluation language mix and inspect possible quoted or incidental matches.

Phase 3 writes text and JSON artifacts only; clip export is not part of this phase.

## Artifacts and cache

Artifacts are versioned under `work/<video_id>/segmentation/<fingerprint>/`:

- `logical_segments.json`, `.jsonl`, `.txt`: contiguous timeline intervals, original text, owned source IDs, neighboring context, scores, and review fields.
- `boundary_candidates.json` and `.jsonl`: accepted and rejected candidates, evidence, cue matches, neighboring unit/line/word IDs, uncertainty and decisions. Timeline start/end are explicit endpoint candidates.
- `analysis_units.jsonl`, `features.jsonl`: unit construction and per-candidate feature values.
- `segmentation_metadata.json`: source transcript hash, model/backend/revision when resolved, config, phrase dictionary hash, fallback state, warnings, and runtime metrics.

The cache fingerprint includes normalized source transcript contents, engine/schema version, strategy configuration, and phrase dictionary version and hash. Completed/no-speech outputs are resumable; partial results are not cache-complete. `--force` writes a new version and preserves older artifacts. Embedding cache entries are keyed by model, revision, backend, and text.

## Ground truth and evaluation

Create a manually reviewed reference JSON (timestamps in the source video timeline):

```json
{
  "schema_version": "1.0",
  "video_id": "example-video",
  "duration_ms": 60000,
  "boundaries_ms": [15000, 42000]
}
```

Run `python -m digital_content_detection segment-eval --prediction PATH\logical_segments.json --reference PATH\ground_truth.json --tolerances-seconds 2,5`. The evaluator performs one-to-one boundary matching and reports precision, recall, F1, false splits, missed boundaries, mean absolute boundary deviation, Pk, and WindowDiff. This is evaluation tooling, not a claim that the current threshold/model is accurate.

No representative manually labeled project footage is currently available. Language coverage (especially code-switched Hindi/Hinglish), short ad transitions, false split/merge rates, visual-only content, and production runtime remain unvalidated. The required next quality step is a stratified labeled set spanning unrelated genres, with tuning kept separate from held-out evaluation. No Phase 4 work is included here.
