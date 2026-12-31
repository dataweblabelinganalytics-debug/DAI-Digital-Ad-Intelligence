from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ProviderCapabilities:
    segment_timestamps: bool
    word_timestamps: bool
    auto_language_detection: bool
    multilingual: bool
    mixed_language: bool | None
    speaker_diarization: bool
    max_file_bytes: int | None
    max_audio_duration_seconds: float | None
    supported_input_formats: tuple[str, ...]
    async_processing: bool
    streaming: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Word:
    text: str
    start_ms: int
    end_ms: int
    confidence: float | None = None
    speaker_id: str | None = None
    chunk_id: str | None = None
    word_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SpeechSegment:
    text: str
    start_ms: int
    end_ms: int
    words: list[Word] = field(default_factory=list)
    language: str | None = None
    speaker_id: str | None = None
    confidence: float | None = None
    quality: dict[str, Any] = field(default_factory=dict)
    chunk_id: str | None = None
    segment_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "segment_id": self.segment_id,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "start_time": None,
            "end_time": None,
            "duration_ms": self.end_ms - self.start_ms,
            "text": self.text,
            "language": self.language,
            "speaker_id": self.speaker_id,
            "confidence": self.confidence,
            "quality": self.quality,
            "chunk_id": self.chunk_id,
            "words": [w.to_dict() for w in self.words],
        }


@dataclass
class ProviderResult:
    segments: list[SpeechSegment]
    detected_language: str | None = None
    language_confidence: float | None = None
    actual_model: str | None = None
    request_id: str | None = None
    raw: Any = None
    warnings: list[str] = field(default_factory=list)
    processed_audio_duration_ms: int = 0


@dataclass(frozen=True)
class AudioChunk:
    chunk_id: str
    path: str
    start_ms: int
    end_ms: int
    core_start_ms: int
    core_end_ms: int
