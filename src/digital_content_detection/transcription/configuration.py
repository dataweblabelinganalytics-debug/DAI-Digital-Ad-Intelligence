from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from ..config import AppConfig
from .exceptions import ConfigurationError
from .registry import REGISTRY


def _bool(value: Any) -> bool:
    return str(value).strip().casefold() in {"1", "true", "yes", "on"}


def load_environment(root: Path) -> dict[str, str]:
    env_path = root / ".env"
    file_values = {k: str(v) for k, v in dotenv_values(env_path).items() if k and v is not None} if env_path.exists() else {}
    file_values.update(os.environ)  # process environment has higher precedence
    return file_values


def build_transcription_config(app: AppConfig, env: dict[str, str]) -> dict[str, Any]:
    source = dict(app.raw.get("transcription", {}))
    provider = env.get("TRANSCRIPTION_PROVIDER", source.get("provider", "faster_whisper"))
    if provider not in REGISTRY:
        raise ConfigurationError("UNKNOWN_PROVIDER", f"Unknown provider {provider!r}; supported: {', '.join(REGISTRY)}")
    registration = REGISTRY[provider]
    provider_settings = dict(source.get("providers", {}).get(provider, {}))
    model_env = env.get("TRANSCRIPTION_MODEL")
    model = model_env or provider_settings.get("model") or (source.get("model") if provider == "faster_whisper" else None) or registration.default_model
    language = env.get("TRANSCRIPTION_LANGUAGE", source.get("language", "auto"))
    common = {
        "provider": provider, "model": model, "language": language, "task": env.get("TRANSCRIPTION_TASK", source.get("task", "transcribe")),
        "require_word_timestamps": _bool(env.get("WHISPER_WORD_TIMESTAMPS", source.get("require_word_timestamps", True))),
        "require_segment_timestamps": _bool(source.get("require_segment_timestamps", True)),
        "cache": _bool(env.get("TRANSCRIPTION_CACHE", source.get("cache", True))),
        "resume": _bool(env.get("TRANSCRIPTION_RESUME", source.get("resume", True))),
        "force_reprocess": _bool(env.get("TRANSCRIPTION_FORCE_REPROCESS", source.get("force_reprocess", False))),
        "chunk_duration_seconds": int(source.get("chunk_duration_seconds", 0)),
        "local_chunk_duration_seconds": int(source.get("local_chunk_duration_seconds", 1800)),
        "chunk_overlap_seconds": float(source.get("chunk_overlap_seconds", 2)),
        "max_audio_duration_seconds": source.get("max_audio_duration_seconds"),
        "max_cloud_audio_bytes": source.get("max_cloud_audio_bytes"),
        "max_retries": int(env.get("MAX_API_RETRIES", source.get("max_retries", 3))),
        "request_timeout_seconds": int(env.get("API_TIMEOUT_SECONDS", source.get("request_timeout_seconds", 120))),
        "poll_interval_seconds": int(source.get("poll_interval_seconds", 3)),
        "max_poll_seconds": int(source.get("max_poll_seconds", 7200)),
        "allow_cloud": _bool(env.get("ALLOW_CLOUD_TRANSCRIPTION", source.get("allow_cloud", False))),
        "allow_paid": _bool(env.get("ALLOW_PAID_TRANSCRIPTION", source.get("allow_paid", False))),
        "auto_fallback": _bool(env.get("AUTO_PROVIDER_FALLBACK", source.get("auto_fallback", False))),
        "provider_hard_spending_limit_configured": _bool(source.get("provider_hard_spending_limit_configured", False)),
        "free_quota_max_minutes": float(source.get("free_quota_max_minutes", 0) or 0),
        "providers": {},
    }
    common.update(provider_settings)
    common["model"] = model
    common["language"] = language
    if provider == "faster_whisper":
        whisper = dict(source.get("whisper", {}))
        common.update({
            "device": env.get("WHISPER_DEVICE", whisper.get("device", "cpu")),
            "compute_type": env.get("WHISPER_COMPUTE_TYPE", whisper.get("compute_type", "int8")),
            "cpu_threads": int(env.get("WHISPER_CPU_THREADS", whisper.get("cpu_threads", 2))),
            "num_workers": int(env.get("WHISPER_NUM_WORKERS", whisper.get("num_workers", 1))),
            "beam_size": int(env.get("WHISPER_BEAM_SIZE", whisper.get("beam_size", 5))),
            "vad_filter": _bool(env.get("WHISPER_VAD_FILTER", whisper.get("vad_filter", True))),
            "vad_parameters": dict(whisper.get("vad_parameters", {})),
            "model_cache_directory": app.path("work").parent / whisper.get("model_cache_directory", "work/models") if not Path(whisper.get("model_cache_directory", "work/models")).is_absolute() else Path(whisper["model_cache_directory"]),
            "local_files_only": _bool(whisper.get("local_files_only", False)),
            "model_revision": whisper.get("model_revision"),
        })
        local_path = app.raw.get("models", {}).get("asr_path")
        if not local_path and model == "large-v3":
            local_path = "work/models/large-v3"
        if local_path:
            common["model_path"] = str((app.root / local_path).resolve() if not Path(local_path).is_absolute() else Path(local_path))
    else:
        common.update(provider_settings)
        common["language"] = provider_settings.get("language", language)
    return common


def redacted_config(config: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in config.items() if k not in {"api_key", "token", "credentials", "authorization"}}
