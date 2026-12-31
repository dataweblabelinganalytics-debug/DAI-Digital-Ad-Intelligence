from __future__ import annotations

from pathlib import Path
import time
from typing import Any

from ..base import TranscriptionProvider
from ..exceptions import ConfigurationError, ProviderError
from ..schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from ..timestamps import seconds_to_ms


class FasterWhisperProvider(TranscriptionProvider):
    name = "faster_whisper"
    version = "1.2.1"
    capabilities = ProviderCapabilities(
        segment_timestamps=True, word_timestamps=True, auto_language_detection=True,
        multilingual=True, mixed_language=True, speaker_diarization=False,
        max_file_bytes=None, max_audio_duration_seconds=None,
        supported_input_formats=("wav",), async_processing=False)

    def __init__(self):
        self.model = None
        self.model_key: tuple[Any, ...] | None = None
        self.last_initialization_duration_ms: int | None = None

    @staticmethod
    def available_models() -> list[str]:
        try:
            from faster_whisper.utils import available_models
            return available_models()
        except ImportError as e:
            raise ConfigurationError("OPTIONAL_DEPENDENCY_MISSING", "Install with: python -m pip install -e '.[transcription-local]'") from e

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        try:
            from faster_whisper import WhisperModel
            import ctranslate2
        except ImportError as e:
            raise ConfigurationError("OPTIONAL_DEPENDENCY_MISSING", "Install with: python -m pip install -e '.[transcription-local]'") from e
        model = config.get("model", "small")
        local_path = config.get("model_path")
        if not local_path and model not in self.available_models() and "/" not in model:
            raise ConfigurationError("UNSUPPORTED_MODEL", f"Unsupported faster-whisper model {model!r}; use one of: {', '.join(self.available_models())}, a CTranslate2 model ID, or a local model path")
        if local_path and not Path(local_path).exists():
            raise ConfigurationError("MODEL_PATH_NOT_FOUND", f"Configured model path does not exist: {local_path}")
        device, compute = config.get("device", "cpu"), config.get("compute_type", "int8")
        if device not in {"cpu", "cuda", "auto"}:
            raise ConfigurationError("UNSUPPORTED_DEVICE", f"Unsupported faster-whisper device: {device}")
        probe_device = "cpu" if device == "auto" else device
        try:
            types = ctranslate2.get_supported_compute_types(probe_device)
        except Exception as e:
            raise ConfigurationError("DEVICE_UNAVAILABLE", f"CTranslate2 cannot inspect device {probe_device}: {e}") from e
        if compute not in types:
            raise ConfigurationError("UNSUPPORTED_COMPUTE_TYPE", f"Compute type {compute!r} is not supported on {probe_device}; supported: {', '.join(sorted(types))}")
        _ = WhisperModel

    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str],
                   state_path: Path | None = None) -> ProviderResult:
        self.validate(config, env)
        from faster_whisper import WhisperModel
        model_name = config.get("model", "large-v3")
        model_path = config.get("model_path") or model_name
        cache_dir = config.get("model_cache_directory")
        revision = config.get("model_revision")
        key = (model_path, config.get("device", "cpu"), config.get("compute_type", "int8"),
               int(config.get("cpu_threads", 2)), int(config.get("num_workers", 1)),
               str(cache_dir) if cache_dir else None, revision)
        if self.model is None or self.model_key != key:
            try:
                initialize_started = time.monotonic()
                self.model = WhisperModel(
                    model_path, device=key[1], compute_type=key[2], cpu_threads=key[3], num_workers=key[4],
                    download_root=key[5], revision=revision,
                    local_files_only=bool(config.get("local_files_only", False)))
                self.model_key = key
                self.last_initialization_duration_ms = round((time.monotonic() - initialize_started) * 1000)
            except Exception as e:
                raise ProviderError("MODEL_INITIALIZATION_FAILED", f"Could not load configured model {model_name!r}: {type(e).__name__}: {e}") from e
        language = config.get("language")
        if language in (None, "", "auto"):
            language = None
        try:
            iterator, info = self.model.transcribe(
                str(audio_path), language=language, task="transcribe",
                beam_size=int(config.get("beam_size", 5)),
                word_timestamps=bool(config.get("word_timestamps", True)),
                vad_filter=bool(config.get("vad_filter", True)),
                vad_parameters=dict(config.get("vad_parameters", {})),
                condition_on_previous_text=bool(config.get("condition_on_previous_text", True)),
                multilingual=bool(config.get("multilingual", True)))
            native = list(iterator)  # Faster-Whisper yields results lazily.
        except Exception as e:
            raise ProviderError("LOCAL_INFERENCE_FAILED", f"Faster-Whisper inference failed: {type(e).__name__}: {e}") from e
        segments: list[SpeechSegment] = []
        raw = []
        for idx, item in enumerate(native):
            words: list[Word] = []
            for word in item.words or []:
                if word.start is None or word.end is None:
                    raise ProviderError("MISSING_WORD_TIMESTAMP", "Faster-Whisper returned a word without timestamps")
                words.append(Word(str(word.word), seconds_to_ms(word.start), seconds_to_ms(word.end),
                                  float(word.probability) if word.probability is not None else None))
            start, end = seconds_to_ms(item.start), seconds_to_ms(item.end)
            if end <= start:
                raise ProviderError("INVALID_SEGMENT_TIMESTAMP", f"Faster-Whisper returned an invalid segment at index {idx}")
            quality = {k: getattr(item, k, None) for k in ("avg_logprob", "no_speech_prob", "compression_ratio")}
            quality = {k: v for k, v in quality.items() if v is not None}
            segments.append(SpeechSegment(str(item.text).strip(), start, end, words, info.language,
                                          None, float(item.avg_logprob) if item.avg_logprob is not None else None,
                                          quality, None, str(getattr(item, "id", idx))))
            raw.append({"id": getattr(item, "id", idx), "start": item.start, "end": item.end,
                        "text": item.text, "avg_logprob": getattr(item, "avg_logprob", None),
                        "no_speech_prob": getattr(item, "no_speech_prob", None),
                        "compression_ratio": getattr(item, "compression_ratio", None),
                        "words": [{"word": w.word, "start": w.start, "end": w.end,
                                   "probability": w.probability} for w in item.words or []]})
        return ProviderResult(segments, getattr(info, "language", None),
                              getattr(info, "language_probability", None), model_name,
                              raw={"segments": raw, "duration": getattr(info, "duration", None),
                                   "duration_after_vad": getattr(info, "duration_after_vad", None),
                                   "all_language_probs": getattr(info, "all_language_probs", None),
                                   "model_initialization_duration_ms": self.last_initialization_duration_ms},
                              processed_audio_duration_ms=round(float(getattr(info, "duration", 0) or 0) * 1000))
