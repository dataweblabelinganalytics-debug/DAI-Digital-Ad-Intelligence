from __future__ import annotations

from pathlib import Path
from typing import Any

from ..base import TranscriptionProvider
from ..exceptions import ConfigurationError, ProviderError
from ..schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from ..timestamps import seconds_to_ms
from .http import multipart_request


class SarvamProvider(TranscriptionProvider):
    name = "sarvam"
    capabilities = ProviderCapabilities(True, True, True, True, True, False, None, 30,
                                        ("wav", "mp3", "aac", "flac", "ogg", "m4a", "webm"), False)

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        if not env.get("SARVAM_API_KEY"):
            raise ConfigurationError("MISSING_PROVIDER_CREDENTIAL", "Set SARVAM_API_KEY to use Sarvam")
        model = config.get("model", "saaras:v4")
        if model not in {"saaras:v4", "saaras:v3"}:
            raise ConfigurationError("UNSUPPORTED_MODEL", "Sarvam REST supports saaras:v4 or saaras:v3; v4 is required for word timestamps")
        if config.get("require_word_timestamps", True) and model != "saaras:v4":
            raise ConfigurationError("WORD_TIMESTAMPS_UNSUPPORTED", "Sarvam word timestamps are documented for saaras:v4")

    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str], state_path: Path | None = None) -> ProviderResult:
        self.validate(config, env)
        fields: dict[str, Any] = {"model": config.get("model", "saaras:v4"), "mode": config.get("mode", "transcribe"),
                                  "timestamp_granularity": config.get("timestamp_granularity", "word"),
                                  "input_audio_codec": "pcm_s16le"}
        language = config.get("language_code") or config.get("language")
        if language not in (None, "", "auto"):
            fields["language_code"] = language
        data, _, _ = multipart_request(str(config.get("base_url", "https://api.sarvam.ai/speech-to-text")),
                                       headers={"api-subscription-key": env["SARVAM_API_KEY"]}, fields=fields,
                                       file_field="file", file_path=audio_path,
                                       timeout=int(config.get("request_timeout_seconds", 120)),
                                       retries=int(config.get("max_retries", 3)))
        raw_words = data.get("words") or []
        words: list[Word] = []
        for item in raw_words:
            if item.get("start") is None or item.get("end") is None:
                raise ProviderError("MISSING_WORD_TIMESTAMP", "Sarvam returned a word that could not be timed")
            words.append(Word(str(item.get("text", item.get("word", ""))), seconds_to_ms(item["start"]),
                              seconds_to_ms(item["end"]), item.get("confidence")))
        segments = []
        for idx, item in enumerate(data.get("segments") or []):
            if item.get("start") is None or item.get("end") is None:
                raise ProviderError("MISSING_SEGMENT_TIMESTAMP", "Sarvam returned a segment without timestamps")
            start, end = seconds_to_ms(item["start"]), seconds_to_ms(item["end"])
            s_words = [w for w in words if w.start_ms >= start - 100 and w.end_ms <= end + 100]
            segments.append(SpeechSegment(str(item.get("text", "")).strip(), start, end, s_words,
                                          data.get("language_code"), None, item.get("confidence"), {}, None, str(idx)))
        if not segments and words:
            segments = [SpeechSegment(str(data.get("transcript", "")), words[0].start_ms, words[-1].end_ms,
                                      words, data.get("language_code"))]
        if not words and data.get("transcript"):
            raise ProviderError("TIMESTAMPS_UNAVAILABLE", "Sarvam returned transcript text without word timestamps")
        return ProviderResult(segments, data.get("language_code"), None, config.get("model"), data.get("request_id"), data)
