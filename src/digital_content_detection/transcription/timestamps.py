from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from .exceptions import TimestampError
from .schemas import SpeechSegment, Word


def seconds_to_ms(value: object, *, field: str = "timestamp") -> int:
    try:
        number = Decimal(str(value))
    except Exception as e:
        raise TimestampError("INVALID_TIMESTAMP", f"{field} is not numeric") from e
    if not number.is_finite() or number < 0:
        raise TimestampError("INVALID_TIMESTAMP", f"{field} must be finite and non-negative")
    return int((number * 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_ms(value: int) -> str:
    if value < 0:
        raise TimestampError("INVALID_TIMESTAMP", "Timestamp cannot be negative")
    hours, rest = divmod(value, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def validate_segments(segments: list[SpeechSegment], duration_ms: int) -> list[SpeechSegment]:
    if duration_ms < 0:
        raise TimestampError("INVALID_DURATION", "Media duration must be non-negative")
    ordered = sorted(segments, key=lambda x: (x.start_ms, x.end_ms, x.text))
    for seg in ordered:
        if seg.start_ms < 0 or seg.end_ms <= seg.start_ms:
            raise TimestampError("INVALID_SEGMENT_TIME", f"Invalid segment interval [{seg.start_ms}, {seg.end_ms})")
        if seg.end_ms > duration_ms + 1000:
            raise TimestampError("SEGMENT_OUT_OF_RANGE", f"Segment end {seg.end_ms}ms exceeds media duration {duration_ms}ms")
        for word in seg.words:
            if not word.text.strip() or word.start_ms < 0 or word.end_ms <= word.start_ms:
                raise TimestampError("INVALID_WORD_TIME", f"Invalid word interval [{word.start_ms}, {word.end_ms})")
            if word.start_ms < seg.start_ms - 100 or word.end_ms > seg.end_ms + 100:
                raise TimestampError("WORD_OUTSIDE_SEGMENT", "Word timestamp falls outside its speech segment")
            if word.end_ms > duration_ms + 1000:
                raise TimestampError("WORD_OUT_OF_RANGE", f"Word end {word.end_ms}ms exceeds media duration {duration_ms}ms")
    return ordered


def shift_segment(segment: SpeechSegment, offset_ms: int, chunk_id: str) -> SpeechSegment:
    return SpeechSegment(
        text=segment.text, start_ms=segment.start_ms + offset_ms, end_ms=segment.end_ms + offset_ms,
        words=[Word(w.text, w.start_ms + offset_ms, w.end_ms + offset_ms, w.confidence, w.speaker_id, chunk_id)
               for w in segment.words],
        language=segment.language, speaker_id=segment.speaker_id, confidence=segment.confidence,
        quality=dict(segment.quality), chunk_id=chunk_id,
    )
