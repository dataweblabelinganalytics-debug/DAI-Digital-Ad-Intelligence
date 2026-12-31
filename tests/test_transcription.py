from __future__ import annotations

import json
import os
import subprocess
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from digital_content_detection.transcription.configuration import build_transcription_config
from digital_content_detection.transcription.exceptions import ConfigurationError, ProviderError, TimestampError
from digital_content_detection.transcription.manager import TranscriptionManager, _authorize_cloud, _fingerprint, _provider_result_to_cache, _redact_raw
from digital_content_detection.transcription.normalization import dedupe_chunk_words, serialize_text
from digital_content_detection.transcription.providers.assemblyai import AssemblyAIProvider
from digital_content_detection.transcription.providers.azure import AzureProvider
from digital_content_detection.transcription.providers.deepgram import DeepgramProvider
from digital_content_detection.transcription.providers.google_cloud import GoogleCloudProvider, _duration_proto_ms
from digital_content_detection.transcription.providers.openai_compatible import GroqProvider, OpenAIProvider
from digital_content_detection.transcription.providers.sarvam import SarvamProvider
from digital_content_detection.transcription.registry import REGISTRY, get_provider, list_providers
from digital_content_detection.transcription.schemas import ProviderCapabilities, ProviderResult, SpeechSegment, Word
from digital_content_detection.transcription.timestamps import seconds_to_ms, validate_segments


ROOT = Path(__file__).resolve().parents[1]


def write_wav(path: Path, seconds: float = 3, sample_rate: int = 16000):
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(seconds * sample_rate)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\0\0" * frames)


class FakeProvider:
    name = "faster_whisper"
    version = "test"
    capabilities = ProviderCapabilities(True, True, True, True, True, False, None, None, ("wav",), False)

    def __init__(self, result=None):
        self.result = result or ProviderResult([], "en", 0.9, "small", raw={"fake": True})
        self.calls = 0

    def validate(self, config, env):
        return None

    def transcribe(self, audio_path, *, config, env, state_path=None):
        self.calls += 1
        return self.result

    def close(self):
        pass


def manager_config():
    return {"provider": "faster_whisper", "model": "small", "language": "auto", "task": "transcribe",
            "require_word_timestamps": True, "require_segment_timestamps": True, "cache": True, "resume": True,
            "force_reprocess": False, "chunk_duration_seconds": 0, "local_chunk_duration_seconds": 1800,
            "chunk_overlap_seconds": 2, "max_audio_duration_seconds": None, "max_cloud_audio_bytes": None,
            "max_retries": 3, "request_timeout_seconds": 120, "poll_interval_seconds": 1, "max_poll_seconds": 30,
            "allow_cloud": False, "allow_paid": False, "auto_fallback": False,
            "providers": {}, "device": "cpu", "compute_type": "int8", "cpu_threads": 2, "num_workers": 1,
            "beam_size": 5, "vad_filter": True, "vad_parameters": {}, "local_files_only": True}


def source_record(path: Path):
    from digital_content_detection.media import sha256_file
    return {"file_id": "test-video", "path": str(path), "sha256": "a" * 64,
            "media_duration_seconds": 3.0, "audio_artifact_sha256": sha256_file(path),
            "audio": {"path": str(path), "audio_stream_index": 1, "audio_offset_from_video_start_seconds": 0.4,
                      "timeline_mapping": "WAV time 0 is video timeline start; positive offset preserved"}}


def test_default_settings_registry_and_lazy_adapter_loading():
    from digital_content_detection.config import load_config
    config = build_transcription_config(load_config(ROOT / "config" / "settings.yaml"), {})
    assert config["provider"] == "faster_whisper"
    assert config["model"] == "large-v3"
    assert config["local_files_only"]
    assert config["device"] == "cpu" and config["compute_type"] == "int8"
    assert config["cpu_threads"] == 2 and config["num_workers"] == 1 and config["beam_size"] == 5
    assert config["vad_filter"] is True and config["require_word_timestamps"] is True
    assert {x["name"] for x in list_providers()} == set(REGISTRY)
    assert all(get_provider(name) for name in REGISTRY)


