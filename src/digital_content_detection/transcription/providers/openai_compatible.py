from __future__ import annotations

from pathlib import Path
from typing import Any

from ..base import TranscriptionProvider
from ..exceptions import ConfigurationError, ProviderError
from ..schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from ..timestamps import seconds_to_ms
from .http import multipart_request


class OpenAICompatibleWhisperProvider(TranscriptionProvider):
    capabilities = ProviderCapabilities(True, True, True, True, True, False, 25_000_000,
                                        None, ("wav", "mp3", "flac", "mp4", "m4a", "ogg", "webm"), False)
    api_base = ""
    env_key = ""
    default_model = ""

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        if not env.get(self.env_key):
            raise ConfigurationError("MISSING_PROVIDER_CREDENTIAL", f"Set {self.env_key} to use {self.name}")
        if not config.get("model"):
            raise ConfigurationError("MISSING_MODEL", f"Set transcription.providers.{self.name}.model")

    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str], state_path: Path | None = None) -> ProviderResult:
        self.validate(config, env)
        model = config.get("model", self.default_model)
        fields: dict[str, Any] = {"model": model, "response_format": "verbose_json",
                                  "timestamp_granularities[]": ["segment", "word"]}
        language = config.get("language")
        if language not in (None, "", "auto"):
            fields["language"] = language
        base = str(config.get("base_url", self.api_base)).rstrip("/")
        if base.endswith("/audio/transcriptions"):
            url = base
        else:
            url = base + "/audio/transcriptions"
        data, _, _ = multipart_request(url, headers={"Authorization": f"Bearer {env[self.env_key]}"},
                                       fields=fields, file_field="file", file_path=audio_path,
                                       timeout=int(config.get("request_timeout_seconds", 120)),
                                       retries=int(config.get("max_retries", 3)))
        return self.normalize(data, model)

    def normalize(self, data: dict[str, Any], model: str) -> ProviderResult:
        segments: list[SpeechSegment] = []
        words: list[Word] = []
        for item in data.get("words") or []:
            if item.get("start") is None or item.get("end") is None:
                raise ProviderError("MISSING_WORD_TIMESTAMP", f"{self.name} returned a word without timestamps")
            words.append(Word(str(item.get("word", item.get("text", ""))), seconds_to_ms(item["start"]),
                              seconds_to_ms(item["end"]), item.get("probability", item.get("confidence"))))
        native_segments = data.get("segments") or []
        for idx, item in enumerate(native_segments):
            if item.get("start") is None or item.get("end") is None:
                raise ProviderError("MISSING_SEGMENT_TIMESTAMP", f"{self.name} returned a segment without timestamps")
            start, end = seconds_to_ms(item["start"]), seconds_to_ms(item["end"])
            s_words = [w for w in words if w.start_ms >= start - 250 and w.end_ms <= end + 250]
            segments.append(SpeechSegment(str(item.get("text", "")).strip(), start, end, s_words,
                                          data.get("language"), None,
                                          item.get("avg_logprob", item.get("confidence")),
                                          {k: item[k] for k in ("avg_logprob", "no_speech_prob", "compression_ratio") if item.get(k) is not None},
                                          None, str(item.get("id", idx))))
        if not segments and words:
            segments = [SpeechSegment(str(data.get("text", "")), words[0].start_ms, words[-1].end_ms,
                                      words, data.get("language"))]
        if data.get("text") and not words and not native_segments:
            raise ProviderError("TIMESTAMPS_UNAVAILABLE", f"{self.name} returned text without usable timestamps")
        return ProviderResult(segments, data.get("language"), None, model, data.get("id"), data,
                              processed_audio_duration_ms=0)


class GroqProvider(OpenAICompatibleWhisperProvider):
    name = "groq"
    env_key = "GROQ_API_KEY"
    api_base = "https://api.groq.com/openai/v1"
    default_model = "whisper-large-v3-turbo"


class OpenAIProvider(OpenAICompatibleWhisperProvider):
    name = "openai"
    env_key = "OPENAI_API_KEY"
    api_base = "https://api.openai.com/v1"
    default_model = "whisper-1"

    capabilities = ProviderCapabilities(True, True, True, True, True, False, 25_000_000,
                                        None, ("wav", "mp3", "flac", "mp4", "m4a", "ogg", "webm"), False)

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        super().validate(config, env)
        if config.get("require_word_timestamps", True) and config.get("model", "whisper-1") != "whisper-1":
            raise ConfigurationError("WORD_TIMESTAMPS_UNSUPPORTED", "OpenAI currently documents word/segment granularities for whisper-1; select whisper-1 or disable the word timestamp requirement")

