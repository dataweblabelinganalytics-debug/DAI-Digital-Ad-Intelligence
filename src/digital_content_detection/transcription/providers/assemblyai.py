from __future__ import annotations

from pathlib import Path
from typing import Any

from ..base import TranscriptionProvider
from ..exceptions import ConfigurationError, ProviderError
from ..schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from ..timestamps import seconds_to_ms
from .http import poll_until_done, read_state, request_bytes, request_json, write_state


class AssemblyAIProvider(TranscriptionProvider):
    name = "assemblyai"
    capabilities = ProviderCapabilities(True, True, True, True, True, True, 2_200_000_000,
                                        36_000, ("wav", "mp3", "m4a", "flac", "ogg"), True)

    def validate(self, config: dict[str, Any], env: dict[str, str]) -> None:
        if not env.get("ASSEMBLYAI_API_KEY"):
            raise ConfigurationError("MISSING_PROVIDER_CREDENTIAL", "Set ASSEMBLYAI_API_KEY to use AssemblyAI")
        if not config.get("model"):
            raise ConfigurationError("MISSING_MODEL", "Set transcription.providers.assemblyai.model")

    def transcribe(self, audio_path: Path, *, config: dict[str, Any], env: dict[str, str], state_path: Path | None = None) -> ProviderResult:
        self.validate(config, env)
        key = env["ASSEMBLYAI_API_KEY"]
        base = config.get("base_url", "https://api.assemblyai.com").rstrip("/")
        headers = {"Authorization": key}
        state = read_state(state_path)
        transcript_id = state.get("transcript_id")
        if not transcript_id:
            with audio_path.open("rb") as f:
                raw = f.read()
            uploaded, _, _ = request_bytes(base + "/v2/upload", method="POST",
                                           headers={**headers, "Content-Type": "application/octet-stream"},
                                           data=raw, timeout=int(config.get("request_timeout_seconds", 120)),
                                           retries=int(config.get("max_retries", 3)))
            import json
            upload_data = json.loads(uploaded.decode("utf-8"))
            audio_url = upload_data.get("upload_url")
            if not audio_url:
                raise ProviderError("UPLOAD_RESPONSE_INVALID", "AssemblyAI upload returned no upload URL")
            body: dict[str, Any] = {"audio_url": audio_url, "speech_model": config.get("model", "universal-2")}
            if config.get("language") in (None, "", "auto"):
                body["language_detection"] = True
            else:
                body["language_code"] = config["language"]
            if config.get("diarization"):
                body["speaker_labels"] = True
            created, _, _ = request_json(base + "/v2/transcript", method="POST", headers=headers, payload=body,
                                         timeout=int(config.get("request_timeout_seconds", 120)),
                                         retries=int(config.get("max_retries", 3)))
            transcript_id = created.get("id")
            if not transcript_id:
                raise ProviderError("JOB_RESPONSE_INVALID", "AssemblyAI accepted no transcript job ID")
            state = {"transcript_id": transcript_id, "status": created.get("status"), "provider": self.name}
            write_state(state_path, state)
        complete = poll_until_done(poll_url=f"{base}/v2/transcript/{transcript_id}", headers=headers,
                                   state_path=state_path, timeout_seconds=int(config.get("max_poll_seconds", 7200)),
                                   poll_interval=int(config.get("poll_interval_seconds", 3)),
                                   request_timeout=int(config.get("request_timeout_seconds", 120)),
                                   retries=int(config.get("max_retries", 3)))
        words: list[Word] = []
        for item in complete.get("words") or []:
            start, end = item.get("start"), item.get("end")
            if start is None or end is None:
                raise ProviderError("MISSING_WORD_TIMESTAMP", "AssemblyAI returned a word without timestamps")
            words.append(Word(str(item.get("text", "")), int(start), int(end),
                              item.get("confidence"), str(item.get("speaker")) if item.get("speaker") is not None else None))
        utterances = complete.get("utterances") or []
        segments = []
        for index, utterance in enumerate(utterances):
            start, end = utterance.get("start"), utterance.get("end")
            if start is None or end is None:
                raise ProviderError("MISSING_SEGMENT_TIMESTAMP", "AssemblyAI returned an utterance without timestamps")
            uwords = [w for w in words if w.start_ms >= int(start) - 250 and w.end_ms <= int(end) + 250]
            segments.append(SpeechSegment(str(utterance.get("text", "")), int(start), int(end), uwords,
                                          complete.get("language_code"), str(utterance.get("speaker")) if utterance.get("speaker") is not None else None,
                                          utterance.get("confidence"), {}, None, str(index)))
        if not segments and words:
            segments = [SpeechSegment(str(complete.get("text", "")), words[0].start_ms, words[-1].end_ms,
                                      words, complete.get("language_code"), None, complete.get("confidence"))]
        state.update(status="completed", result_id=transcript_id)
        write_state(state_path, state)
        return ProviderResult(segments, complete.get("language_code"), complete.get("language_confidence"),
                              config.get("model"), transcript_id, complete,
                              processed_audio_duration_ms=round(float(complete.get("audio_duration") or 0) * 1000))