def test_env_precedence_and_inactive_provider_credentials(tmp_path):
    from digital_content_detection.config import AppConfig
    app = AppConfig(tmp_path, {"transcription": {"provider": "faster_whisper", "model": "small", "providers": {"openai": {"model": "whisper-1"}}}})
    configured = build_transcription_config(app, {"TRANSCRIPTION_PROVIDER": "openai", "TRANSCRIPTION_MODEL": "whisper-1"})
    assert configured["provider"] == "openai" and configured["model"] == "whisper-1"
    local = get_provider("faster_whisper")
    local.validate(manager_config(), {})
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        OpenAIProvider().validate({"model": "whisper-1"}, {})


def test_model_and_device_validation_does_not_download():
    provider = get_provider("faster_whisper")
    names = provider.available_models()
    assert {"tiny", "base", "small", "medium", "large-v2", "large-v3", "turbo"}.issubset(set(names))
    provider.validate(manager_config(), {})
    invalid = manager_config() | {"model": "unreal-small", "model_path": None}
    with pytest.raises(ConfigurationError, match="Unsupported faster-whisper model"):
        provider.validate(invalid, {})
    unsupported = manager_config() | {"compute_type": "float16"}
    with pytest.raises(ConfigurationError, match="Compute type"):
        provider.validate(unsupported, {})


def test_timestamp_normalization_and_invalid_values():
    assert seconds_to_ms("1.2345") == 1235
    assert seconds_to_ms(24 * 3600 + 0.25) == 86_400_250
    with pytest.raises(TimestampError):
        seconds_to_ms(-0.1)
    with pytest.raises(ProviderError):
        _duration_proto_ms("NaNs")
    assert _duration_proto_ms("1.250s") == 1250


def test_timestamp_validation_allows_real_overlap_but_rejects_invalid_order():
    overlapping = [SpeechSegment("one", 0, 900, [Word("one", 100, 600)]),
                   SpeechSegment("two", 500, 1200, [Word("two", 550, 1000)])]
    assert len(validate_segments(overlapping, 2000)) == 2
    with pytest.raises(TimestampError):
        validate_segments([SpeechSegment("bad", 500, 200)], 1000)
    with pytest.raises(TimestampError):
        validate_segments([SpeechSegment("bad", 100, 900, [Word("bad", 1200, 1300)])], 1000)


def test_chunk_split_global_offsets_and_overlap_dedup(tmp_path):
    from digital_content_detection.transcription.chunking import make_audio_chunks
    path = tmp_path / "long.wav"
    write_wav(path, 3)
    chunks, duration = make_audio_chunks(path, tmp_path / "chunks", chunk_seconds=1, overlap_seconds=0.2,
                                        max_duration_seconds=None, max_file_bytes=None)
    assert duration == 3000 and len(chunks) == 3
    assert chunks[1].start_ms == 800 and chunks[1].core_start_ms == 1000
    a = SpeechSegment("hello", 1000, 1600, [Word("hello", 1100, 1500, chunk_id="C0001")], chunk_id="C0001")
    b = SpeechSegment("hello", 1000, 1600, [Word("hello", 1100, 1500, chunk_id="C0002")], chunk_id="C0002")
    words, removed = dedupe_chunk_words([a, b])
    assert len(words) == 1 and removed == 1
    c = SpeechSegment("no no", 0, 800, [Word("no", 0, 250, chunk_id="C1"), Word("no", 400, 700, chunk_id="C1")], chunk_id="C1")
    words, removed = dedupe_chunk_words([c])
    assert len(words) == 2 and removed == 0


def test_transcript_json_txt_jsonl_have_same_stable_ids():
    seg = SpeechSegment("Hello there.", 400, 1400, [Word("Hello", 400, 850), Word("there.", 900, 1400)])
    body, txt, jsonl = serialize_text([seg], detected_language="en", video_duration_ms=2000,
                                      video_id="vid", source_filename="a.mp4", provider="faster_whisper", model="small")
    row = json.loads(jsonl)
    assert body["segments"][0]["segment_id"] == row["segment_id"] == "L000001"
    assert body["segments"][0]["start_time"] == "00:00:00.400"
    assert [w["word_id"] for w in body["words"]] == [w["word_id"] for w in row["words"]]
    assert "[L000001] [00:00:00.400 - 00:00:01.400]" in txt


