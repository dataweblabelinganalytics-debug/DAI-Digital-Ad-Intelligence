from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from ..base import TranscriptionProvider
from ..exceptions import ConfigurationError, ProviderError
from ..schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from .http import multipart_request


class AzureProvider(TranscriptionProvider):
    name = "azure"
    capabilities = ProviderCapabilities(True, True, True, True, None, True, 300_000_000, 7200,
                                        ("wav", "mp3", "flac", "ogg", "m4a"), False)

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        if not env.get("AZURE_SPEECH_KEY"):
            raise ConfigurationError("MISSING_PROVIDER_CREDENTIAL", "Set AZURE_SPEECH_KEY to use Azure Speech")
        if not config.get("endpoint") and not config.get("region"):
            raise ConfigurationError("MISSING_AZURE_ENDPOINT", "Set transcription.providers.azure.endpoint or region")

    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str], state_path: Path | None = None) -> ProviderResult:
        self.validate(config, env)
        endpoint = config.get("endpoint") or f"https://{config['region']}.api.cognitive.microsoft.com"
        endpoint = endpoint.rstrip("/")
        api_version = config.get("api_version", "2025-10-15")
        url = endpoint + "/speechtotext/transcriptions:transcribe?" + urlencode({"api-version": api_version})
        definition: dict[str, Any] = {}
        definition["wordLevelTimestampsEnabled"] = True
        locale = config.get("locale") or config.get("language")
        if locale not in (None, "", "auto"):
            definition["locales"] = [locale]
        if config.get("diarization"):
            definition["diarization"] = {"enabled": True, "maxSpeakers": int(config.get("max_speakers", 8))}
        fields = {"definition": json.dumps(definition)}
        data, _, _ = multipart_request(url, headers={"Ocp-Apim-Subscription-Key": env["AZURE_SPEECH_KEY"]},
                                       fields=fields, file_field="audio", file_path=audio_path,
                                       timeout=int(config.get("request_timeout_seconds", 120)),
                                       retries=int(config.get("max_retries", 3)))
        segments = []
        for idx, item in enumerate(data.get("phrases") or []):
            if item.get("offsetMilliseconds") is None or item.get("durationMilliseconds") is None:
                raise ProviderError("MISSING_SEGMENT_TIMESTAMP", "Azure returned a phrase without timestamps")
            start = int(item["offsetMilliseconds"])
            end = start + int(item["durationMilliseconds"])
            words = []
            for word in item.get("words") or []:
                if word.get("offsetMilliseconds") is None or word.get("durationMilliseconds") is None:
                    raise ProviderError("MISSING_WORD_TIMESTAMP", "Azure returned a word without timestamps")
                ws = int(word["offsetMilliseconds"])
                words.append(Word(str(word.get("text", "")), ws, ws + int(word["durationMilliseconds"]),
                                  word.get("confidence"), str(item.get("speaker")) if item.get("speaker") is not None else None))
            segments.append(SpeechSegment(str(item.get("text", "")), start, end, words, item.get("locale"),
                                          str(item.get("speaker")) if item.get("speaker") is not None else None,
                                          item.get("confidence"), {}, None, str(idx)))
        if not data.get("phrases") and data.get("combinedPhrases"):
            raise ProviderError("TIMESTAMPS_UNAVAILABLE", "Azure returned combined text without timestamped phrases")
        return ProviderResult(segments, None, None, config.get("model"), None, data,
                              processed_audio_duration_ms=int(data.get("durationMilliseconds") or 0))
