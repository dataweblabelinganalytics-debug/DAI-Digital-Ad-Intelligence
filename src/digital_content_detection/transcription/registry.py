from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .base import TranscriptionProvider
from .exceptions import ConfigurationError
from .schemas import ProviderCapabilities


@dataclass(frozen=True)
class ProviderRegistration:
    name: str
    module: str
    class_name: str
    capabilities: ProviderCapabilities
    default_model: str
    notes: str = ""


REGISTRY: dict[str, ProviderRegistration] = {
    "faster_whisper": ProviderRegistration("faster_whisper", ".providers.faster_whisper", "FasterWhisperProvider",
        ProviderCapabilities(True, True, True, True, True, False, None, None, ("wav",), False), "small", "Local CPU INT8 default"),
    "assemblyai": ProviderRegistration("assemblyai", ".providers.assemblyai", "AssemblyAIProvider",
        ProviderCapabilities(True, True, True, True, True, True, 2_200_000_000, 36_000, ("wav", "mp3", "m4a", "flac"), True), "universal-2", "Async upload and job polling; diarization optional"),
    "deepgram": ProviderRegistration("deepgram", ".providers.deepgram", "DeepgramProvider",
        ProviderCapabilities(True, True, True, True, None, True, 2_000_000_000, 540, ("wav", "mp3", "flac", "m4a"), False), "nova-3", "Pre-recorded REST; timing/diarization depend on selected model and request"),
    "sarvam": ProviderRegistration("sarvam", ".providers.sarvam", "SarvamProvider",
        ProviderCapabilities(True, True, True, True, True, False, None, 30, ("wav", "mp3", "aac", "flac", "ogg", "m4a", "webm"), False), "saaras:v4", "REST only; batch diarization is not implemented in this adapter"),
    "groq": ProviderRegistration("groq", ".providers.openai_compatible", "GroqProvider",
        ProviderCapabilities(True, True, True, True, True, False, 25_000_000, None, ("wav", "mp3", "flac", "mp4", "m4a", "ogg", "webm"), False), "whisper-large-v3-turbo", "OpenAI-compatible transcription endpoint"),
    "openai": ProviderRegistration("openai", ".providers.openai_compatible", "OpenAIProvider",
        ProviderCapabilities(True, True, True, True, True, False, 25_000_000, None, ("wav", "mp3", "flac", "mp4", "m4a", "ogg", "webm"), False), "whisper-1", "Timestamped Whisper endpoint; model currently documented through 2027-02-26"),
    "google": ProviderRegistration("google", ".providers.google_cloud", "GoogleCloudProvider",
        ProviderCapabilities(True, True, False, True, None, False, 9_000_000, 55, ("wav", "flac", "mp3"), False), "long", "Synchronous Speech-to-Text v2; configured language codes and google-auth required"),
    "azure": ProviderRegistration("azure", ".providers.azure", "AzureProvider",
        ProviderCapabilities(True, True, True, True, None, True, 300_000_000, 7200, ("wav", "mp3", "flac", "ogg", "m4a"), False), "azure-fast-transcription", "Fast transcription REST API; key/endpoint or region required"),
}


def list_providers() -> list[dict[str, Any]]:
    return [{"name": r.name, "default_model": r.default_model, "capabilities": r.capabilities.to_dict(), "notes": r.notes}
            for r in REGISTRY.values()]


def get_provider(name: str) -> TranscriptionProvider:
    registration = REGISTRY.get(name)
    if not registration:
        raise ConfigurationError("UNKNOWN_PROVIDER", f"Unknown provider {name!r}; supported: {', '.join(REGISTRY)}")
    from importlib import import_module
    import digital_content_detection.transcription as package
    module = import_module(registration.module, package.__name__)
    return getattr(module, registration.class_name)()