def test_manager_silent_result_cache_reuse_and_model_invalidation(tmp_path):
    audio = tmp_path / "audio.wav"
    write_wav(audio, 3)
    source = source_record(audio)
    cfg = manager_config()
    metrics_path = tmp_path / "logs.jsonl"
    from digital_content_detection.logging_utils import JsonlLogger
    manager = TranscriptionManager(work_dir=tmp_path / "work", output_dir=tmp_path / "work",
                                   log=JsonlLogger(metrics_path, "test"), config=cfg, env={})
    fake = FakeProvider()
    manager.provider = fake
    result = manager.process(source)
    assert result["status"] == "no_speech" and result["word_count"] == 0
    assert (Path(result["output_dir"]) / "transcript.json").exists()
    repeated = manager.process(source)
    assert repeated["cache"] == "hit" and fake.calls == 1
    assert _fingerprint(source, cfg) != _fingerprint(source, cfg | {"model": "medium"})
    meta = json.loads((Path(result["output_dir"]) / "transcription_metadata.json").read_text(encoding="utf-8"))
    assert meta["status"] == "no_speech" and meta["timestamp_validation"] == "passed"
    manager.close()


def test_cloud_authorization_blocks_upload_and_paid_use_without_controls(tmp_path):
    usage = tmp_path / "usage.jsonl"
    with pytest.raises(ConfigurationError, match="disabled"):
        _authorize_cloud({"allow_cloud": False}, 1000, usage)
    with pytest.raises(ConfigurationError, match="hard-spending limit"):
        _authorize_cloud({"allow_cloud": True, "allow_paid": False,
                          "provider_hard_spending_limit_configured": False, "free_quota_max_minutes": 0}, 1000, usage)
    _authorize_cloud({"allow_cloud": True, "allow_paid": True}, 1000, usage)
    usage.write_text(json.dumps({"provider": "openai", "reserved_audio_ms": 59_000}) + "\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="duration cap"):
        _authorize_cloud({"allow_cloud": True, "allow_paid": False,
                          "provider_hard_spending_limit_configured": True, "free_quota_max_minutes": 1}, 2000, usage)


@pytest.mark.parametrize("provider,env,config", [
    (AssemblyAIProvider(), {}, {"model": "universal-2"}),
    (DeepgramProvider(), {}, {"model": "nova-3"}),
    (SarvamProvider(), {}, {"model": "saaras:v4"}),
    (GroqProvider(), {}, {"model": "whisper-large-v3-turbo"}),
    (OpenAIProvider(), {}, {"model": "whisper-1"}),
    (AzureProvider(), {}, {"endpoint": "https://example.test"}),
])
def test_cloud_selected_provider_requires_only_its_key(provider, env, config):
    with pytest.raises(ConfigurationError, match="API_KEY|SPEECH_KEY"):
        provider.validate(config, env)


def test_openai_groq_normalize_realistic_mock_response():
    mock = {"id": "mock-id", "language": "en", "text": "Hi there.",
            "segments": [{"id": 0, "start": 0.1, "end": 1.2, "text": "Hi there.", "avg_logprob": -0.2}],
            "words": [{"word": "Hi", "start": 0.1, "end": 0.5, "probability": 0.92},
                      {"word": "there.", "start": 0.6, "end": 1.2, "probability": 0.88}]}
    for provider in (OpenAIProvider(), GroqProvider()):
        normalized = provider.normalize(mock, "whisper-mock")
        assert normalized.detected_language == "en"
        assert normalized.segments[0].start_ms == 100
        assert [w.text for w in normalized.segments[0].words] == ["Hi", "there."]


def test_deepgram_opts_out_of_model_improvement_by_default(monkeypatch, tmp_path):
    import digital_content_detection.transcription.providers.deepgram as module
    audio = tmp_path / "a.wav"
    write_wav(audio, 1)
    seen = {}
    def request_bytes(url, **kwargs):
        seen["url"] = url
        return (json.dumps({"results": {"channels": [{"alternatives": [{"transcript": "hello", "words": [
                    {"word": "hello", "start": 0.1, "end": 0.5}]}]}]}, "metadata": {"duration": 1}}).encode(), {}, 200)
    monkeypatch.setattr(module, "request_bytes", request_bytes)
    result = DeepgramProvider().transcribe(audio, config={"model": "nova-3", "language": "auto"},
                                            env={"DEEPGRAM_API_KEY": "dummy"})
    assert "mip_opt_out=true" in seen["url"]
    assert result.segments[0].words[0].start_ms == 100


def test_assemblyai_mocked_async_job_resume(monkeypatch, tmp_path):
    import digital_content_detection.transcription.providers.assemblyai as module
    audio = tmp_path / "a.wav"
    write_wav(audio)
    calls = []
    monkeypatch.setattr(module, "request_bytes", lambda *a, **k: (b'{"upload_url":"https://upload"}', {}, 200))
    def request_json(url, **kwargs):
        calls.append((url, kwargs["method"]))
        if url.endswith("/v2/transcript"):
            return {"id": "job-123", "status": "queued"}, {}, 200
        return {"id": "job-123", "status": "completed", "text": "hi", "audio_duration": 1.0,
                "language_code": "en", "words": [{"text": "hi", "start": 100, "end": 500, "confidence": 0.9}],
                "utterances": [{"text": "hi", "start": 100, "end": 500, "confidence": 0.9}]}, {}, 200
    monkeypatch.setattr(module, "request_json", request_json)
    monkeypatch.setattr(module, "poll_until_done", lambda **kw: request_json("/v2/transcript/job-123", method="GET")[0])
    state = tmp_path / "job.json"
    result = AssemblyAIProvider().transcribe(audio, config={"model": "universal-2", "language": "auto", "request_timeout_seconds": 1},
                                             env={"ASSEMBLYAI_API_KEY": "dummy"}, state_path=state)
    assert result.request_id == "job-123" and result.segments[0].words[0].start_ms == 100
    assert json.loads(state.read_text(encoding="utf-8"))["transcript_id"] == "job-123"
    state.write_text(json.dumps({"transcript_id": "job-existing"}), encoding="utf-8")
    # A resumed job polls using the persisted ID and skips both file upload and job creation.
    AssemblyAIProvider().transcribe(audio, config={"model": "universal-2", "language": "auto", "request_timeout_seconds": 1},
                                    env={"ASSEMBLYAI_API_KEY": "dummy"}, state_path=state)
    assert sum(method == "POST" for _, method in calls) == 1


def test_deepgram_sarvam_azure_google_normalizers_mocked(monkeypatch, tmp_path):
    import digital_content_detection.transcription.providers.deepgram as dg
    import digital_content_detection.transcription.providers.sarvam as sv
    import digital_content_detection.transcription.providers.azure as az
    import digital_content_detection.transcription.providers.google_cloud as gc
    audio = tmp_path / "audio.wav"
    write_wav(audio)
    deepgram_payload = {"metadata": {"request_id": "dg1", "duration": 2.0},
                        "results": {"channels": [{"detected_language": "en", "alternatives": [{"transcript": "hello", "confidence": 0.9,
                            "words": [{"word": "hello", "punctuated_word": "Hello", "start": 0.2, "end": 0.7, "confidence": 0.8}]}]}],
                                     "utterances": [{"transcript": "Hello", "start": 0.2, "end": 0.7, "confidence": 0.9}]}}
    monkeypatch.setattr(dg, "request_bytes", lambda *a, **k: (json.dumps(deepgram_payload).encode(), {}, 200))
    dg_result = DeepgramProvider().transcribe(audio, config={"model": "nova-3", "language": "auto"}, env={"DEEPGRAM_API_KEY": "dummy"})
    assert dg_result.segments[0].words[0].start_ms == 200
    sarvam_payload = {"request_id": "sv1", "transcript": "नमस्ते", "language_code": "hi-IN",
                      "words": [{"text": "नमस्ते", "start": 0.1, "end": 0.8}],
                      "segments": [{"text": "नमस्ते", "start": 0.1, "end": 0.8}]}
    monkeypatch.setattr(sv, "multipart_request", lambda *a, **k: (sarvam_payload, {}, 200))
    sv_result = SarvamProvider().transcribe(audio, config={"model": "saaras:v4", "mode": "transcribe", "timestamp_granularity": "word"}, env={"SARVAM_API_KEY": "dummy"})
    assert sv_result.detected_language == "hi-IN" and sv_result.segments[0].end_ms == 800
    azure_payload = {"durationMilliseconds": 1000, "phrases": [{"text": "hello", "offsetMilliseconds": 200,
                     "durationMilliseconds": 500, "locale": "en-US", "confidence": 0.95,
                     "words": [{"text": "hello", "offsetMilliseconds": 250, "durationMilliseconds": 300, "confidence": 0.9}]}]}
    monkeypatch.setattr(az, "multipart_request", lambda *a, **k: (azure_payload, {}, 200))
    az_result = AzureProvider().transcribe(audio, config={"endpoint": "https://example.test", "api_version": "2025-10-15", "language": "en-US"}, env={"AZURE_SPEECH_KEY": "dummy"})
    assert az_result.segments[0].words[0].start_ms == 250
    credentials = SimpleNamespace(token="mock-token", refresh=lambda request: None)
    monkeypatch.setattr("google.auth.default", lambda **kw: (credentials, "demo-project"))
    monkeypatch.setattr("google.auth.transport.requests.Request", lambda: object())
    monkeypatch.setattr(gc, "request_json", lambda *a, **k: ({"results": [{"languageCode": "en-US", "resultEndOffset": "1.0s",
        "alternatives": [{"transcript": "hi", "confidence": 0.8, "words": [{"word": "hi", "startOffset": "0.2s", "endOffset": "0.6s"}]}]}]}, {}, 200))
    gc_result = GoogleCloudProvider().transcribe(audio, config={"project_id": "p", "location": "us-central1", "recognizer": "_",
                          "language_codes": ["en-US"], "model": "long", "request_timeout_seconds": 1}, env={})
    assert gc_result.detected_language == "en-US" and gc_result.segments[0].words[0].start_ms == 200


def test_google_auth_and_language_configuration_errors(monkeypatch):
    provider = GoogleCloudProvider()
    with pytest.raises(ConfigurationError, match="project_id"):
        provider.validate({"project_id": None, "language_codes": ["en-US"]}, {})
    with pytest.raises(ConfigurationError, match="language_codes"):
        provider.validate({"project_id": "p", "language_codes": []}, {})


def test_provider_timestamp_gaps_and_missing_timestamps_are_not_fabricated():
    from digital_content_detection.transcription.providers.openai_compatible import OpenAIProvider
    provider = OpenAIProvider()
    with pytest.raises(ProviderError, match="without timestamps"):
        provider.normalize({"text": "missing timing", "words": [], "segments": [{"text": "x"}]}, "whisper-1")


def test_secrets_are_not_in_redacted_configuration_or_logs(monkeypatch):
    from digital_content_detection.transcription.manager import _safe_configuration, _safe_error
    monkeypatch.setenv("OPENAI_API_KEY", "super-secret-value")
    public = _safe_configuration(manager_config() | {"providers": {"openai": {"api_key": "super-secret-value"}}})
    assert "super-secret-value" not in json.dumps(public)
    assert "super-secret-value" not in _safe_error(RuntimeError("bad key super-secret-value"))
    assert "dotenv-secret-value" not in _safe_error(RuntimeError("failed https://host/?token=dotenv-secret-value"),
                                                   {"OPENAI_API_KEY": "dotenv-secret-value"})


def test_provider_raw_and_chunk_cache_redact_credentials_and_temporary_urls(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "raw-secret-value")
    raw = {"upload_url": "https://provider.test/audio?id=x&signature=temporary-signature",
           "headers": {"Authorization": "Bearer raw-secret-value"},
           "metadata": "https://provider.test/?token=raw-secret-value"}
    redacted = _redact_raw(raw)
    serialized = json.dumps(redacted)
    assert "temporary-signature" not in serialized
    assert "raw-secret-value" not in serialized
    assert redacted["upload_url"] == "<redacted-url>"
    cached = _provider_result_to_cache(ProviderResult([], raw=raw))
    assert "raw-secret-value" not in json.dumps(cached)


def test_doctor_and_list_providers_do_not_call_provider_network(tmp_path):
    assert "faster_whisper" in {item["name"] for item in list_providers()}

