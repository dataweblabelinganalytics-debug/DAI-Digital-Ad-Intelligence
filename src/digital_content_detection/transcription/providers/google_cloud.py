from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from ..base import TranscriptionProvider
from ..exceptions import ConfigurationError, ProviderError
from ..schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from ..timestamps import seconds_to_ms
from .http import request_json


class GoogleCloudProvider(TranscriptionProvider):
    name = "google"
    capabilities = ProviderCapabilities(True, True, False, True, None, False, 9_000_000, 55,
                                        ("wav", "flac", "mp3"), False)

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        try:
            import google.auth
            from google.auth.transport.requests import Request
            _ = (google.auth, Request)
        except ImportError as e:
            raise ConfigurationError("OPTIONAL_DEPENDENCY_MISSING", "Install with: python -m pip install -e '.[transcription-google]'") from e
        if not config.get("project_id"):
            raise ConfigurationError("MISSING_PROJECT_ID", "Set transcription.providers.google.project_id")
        if not config.get("language_codes"):
            raise ConfigurationError("MISSING_LANGUAGE_CODES", "Google Cloud requires configured language_codes for this recognizer")

    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str], state_path: Path | None = None) -> ProviderResult:
        self.validate(config, env)
        import google.auth
        from google.auth.transport.requests import Request
        credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        credentials.refresh(Request())
        data_bytes = audio_path.read_bytes()
        location = config.get("location", "global")
        project = config["project_id"]
        recognizer = config.get("recognizer", "_")
        endpoint = "speech.googleapis.com" if location == "global" else f"{location}-speech.googleapis.com"
        url = f"https://{endpoint}/v2/projects/{project}/locations/{location}/recognizers/{recognizer}:recognize"
        body = {"config": {"autoDecodingConfig": {}, "model": config.get("model", "long"),
                            "languageCodes": config["language_codes"],
                            "features": {"enableWordTimeOffsets": True}},
                "content": base64.b64encode(data_bytes).decode("ascii")}
        response, _, _ = request_json(url, method="POST", headers={"Authorization": f"Bearer {credentials.token}"},
                                      payload=body, timeout=int(config.get("request_timeout_seconds", 120)),
                                      retries=int(config.get("max_retries", 3)))
        segments: list[SpeechSegment] = []
        for ridx, result in enumerate(response.get("results") or []):
            alternatives = result.get("alternatives") or []
            if not alternatives:
                continue
            alt = alternatives[0]
            words = []
            for item in alt.get("words") or []:
                start, end = item.get("startOffset"), item.get("endOffset")
                if start is None or end is None:
                    raise ProviderError("MISSING_WORD_TIMESTAMP", "Google Cloud returned a word without offsets")
                words.append(Word(str(item.get("word", "")), _duration_proto_ms(start), _duration_proto_ms(end),
                                  item.get("confidence"), str(item.get("speakerLabel")) if item.get("speakerLabel") else None))
            if not words:
                raise ProviderError("TIMESTAMPS_UNAVAILABLE", "Google Cloud response had no word time offsets")
            end = _duration_proto_ms(result.get("resultEndOffset")) if result.get("resultEndOffset") else words[-1].end_ms
            segments.append(SpeechSegment(str(alt.get("transcript", "")), words[0].start_ms, end, words,
                                          result.get("languageCode"), None, alt.get("confidence"), {}, None, str(ridx)))
        language = (response.get("results") or [{}])[0].get("languageCode")
        return ProviderResult(segments, language, None, config.get("model"), None, response,
                              processed_audio_duration_ms=max((x.end_ms for x in segments), default=0))


def _duration_proto_ms(value: str) -> int:
    # Google protobuf Duration JSON is a decimal seconds string suffixed by 's'.
    if not isinstance(value, str) or not value.endswith("s"):
        raise ProviderError("INVALID_PROVIDER_TIMESTAMP", "Google Cloud returned an invalid Duration timestamp")
    try:
        return seconds_to_ms(value[:-1])
    except Exception as e:
        raise ProviderError("INVALID_PROVIDER_TIMESTAMP", "Google Cloud returned an invalid Duration timestamp") from e
