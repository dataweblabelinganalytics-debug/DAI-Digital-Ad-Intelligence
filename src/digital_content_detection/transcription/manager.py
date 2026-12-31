from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import tempfile
import time
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..logging_utils import JsonlLogger
from ..media import sha256_file
from . import ADAPTER_VERSION, SCHEMA_VERSION
from .base import TranscriptionProvider
from .chunking import make_audio_chunks
from .exceptions import ConfigurationError, TranscriptionError
from .metrics import ProcessMetrics
from .normalization import dedupe_chunk_words, serialize_text
from .registry import REGISTRY
from .schemas import ProviderResult, SpeechSegment
from .timestamps import format_ms, validate_segments


def discover_ingested_manifests(work_dir: Path) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for manifest_path in work_dir.glob("*/*/manifest.json"):
        try:
            row = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if row.get("status") != "ingested" or not row.get("file_id") or not row.get("audio", {}).get("path"):
            continue
        audio = Path(row["audio"]["path"])
        if not audio.is_file():
            row["transcription_input_error"] = "MISSING_AUDIO_ARTIFACT"
        else:
            row["audio_artifact_sha256"] = sha256_file(audio)
        previous = by_id.get(row["file_id"])
        if previous is None or str(row.get("ingested_at_utc", "")) > str(previous.get("ingested_at_utc", "")):
            row["manifest_path"] = str(manifest_path)
            by_id[row["file_id"]] = row
    return sorted(by_id.values(), key=lambda row: (str(row.get("path", "")).casefold(), row["file_id"]))


