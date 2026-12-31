from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..config import AppConfig
from .exceptions import SegmentationConfigurationError


def _bool(value: Any) -> bool:
    return str(value).strip().casefold() in {"1", "true", "yes", "on"}


def build_segmentation_config(app: AppConfig, env: dict[str, str] | None = None) -> dict[str, Any]:
    source = dict(app.raw.get("segmentation", {}))
    env = env or os.environ
    weights = dict(source.get("weights", {}))
    thresholds = dict(source.get("thresholds", {}))
    result: dict[str, Any] = {
        "enabled": _bool(env.get("SEGMENTATION_ENABLED", source.get("enabled", True))),
        "strategy": env.get("SEGMENTATION_STRATEGY", source.get("strategy", "hybrid")).casefold(),
        "sensitivity": env.get("SEGMENTATION_SENSITIVITY", source.get("sensitivity", "balanced")).casefold(),
        "model": env.get("EMBEDDING_MODEL", source.get("model") or app.raw.get("models", {}).get("segmentation_name") or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        "model_revision": env.get("EMBEDDING_MODEL_REVISION") or source.get("model_revision"),
        "backend": env.get("EMBEDDING_BACKEND", source.get("backend", "onnx")).casefold(),
        "device": env.get("EMBEDDING_DEVICE", source.get("device", "cpu")).casefold(),
        "cpu_threads": int(env.get("EMBEDDING_CPU_THREADS", source.get("cpu_threads", 2))),
        "batch_size": int(env.get("EMBEDDING_BATCH_SIZE", source.get("batch_size", 8))),
        "model_cache_directory": _path(app.root, source.get("model_cache_directory", "work/models/segmentation")),
        "embedding_cache_directory": _path(app.root, source.get("embedding_cache_directory", "work/cache/segmentation_embeddings")),
        "local_files_only": _bool(source.get("local_files_only", False)),
        "target_unit_seconds": float(source.get("target_unit_seconds", 10)),
        "max_unit_seconds": float(source.get("max_unit_seconds", 20)),
        "left_context_units": int(source.get("left_context_units", 3)),
        "right_context_units": int(source.get("right_context_units", 3)),
        "include_context_units": int(source.get("include_context_units", 3)),
        "normalize_unicode": str(source.get("normalize_unicode", "NFC")),
        "strip_punctuation": _bool(source.get("strip_punctuation", False)),
        "punctuation_handling": str(source.get("punctuation_handling", "preserve")),
        "speech_gap_threshold_seconds": float(source.get("speech_gap_threshold_seconds", 2)),
        "short_segment_review_seconds": float(source.get("short_segment_review_seconds", 3)),
        "weights": {k: float(weights.get(k, d)) for k, d in {"semantic": .50, "lexical": .15, "transition": .25, "gap": .10}.items()},
        "thresholds": {k: float(thresholds.get(k, d)) for k, d in {"conservative": .68, "balanced": .54, "sensitive": .42}.items()},
        "strong_transition_threshold": float(source.get("strong_transition_threshold", .80)),
        "contextual_support_threshold": float(source.get("contextual_support_threshold", .30)),
        "auto_fallback": _bool(env.get("AUTO_SEGMENTATION_FALLBACK", source.get("auto_fallback", False))),
        "cache": _bool(env.get("SEGMENTATION_CACHE", source.get("cache", True))),
        "resume": _bool(env.get("SEGMENTATION_RESUME", source.get("resume", True))),
        "force_reprocess": _bool(env.get("SEGMENTATION_FORCE_REPROCESS", source.get("force_reprocess", False))),
        "max_concurrent_videos": int(source.get("max_concurrent_videos", 1)),
        "transition_phrases_file": _path(app.root, source.get("transition_phrases_file", "config/transition_phrases.yaml")),
    }
    validate_segmentation_config(result)
    return result


def _path(root: Path, value: Any) -> Path:
    path = Path(str(value)).expanduser()
    return path if path.is_absolute() else (root / path).resolve()


def validate_segmentation_config(config: dict[str, Any]) -> None:
    if config["strategy"] not in {"hybrid", "semantic", "lexical"}:
        raise SegmentationConfigurationError("INVALID_STRATEGY", "strategy must be hybrid, semantic, or lexical")
    if config["sensitivity"] not in {"conservative", "balanced", "sensitive"}:
        raise SegmentationConfigurationError("INVALID_SENSITIVITY", "sensitivity must be conservative, balanced, or sensitive")
    if config["backend"] not in {"onnx", "torch"}:
        raise SegmentationConfigurationError("INVALID_BACKEND", "backend must be onnx or torch; backend fallback is never automatic")
    if config["device"] != "cpu":
        raise SegmentationConfigurationError("UNSUPPORTED_DEVICE", "Phase 3 currently supports CPU embedding inference only")
    if config["cpu_threads"] < 1 or config["batch_size"] < 1:
        raise SegmentationConfigurationError("INVALID_RESOURCE_SETTING", "cpu_threads and batch_size must be positive")
    if config["target_unit_seconds"] <= 0 or config["max_unit_seconds"] < config["target_unit_seconds"]:
        raise SegmentationConfigurationError("INVALID_UNIT_LENGTH", "max_unit_seconds must be at least target_unit_seconds and both must be positive")
    if min(config["left_context_units"], config["right_context_units"], config["include_context_units"]) < 0:
        raise SegmentationConfigurationError("INVALID_CONTEXT_SIZE", "context unit counts cannot be negative")
    if config["speech_gap_threshold_seconds"] < 0 or config["short_segment_review_seconds"] < 0:
        raise SegmentationConfigurationError("INVALID_DURATION_SETTING", "gap and short-segment review thresholds cannot be negative")
    if any(value < 0 for value in config["weights"].values()) or sum(config["weights"].values()) <= 0:
        raise SegmentationConfigurationError("INVALID_WEIGHTS", "weights must be non-negative with a positive total")
    if any(not 0 <= value <= 1 for value in list(config["thresholds"].values()) + [config["strong_transition_threshold"], config["contextual_support_threshold"]]):
        raise SegmentationConfigurationError("INVALID_THRESHOLD", "all scores and thresholds must be between zero and one")
