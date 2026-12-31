from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..logging_utils import JsonlLogger
from . import ENGINE_VERSION, SCHEMA_VERSION
from .engine import SegmentationEngine, transcript_hash
from .exceptions import SegmentationConfigurationError, SegmentationError
from .features import load_transition_phrases
from .semantic import SemanticEncoder


def discover_transcripts(work_dir: Path) -> list[Path]:
    latest: dict[str, tuple[str, Path]] = {}
    for transcript_path in work_dir.glob("*/transcription/*/transcript.json"):
        metadata_path = transcript_path.parent / "transcription_metadata.json"
        try:
            data = json.loads(transcript_path.read_text(encoding="utf-8"))
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            video_id = str(data.get("video_id") or metadata.get("video_id") or "")
            if not video_id or data.get("status") not in {"completed", "no_speech", "partial"}:
                continue
            stamp = str(metadata.get("processing_timestamp_utc", ""))
            existing = latest.get(video_id)
            if existing is None or stamp > existing[0]:
                latest[video_id] = (stamp, transcript_path)
        except (OSError, ValueError, TypeError):
            continue
    return [row[1] for _, row in sorted(latest.items())]


def _atomic_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temp.replace(path)


def _atomic_text(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(data, encoding="utf-8")
    temp.replace(path)


def segmentation_fingerprint(transcript: dict[str, Any], config: dict[str, Any], phrase_version: str,
                             phrase_hash: str) -> str:
    identity = {key: value for key, value in config.items() if key not in {
        "force_reprocess", "cache", "resume", "auto_fallback", "model_cache_directory",
        "embedding_cache_directory", "max_concurrent_videos"}}
    identity["weights"] = config["weights"]
    identity["thresholds"] = config["thresholds"]
    payload = {"source_transcription_hash": transcript_hash(transcript),
               "transcription_schema_version": transcript.get("schema_version"),
               "engine_version": ENGINE_VERSION, "output_schema_version": SCHEMA_VERSION,
               "strategy_config": identity, "phrase_dictionary_version": phrase_version,
               "phrase_dictionary_sha256": phrase_hash}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


class SegmentationManager:
    def __init__(self, *, work_dir: Path, output_dir: Path, log: JsonlLogger,
                 config: dict[str, Any]):
        self.work_dir = work_dir
        self.output_dir = output_dir
        self.log = log
        self.config = config

    def process(self, transcript_path: Path, *, force: bool = False) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            return self._failure(transcript_path, "TRANSCRIPT_READ_FAILED", str(error), started)
        video_id = str(transcript.get("video_id") or transcript_path.parents[2].name)
        try:
            phrase_version, phrases = load_transition_phrases(Path(self.config["transition_phrases_file"]))
            phrase_hash = hashlib.sha256(Path(self.config["transition_phrases_file"]).read_bytes()).hexdigest()
            fingerprint = segmentation_fingerprint(transcript, self.config, phrase_version, phrase_hash)
            base_dir = self.work_dir / video_id / "segmentation"
            if self.config.get("cache", True) and self.config.get("resume", True) and not force:
                cached = self._find_cache(base_dir, fingerprint)
                if cached:
                    self.log.log(file_id=video_id, stage="segment", level="info", duration_ms=None,
                                 error_code=None, message="Reused cached logical segmentation",
                                 details={"cache": "hit", "strategy": self.config["strategy"], "path": str(cached)})
                    return {"video_id": video_id, "status": "cached", "cache": "hit", "output_dir": str(cached)}
            active_config = dict(self.config)
            output_dir = base_dir / fingerprint
            if force or output_dir.exists():
                output_dir = base_dir / f"{fingerprint}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
            encoder = SemanticEncoder(active_config) if active_config["strategy"] in {"hybrid", "semantic"} else None
            fallback_note = None
            try:
                result = SegmentationEngine(active_config, encoder=encoder).run(transcript, phrase_version, phrases)
            except SegmentationError as error:
                if not active_config.get("auto_fallback") or active_config["strategy"] == "lexical":
                    raise
                active_config["strategy"] = "lexical"
                fallback_note = f"Semantic engine failed ({error.code}); explicitly configured lexical fallback was used"
                result = SegmentationEngine(active_config).run(transcript, phrase_version, phrases)
                result["warnings"].append(fallback_note)
                result["fallback_used"] = True
                result["requested_strategy"] = self.config["strategy"]
            else:
                result["fallback_used"] = False
                result["requested_strategy"] = self.config["strategy"]
            artifacts = self._write_result(output_dir, result, transcript, fingerprint, phrase_version,
                                           phrase_hash, active_config, transcript_path)
            metrics = result["metrics"]
            status = result["status"]
            self.log.log(file_id=video_id, stage="segment", level="info", duration_ms=metrics["processing_duration_ms"],
                         error_code=None, message=f"Logical segmentation {status}: {metrics['logical_segment_count']} intervals",
                         details={"strategy": active_config["strategy"], "analysis_units": metrics["analysis_unit_count"],
                                  "candidates": metrics["candidate_count"], "accepted": metrics["accepted_boundary_count"],
                                  "review_required": metrics["review_boundary_count"], "cache": "miss", "output_dir": str(output_dir)})
            return {"video_id": video_id, "status": status, "cache": "miss", "output_dir": str(output_dir),
                    "strategy": active_config["strategy"], **metrics, "artifacts": artifacts}
        except Exception as error:
            return self._failure(transcript_path, getattr(error, "code", "SEGMENTATION_ERROR"), str(error), started)

    @staticmethod
    def _find_cache(base_dir: Path, fingerprint: str) -> Path | None:
        if not base_dir.is_dir():
            return None
        for path in base_dir.glob("*/segmentation_metadata.json"):
            try:
                metadata = json.loads(path.read_text(encoding="utf-8"))
                output = path.parent / "logical_segments.json"
                data = json.loads(output.read_text(encoding="utf-8"))
                required = ("logical_segments.jsonl", "logical_segments.txt", "boundary_candidates.jsonl",
                            "segmentation_metadata.json", "analysis_units.jsonl", "features.jsonl")
                artifacts_complete = all((path.parent / name).is_file() for name in required)
                if metadata.get("cache_fingerprint") == fingerprint and data.get("status") in {"completed", "no_speech"} and artifacts_complete:
                    return path.parent
            except (OSError, ValueError):
                continue
        return None

    def _write_result(self, output_dir: Path, result: dict[str, Any], transcript: dict[str, Any],
                      fingerprint: str, phrase_version: str, phrase_hash: str,
                      active_config: dict[str, Any], transcript_path: Path) -> dict[str, str]:
        private_keys = {"_analysis_units", "_boundary_candidates", "_features"}
        units = result.pop("_analysis_units", [])
        candidates = result.pop("_boundary_candidates", [])
        features = result.pop("_features", [])
        public_result = {key: value for key, value in result.items() if key not in private_keys}
        output_dir.mkdir(parents=True, exist_ok=True)
        candidates_data = {"schema_version": SCHEMA_VERSION, "video_id": result.get("video_id"),
                           "transcription_artifact_hash": result["transcription_artifact_hash"],
                           "candidates": candidates}
        metadata = {"schema_version": SCHEMA_VERSION, "engine_version": ENGINE_VERSION,
                    "cache_fingerprint": fingerprint, "video_id": result.get("video_id"),
                    "input_transcript_path": str(transcript_path),
                    "input_transcript_sha256": hashlib.sha256(transcript_path.read_bytes()).hexdigest(),
                    "source_sha256": transcript.get("source_sha256"), "transcription_artifact_hash": result["transcription_artifact_hash"],
                    "transcription_provider": transcript.get("provider"), "transcription_model": transcript.get("actual_model", transcript.get("model")),
                    "strategy_requested": result.get("requested_strategy"), "strategy_used": result.get("segmentation_strategy"),
                    "sensitivity": result.get("sensitivity"), "model": active_config["model"] if active_config["strategy"] != "lexical" else None,
                    "model_revision": active_config.get("model_revision"),
                    "resolved_model_revision": result.get("resolved_model_revision"),
                    "backend": active_config["backend"] if active_config["strategy"] != "lexical" else None,
                    "phrase_dictionary_version": phrase_version, "phrase_dictionary_sha256": phrase_hash,
                    "fallback_used": result.get("fallback_used", False), "metrics": result.get("metrics"),
                    "warnings": result.get("warnings"), "processed_at_utc": result.get("processed_at_utc"),
                    "configuration": result.get("configuration")}
        segment_lines = [json.dumps(row, ensure_ascii=False) for row in public_result["segments"]]
        candidate_lines = [json.dumps(row, ensure_ascii=False) for row in candidates]
        feature_lines = [json.dumps(row, ensure_ascii=False) for row in features]
        unit_lines = [json.dumps(row, ensure_ascii=False) for row in units]
        text_lines = [f"VIDEO: {transcript.get('source_filename', '')}",
                      f"STRATEGY: {public_result['segmentation_strategy']}",
                      f"STATUS: {public_result['status']}", ""]
        for segment in public_result["segments"]:
            text_lines.extend([f"[{segment['content_segment_id']}] [{segment['start_time']} - {segment['end_time']}]",
                               f"REVIEW: {'yes' if segment['needs_review'] else 'no'}",
                               segment["text"], ""])
        paths = {
            "logical_segments.json": output_dir / "logical_segments.json",
            "logical_segments.jsonl": output_dir / "logical_segments.jsonl",
            "logical_segments.txt": output_dir / "logical_segments.txt",
            "boundary_candidates.json": output_dir / "boundary_candidates.json",
            "boundary_candidates.jsonl": output_dir / "boundary_candidates.jsonl",
            "analysis_units.jsonl": output_dir / "analysis_units.jsonl",
            "features.jsonl": output_dir / "features.jsonl",
            "segmentation_metadata.json": output_dir / "segmentation_metadata.json",
        }
        _atomic_json(paths["logical_segments.json"], public_result)
        _atomic_text(paths["logical_segments.jsonl"], "\n".join(segment_lines) + ("\n" if segment_lines else ""))
        _atomic_text(paths["logical_segments.txt"], "\n".join(text_lines).rstrip() + "\n")
        _atomic_json(paths["boundary_candidates.json"], candidates_data)
        _atomic_text(paths["boundary_candidates.jsonl"], "\n".join(candidate_lines) + ("\n" if candidate_lines else ""))
        _atomic_text(paths["analysis_units.jsonl"], "\n".join(unit_lines) + ("\n" if unit_lines else ""))
        _atomic_text(paths["features.jsonl"], "\n".join(feature_lines) + ("\n" if feature_lines else ""))
        _atomic_json(paths["segmentation_metadata.json"], metadata)
        return {name: str(path) for name, path in paths.items()}

    def _failure(self, path: Path, code: str, message: str, started: float) -> dict[str, Any]:
        elapsed = round((time.perf_counter() - started) * 1000)
        self.log.log(file_id=path.parent.parent.parent.name, stage="segment", level="error",
                     duration_ms=elapsed, error_code=code, message=message[:1000])
        return {"video_id": path.parent.parent.parent.name, "status": "failed", "error_code": code,
                "message": message[:1000], "processing_duration_ms": elapsed}


def load_transition_dictionary(config: dict[str, Any]) -> tuple[str, list[dict[str, str]], str]:
    path = Path(config["transition_phrases_file"])
    version, entries = load_transition_phrases(path)
    return version, entries, hashlib.sha256(path.read_bytes()).hexdigest()