def _json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _write_atomic(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(value, encoding="utf-8")
    tmp.replace(path)


def _fingerprint(source: dict[str, Any], config: dict[str, Any]) -> str:
    relevant = {k: v for k, v in config.items() if k not in {
        "allow_cloud", "allow_paid", "provider_hard_spending_limit_configured", "free_quota_max_minutes",
        "max_retries", "request_timeout_seconds", "poll_interval_seconds", "max_poll_seconds",
        "force_reprocess", "cache", "resume", "providers"}}
    relevant["provider_settings"] = config.get("providers", {}).get(config["provider"], {})
    if config["provider"] == "faster_whisper":
        relevant.update({k: config.get(k) for k in ("device", "compute_type", "cpu_threads", "num_workers", "beam_size",
                      "vad_filter", "vad_parameters", "model_cache_directory", "model_revision", "model_path", "local_files_only")})
    else:
        provider_settings = config.get("providers", {}).get(config["provider"], {})
        relevant.update(provider_settings)
    payload = {"source_sha256": source.get("sha256"), "audio_sha256": source.get("audio_artifact_sha256"),
               "timeline": source.get("audio"), "schema_version": SCHEMA_VERSION,
               "adapter_version": ADAPTER_VERSION, "settings": relevant}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _load_cached(base_dir: Path, fingerprint: str) -> Path | None:
    if not base_dir.exists():
        return None
    for metadata_path in base_dir.glob("*/transcription_metadata.json"):
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            json_path = metadata_path.parent / "transcript.json"
            if metadata.get("cache_fingerprint") == fingerprint and metadata.get("status") in {"completed", "no_speech"} and json_path.is_file():
                loaded = json.loads(json_path.read_text(encoding="utf-8"))
                if loaded.get("status") == metadata.get("status"):
                    return metadata_path.parent
        except Exception:
            continue
    return None


def _wave_duration(path: Path) -> int:
    with wave.open(str(path), "rb") as f:
        return round(1000 * f.getnframes() / f.getframerate())


def _provider_chunks(provider: TranscriptionProvider, audio: Path, temp_dir: Path,
                     config: dict[str, Any]) -> tuple[list[Any], int]:
    caps = provider.capabilities
    custom = int(config.get("chunk_duration_seconds", 0) or 0)
    if provider.name == "faster_whisper" and custom <= 0:
        custom = int(config.get("local_chunk_duration_seconds", 1800))
    if provider.name != "faster_whisper" and custom <= 0:
        custom = 2**31 - 1
    max_duration = caps.max_audio_duration_seconds
    if config.get("max_audio_duration_seconds"):
        user_max = float(config["max_audio_duration_seconds"])
        if max_duration:
            max_duration = min(max_duration, user_max)
        else:
            max_duration = user_max
    max_bytes = caps.max_file_bytes
    if provider.name == "faster_whisper":
        max_bytes = None
    elif config.get("max_cloud_audio_bytes"):
        max_bytes = min(max_bytes, int(config["max_cloud_audio_bytes"])) if max_bytes else int(config["max_cloud_audio_bytes"])
    if custom <= 0:
        custom = 2**31 - 1
    overlap = float(config.get("chunk_overlap_seconds", 0))
    return make_audio_chunks(audio, temp_dir, chunk_seconds=custom, overlap_seconds=overlap,
                             max_duration_seconds=max_duration, max_file_bytes=max_bytes)


def _usage_minutes(log_path: Path) -> float:
    if not log_path.exists():
        return 0.0
    total = 0.0
    with log_path.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                item = json.loads(line)
                if item.get("provider") != "faster_whisper":
                    total += float(item.get("reserved_audio_ms", 0)) / 60_000
            except (ValueError, TypeError):
                continue
    return total


def _authorize_cloud(config: dict[str, Any], duration_ms: int, usage_path: Path) -> None:
    if not config.get("allow_cloud"):
        raise ConfigurationError("CLOUD_TRANSCRIPTION_DISABLED", "Cloud transcription is disabled; set ALLOW_CLOUD_TRANSCRIPTION=true only after authorizing audio upload")
    limit_seconds = config.get("max_audio_duration_seconds")
    if limit_seconds and duration_ms > float(limit_seconds) * 1000:
        raise ConfigurationError("AUDIO_DURATION_LIMIT", f"Audio duration exceeds configured limit of {limit_seconds} seconds")
    if config.get("allow_paid"):
        return
    if not config.get("provider_hard_spending_limit_configured") or float(config.get("free_quota_max_minutes", 0)) <= 0:
        raise ConfigurationError("PAID_TRANSCRIPTION_NOT_AUTHORIZED", "This provider cannot reliably verify free quota. Set an external provider hard-spending limit and configured free_quota_max_minutes, or explicitly set ALLOW_PAID_TRANSCRIPTION=true")
    used = _usage_minutes(usage_path)
    if used + duration_ms / 60_000 > float(config["free_quota_max_minutes"]):
        raise ConfigurationError("LOCAL_FREE_QUOTA_LIMIT", "Configured local cloud-audio duration cap would be exceeded; provider-side usage is not queried")


def _record_usage(path: Path, *, source: dict[str, Any], config: dict[str, Any], duration_ms: int,
                  cache_fingerprint: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "file_id": source.get("file_id"),
           "provider": config["provider"], "model": config["model"], "reserved_audio_ms": duration_ms,
           "cache_fingerprint": cache_fingerprint, "note": "Reserved before upload; conservative even if provider rejects the request"}
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _merge_chunk_results(chunks: list[tuple[Any, ProviderResult]], *, duration_ms: int) -> tuple[list[SpeechSegment], list[str], Any, int, str | None, float | None, str | None]:
    segments: list[SpeechSegment] = []
    warnings: list[str] = []
    raw_parts = []
    dupes = 0
    language, language_confidence, actual_model = None, None, None
    for chunk, result in chunks:
        raw_parts.append({"chunk_id": chunk.chunk_id, "start_ms": chunk.start_ms, "end_ms": chunk.end_ms,
                          "provider_request_id": result.request_id, "response": _redact_raw(result.raw)})
        warnings.extend(result.warnings)
        language = language or result.detected_language
        language_confidence = language_confidence if language_confidence is not None else result.language_confidence
        actual_model = actual_model or result.actual_model
        for segment in result.segments:
            segments.append(__import__("digital_content_detection.transcription.timestamps", fromlist=["shift_segment"]).shift_segment(segment, chunk.start_ms, chunk.chunk_id))
    segments = sorted(segments, key=lambda s: (s.start_ms, s.end_ms, s.text))
    all_words, dupes = dedupe_chunk_words(segments)
    if dupes:
        warnings.append(f"Removed {dupes} exact word duplicates whose text and timing coincided in chunk overlap")
    # Word deduplication never removes non-overlap repeated speech. Segment-level vendor text is retained.
    if not all_words:
        for i, segment in enumerate(segments):
            segment.segment_id = f"{segment.chunk_id or 'C0001'}-S{i:05d}"
        return segments, warnings, {"chunks": raw_parts}, dupes, language, language_confidence, actual_model
    retained_keys = {(w.start_ms, w.end_ms, w.text, w.chunk_id) for w in all_words}
    for segment in segments:
        segment.words = [w for w in segment.words if (w.start_ms, w.end_ms, w.text, w.chunk_id) in retained_keys]
        if not segment.words:
            continue
        # If word removals emptied a duplicated segment, drop that overlapping duplicate row only.
    segments = [s for s in segments if s.words]
    # Deduplicate same-provider segment copies at identical timeline positions across chunk overlap.
    final_segments: list[SpeechSegment] = []
    for segment in segments:
        key = (" ".join(segment.text.casefold().split()), segment.start_ms, segment.end_ms)
        previous = next((p for p in final_segments if (" ".join(p.text.casefold().split()), p.start_ms, p.end_ms) == key), None)
        if previous:
            continue
        final_segments.append(segment)
    final_segments.sort(key=lambda s: (s.start_ms, s.end_ms))
    return final_segments, warnings, {"chunks": raw_parts}, dupes, language, language_confidence, actual_model


class TranscriptionManager:
    def __init__(self, *, work_dir: Path, output_dir: Path, log: JsonlLogger,
                 config: dict[str, Any], env: dict[str, str]):
        self.work_dir = work_dir
        self.output_dir = output_dir
        self.log = log
        self.config = config
        self.env = env
        self.provider: TranscriptionProvider | None = None

    def _get_provider(self) -> TranscriptionProvider:
        if self.provider is None:
            from .registry import get_provider
            registration = REGISTRY[self.config["provider"]]
            self.provider = get_provider(self.config["provider"])
            selected = dict(self.config)
            selected.update(self.config.get("providers", {}).get(self.config["provider"], {}))
            self.provider.validate(selected, self.env)
            if self.config.get("require_word_timestamps") and not registration.capabilities.word_timestamps:
                raise ConfigurationError("WORD_TIMESTAMPS_UNSUPPORTED", f"{self.config['provider']} does not support word timestamps")
            if self.config.get("require_segment_timestamps") and not registration.capabilities.segment_timestamps:
                raise ConfigurationError("SEGMENT_TIMESTAMPS_UNSUPPORTED", f"{self.config['provider']} does not support segment timestamps")
        return self.provider

    def process(self, source: dict[str, Any], *, force: bool | None = None) -> dict[str, Any]:
        file_id = source["file_id"]
        started = time.monotonic()
        audio_path = Path(source.get("audio", {}).get("path", ""))
        base_dir = self.output_dir / file_id / "transcription"
        fingerprint = _fingerprint(source, self.config)
        do_force = self.config.get("force_reprocess", False) if force is None else force
        if self.config.get("cache", True) and self.config.get("resume", True) and not do_force:
            cached = _load_cached(base_dir, fingerprint)
            if cached:
                meta = json.loads((cached / "transcription_metadata.json").read_text(encoding="utf-8"))
                self.log.log(file_id=file_id, stage="transcribe", level="info", duration_ms=0,
                             error_code=None, message="Reused valid cached transcription",
                             details={"provider": self.config["provider"], "model": self.config["model"], "cache": "hit", "path": str(cached)})
                return {"file_id": file_id, "status": meta["status"], "cache": "hit", "output_dir": str(cached)}
        if not audio_path.is_file():
            return self._failure(source, "MISSING_AUDIO_ARTIFACT", f"Extracted audio artifact not found: {audio_path}", started)
        if source.get("transcription_input_error"):
            return self._failure(source, source["transcription_input_error"], "Ingestion manifest references a missing audio artifact", started)
        metrics = ProcessMetrics()
        try:
            duration_ms = _wave_duration(audio_path)
            if duration_ms <= 0:
                raise TranscriptionError("EMPTY_AUDIO_ARTIFACT", "Extracted WAV has no frames")
            provider = self._get_provider()
            provider_config = dict(self.config)
            provider_config.update(self.config.get("providers", {}).get(self.config["provider"], {}))
            provider_config["model"] = self.config["model"]
            provider_config["language"] = provider_config.get("language", self.config.get("language"))
            provider_config.update({"require_word_timestamps": self.config.get("require_word_timestamps", True),
                                    "require_segment_timestamps": self.config.get("require_segment_timestamps", True),
                                    "request_timeout_seconds": self.config.get("request_timeout_seconds", 120),
                                    "max_retries": self.config.get("max_retries", 3),
                                    "poll_interval_seconds": self.config.get("poll_interval_seconds", 3),
                                    "max_poll_seconds": self.config.get("max_poll_seconds", 7200)})
            self.work_dir.mkdir(parents=True, exist_ok=True)
            usage_path = self.output_dir / "cloud_usage.jsonl"
            with tempfile.TemporaryDirectory(prefix=f"dcds-{file_id}-", dir=str(self.work_dir)) as temp:
                chunks, chunked_duration = _provider_chunks(provider, audio_path, Path(temp), provider_config)
                root = base_dir / fingerprint
                if do_force:
                    root = base_dir / f"{fingerprint}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
                chunk_dir = root / "chunk_results"
                reserved_ms = 0
                for chunk in chunks:
                    chunk_file = chunk_dir / f"{chunk.chunk_id}.json"
                    state_file = chunk_dir / f"{chunk.chunk_id}.job_state.json"
                    if not (chunk_file.exists() and self.config.get("resume", True) and not do_force):
                        state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
                        # An existing async job ID means this invocation resumes polling rather than creating a billable job.
                        if not state.get("transcript_id"):
                            reserved_ms += max(0, chunk.end_ms - chunk.start_ms)
                if self.config["provider"] != "faster_whisper" and reserved_ms:
                    _authorize_cloud(self.config, reserved_ms, usage_path)
                    _record_usage(usage_path, source=source, config=self.config,
                                  duration_ms=reserved_ms, cache_fingerprint=fingerprint)
                results: list[tuple[Any, ProviderResult]] = []
                failures: list[dict[str, str]] = []
                for chunk in chunks:
                    chunk_file = chunk_dir / f"{chunk.chunk_id}.json"
                    state_file = chunk_dir / f"{chunk.chunk_id}.job_state.json"
                    try:
                        if chunk_file.exists() and self.config.get("resume", True) and not do_force:
                            saved = json.loads(chunk_file.read_text(encoding="utf-8"))
                            result = _provider_result_from_cache(saved)
                        else:
                            result = provider.transcribe(Path(chunk.path), config=provider_config, env=self.env,
                                                         state_path=state_file)
                            validate_segments(result.segments, max(chunk.end_ms - chunk.start_ms, duration_ms))
                            _json_atomic(chunk_file, _provider_result_to_cache(result))
                        results.append((chunk, result))
                    except Exception as e:
                        code = getattr(e, "code", "TRANSCRIPTION_ERROR")
                        failures.append({"chunk_id": chunk.chunk_id, "error_code": code, "message": _safe_error(e, self.env)})
                        self.log.log(file_id=file_id, stage="transcribe_chunk", level="error", duration_ms=None,
                                     error_code=code, message=f"Transcription chunk {chunk.chunk_id} failed: {_safe_error(e, self.env)}",
                                     exception=type(e).__name__, details={"provider": self.config["provider"], "model": self.config["model"]})
                segments, warnings, raw, duplicates, language, language_confidence, actual_model = _merge_chunk_results(results, duration_ms=duration_ms)
            segments = validate_segments(segments, duration_ms)
            if failures:
                warnings.append(f"{len(failures)} of {len(chunks)} transcription chunks failed; output is partial")
            if not segments and not failures:
                status = "no_speech"
            else:
                status = "partial" if failures else "completed"
            repeated = _repeated_segment_warning(segments)
            if repeated:
                warnings.append(repeated)
            warnings.append("Explicit silence/VAD speech-span timestamps are unavailable from this provider output; silence_intervals is empty.")
            body, text, jsonl = serialize_text(segments, detected_language=language, video_duration_ms=duration_ms,
                                               video_id=file_id, source_filename=Path(source.get("path", "")).name,
                                               provider=self.config["provider"], model=self.config["model"])
            body.update({"source_sha256": source.get("sha256"), "actual_model": actual_model or self.config["model"],
                         "language_confidence": language_confidence, "status": status,
                         "audio_stream": {k: v for k, v in source.get("audio", {}).items() if k not in {"path"}},
                         "audio_timeline_mapping": source.get("audio", {}).get("timeline_mapping"),
                         "capabilities": provider.capabilities.to_dict(),
                         "warnings": warnings, "errors": failures,
                         "quality_indicators": {"speech_segment_count": len(segments),
                                                "word_count": sum(len(s.words) for s in segments),
                                                "timestamp_validation": "passed",
                                                "overlap_duplicate_words_removed": duplicates,
                                                "confidence_semantics": "Provider-native values are not calibrated or comparable across providers"}})
            elapsed = time.monotonic() - started
            rtf = elapsed / (duration_ms / 1000) if duration_ms > 0 else None
            resource_metrics = metrics.finish()
            provider_request_ids = [result.request_id for _, result in results if result.request_id]
            model_init_times = [(result.raw or {}).get("model_initialization_duration_ms")
                                for _, result in results if isinstance(result.raw, dict)
                                and (result.raw or {}).get("model_initialization_duration_ms") is not None]
            output_dir = root
            metadata = {"schema_version": SCHEMA_VERSION, "cache_fingerprint": fingerprint, "status": status,
                        "video_id": file_id, "source_sha256": source.get("sha256"),
                        "audio_artifact_sha256": source.get("audio_artifact_sha256"),
                        "provider": self.config["provider"], "provider_adapter_version": provider.version,
                        "requested_model": self.config["model"], "actual_model": actual_model or self.config["model"],
                        "model_initialization_duration_ms": sum(model_init_times) if model_init_times else None,
                        "provider_request_ids": provider_request_ids,
                        "model_revision": self.config.get("model_revision"), "device": self.config.get("device"),
                        "compute_type": self.config.get("compute_type"), "audio_duration_ms": duration_ms,
                        "processed_audio_duration_ms": chunked_duration, "processing_duration_ms": round(elapsed * 1000),
                        "real_time_factor": rtf, "processing_timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "resource_metrics": resource_metrics,
                        "configuration": _safe_configuration(self.config),
                        "chunk_count": len(chunks), "successful_chunks": len(results), "failed_chunks": failures,
                        "timestamp_validation": "passed", "warnings": warnings,
                        "output_directory": str(output_dir), "platform": platform.platform()}
            output_dir.mkdir(parents=True, exist_ok=True)
            _json_atomic(output_dir / "transcript.json", body)
            _write_atomic(output_dir / "transcript.txt", text)
            _write_atomic(output_dir / "segments.jsonl", jsonl)
            _write_atomic(output_dir / "transcript.jsonl", jsonl)
            _json_atomic(output_dir / "transcription_metadata.json", metadata)
            _json_atomic(output_dir / "raw_provider_response.json", raw)
            self.log.log(file_id=file_id, stage="transcribe", level="info" if status in {"completed", "no_speech"} else "warning",
                         duration_ms=round(elapsed * 1000), error_code=None if status != "partial" else "PARTIAL_TRANSCRIPTION",
                         message=f"Transcription {status}: {len(segments)} speech segments",
                         details={"provider": self.config["provider"], "model": self.config["model"],
                                  "actual_model": actual_model or self.config["model"], "audio_duration_ms": duration_ms,
                                  "processed_audio_duration_ms": chunked_duration, "word_count": sum(len(s.words) for s in segments),
                                  "detected_language": language, "real_time_factor": rtf,
                                  "resource_metrics": resource_metrics,
                                  "timestamp_validation": "passed", "output_dir": str(output_dir)})
            return {"file_id": file_id, "status": status, "cache": "miss", "output_dir": str(output_dir),
                    "audio_duration_ms": duration_ms, "processing_duration_ms": round(elapsed * 1000),
                    "real_time_factor": rtf, "segment_count": len(segments),
                    "word_count": sum(len(s.words) for s in segments), "resource_metrics": resource_metrics,
                    "errors": failures}
        except Exception as e:
            return self._failure(source, getattr(e, "code", "TRANSCRIPTION_ERROR"), _safe_error(e, self.env), started,
                                 exception=type(e).__name__, metrics=metrics)

    def _failure(self, source: dict[str, Any], code: str, message: str, started: float,
                 exception: str | None = None, metrics: ProcessMetrics | None = None) -> dict[str, Any]:
        file_id = source["file_id"]
        elapsed = round((time.monotonic() - started) * 1000)
        resource_metrics = metrics.finish() if metrics else {}
        self.log.log(file_id=file_id, stage="transcribe", level="error", duration_ms=elapsed,
                     error_code=code, message=message, exception=exception,
                     details={"provider": self.config.get("provider"), "model": self.config.get("model"),
                              "resource_metrics": resource_metrics})
        return {"file_id": file_id, "status": "failed", "error_code": code, "message": message,
                "processing_duration_ms": elapsed, "resource_metrics": resource_metrics}

    def close(self) -> None:
        if self.provider:
            self.provider.close()


def _provider_result_to_cache(result: ProviderResult) -> dict[str, Any]:
    return {"detected_language": result.detected_language, "language_confidence": result.language_confidence,
            "actual_model": result.actual_model, "request_id": result.request_id, "raw": _redact_raw(result.raw),
            "warnings": result.warnings, "processed_audio_duration_ms": result.processed_audio_duration_ms,
            "segments": [{"text": s.text, "start_ms": s.start_ms, "end_ms": s.end_ms,
                          "language": s.language, "speaker_id": s.speaker_id, "confidence": s.confidence,
                          "quality": s.quality, "segment_id": s.segment_id,
                          "words": [w.to_dict() for w in s.words]} for s in result.segments]}


def _provider_result_from_cache(data: dict[str, Any]) -> ProviderResult:
    from .schemas import Word
    segments = []
    for s in data.get("segments", []):
        words = [Word(w["text"], w["start_ms"], w["end_ms"], w.get("confidence"), w.get("speaker_id"), w.get("chunk_id"))
                 for w in s.get("words", [])]
        segments.append(SpeechSegment(s["text"], s["start_ms"], s["end_ms"], words, s.get("language"),
                                      s.get("speaker_id"), s.get("confidence"), s.get("quality", {}),
                                      None, s.get("segment_id")))
    return ProviderResult(segments, data.get("detected_language"), data.get("language_confidence"),
                          data.get("actual_model"), data.get("request_id"), data.get("raw"),
                          data.get("warnings", []), data.get("processed_audio_duration_ms", 0))


def _safe_configuration(config: dict[str, Any]) -> dict[str, Any]:
    secret_words = ("key", "token", "credential", "authorization", "secret")
    def clean(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: ("<redacted>" if any(s in k.casefold() for s in secret_words) else clean(v)) for k, v in obj.items()}
        if isinstance(obj, list):
            return [clean(v) for v in obj]
        if isinstance(obj, Path):
            return str(obj)
        return obj
    return clean({k: v for k, v in config.items() if k != "providers"} | {"provider_options": config.get("providers", {}).get(config.get("provider"), {})})


def _redact_raw(value: Any, key: str = "") -> Any:
    """Strip credentials and temporary media URLs before raw responses reach disk."""
    sensitive = ("key", "token", "credential", "authorization", "secret", "password", "signature")
    if any(word in key.casefold() for word in sensitive):
        return "<redacted>"
    if key.casefold() in {"url", "upload_url", "signed_url", "download_url", "audio_url"}:
        return "<redacted-url>" if value else value
    if isinstance(value, dict):
        return {str(k): _redact_raw(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_raw(v) for v in value]
    if isinstance(value, str):
        result = value
        for name in ("ASSEMBLYAI_API_KEY", "DEEPGRAM_API_KEY", "SARVAM_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "AZURE_SPEECH_KEY"):
            secret = os.environ.get(name)
            if secret:
                result = result.replace(secret, "<redacted>")
        result = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*", r"\1<redacted>", result)
        result = re.sub(r"(?i)([?&](?:token|key|signature|sig|credential)=)[^&#\s]+", r"\1<redacted>", result)
        return result
    return value


def _safe_error(error: Exception, env: dict[str, str] | None = None) -> str:
    message = str(error)
    secrets = set()
    for name in ("ASSEMBLYAI_API_KEY", "DEEPGRAM_API_KEY", "SARVAM_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "AZURE_SPEECH_KEY"):
        secret = (env or {}).get(name) or os.environ.get(name)
        if secret:
            secrets.add(secret)
    message = _redact_raw(message)
    for secret in secrets:
        message = message.replace(secret, "<redacted>")
    return message[:1000]


def _repeated_segment_warning(segments: list[SpeechSegment]) -> str | None:
    previous = None
    for segment in segments:
        text = " ".join(segment.text.casefold().split())
        if text and text == previous:
            return "Repeated adjacent transcript segments were retained for review; no potentially legitimate speech was removed."
        previous = text
    return None
