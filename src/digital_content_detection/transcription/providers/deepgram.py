from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from ..base import TranscriptionProvider
from ..exceptions import ConfigurationError, ProviderError
from ..schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from ..timestamps import seconds_to_ms
from .http import request_bytes


class DeepgramProvider(TranscriptionProvider):
    name = "deepgram"
    capabilities = ProviderCapabilities(True, True, True, True, None, True, 2_000_000_000,
                                        600, ("wav", "mp3", "flac", "m4a"), False)

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        if not env.get("DEEPGRAM_API_KEY"):
            raise ConfigurationError("MISSING_PROVIDER_CREDENTIAL", "Set DEEPGRAM_API_KEY to use Deepgram")
        if not config.get("model"):
            raise ConfigurationError("MISSING_MODEL", "Set transcription.providers.deepgram.model")

    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str], state_path: Path | None = None) -> ProviderResult:
        self.validate(config, env)
        params: dict[str, Any] = {"model": config.get("model", "nova-3"), "utterances": "true", "punctuate": "true"}
        # Opt out of Deepgram's Model Improvement Program by default to avoid retention for model training.
        if config.get("mip_opt_out", True):
            params["mip_opt_out"] = "true"
        language = config.get("language")
        if language in (None, "", "auto"):
            params["detect_language"] = "true"
        else:
            params["language"] = language
        if config.get("diarization"):
            params["diarize_model"] = "latest"
        url = config.get("base_url", "https://api.deepgram.com/v1/listen").rstrip("?") + "?" + urlencode(params)
        with audio_path.open("rb") as f:
            payload = f.read()
        response, _, _ = request_bytes(url, method="POST",
                                       headers={"Authorization": f"Token {env['DEEPGRAM_API_KEY']}", "Content-Type": "audio/wav"},
                                       data=payload, timeout=int(config.get("request_timeout_seconds", 120)),
                                       retries=int(config.get("max_retries", 3)))
        data = json.loads(response.decode("utf-8"))
        channels = data.get("results", {}).get("channels") or []
        if not channels:
            raise ProviderError("EMPTY_PROVIDER_RESPONSE", "Deepgram response had no channels")
        alternative = (channels[0].get("alternatives") or [{}])[0]
        language = channels[0].get("detected_language") or config.get("language")
        words = []
        for item in alternative.get("words") or []:
            if item.get("start") is None or item.get("end") is None:
                raise ProviderError("MISSING_WORD_TIMESTAMP", "Deepgram returned a word without timestamps")
            words.append(Word(str(item.get("punctuated_word", item.get("word", ""))),
                              seconds_to_ms(item["start"]), seconds_to_ms(item["end"]), item.get("confidence"),
                              str(item.get("speaker")) if item.get("speaker") is not None else None))
        segments = []
        utterances = data.get("results", {}).get("utterances") or []
        for idx, item in enumerate(utterances):
            if item.get("start") is None or item.get("end") is None:
                raise ProviderError("MISSING_SEGMENT_TIMESTAMP", "Deepgram utterance has no timestamps")
            s, e = seconds_to_ms(item["start"]), seconds_to_ms(item["end"])
            uwords = [w for w in words if w.start_ms >= s - 100 and w.end_ms <= e + 100]
            segments.append(SpeechSegment(str(item.get("transcript", "")), s, e, uwords,
                                          language, str(item.get("speaker")) if item.get("speaker") is not None else None,
                                          item.get("confidence"), {}, None, str(item.get("id", idx))))
        if not segments and words:
            segments = [SpeechSegment(str(alternative.get("transcript", "")), words[0].start_ms, words[-1].end_ms,
                                      words, language, None, alternative.get("confidence"))]
        return ProviderResult(segments, language, None, config.get("model"), data.get("metadata", {}).get("request_id"),
                              data, processed_audio_duration_ms=round(float(data.get("metadata", {}).get("duration") or 0) * 1000))
