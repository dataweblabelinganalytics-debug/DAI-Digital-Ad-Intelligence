from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from .exceptions import TimestampError
from .schemas import SpeechSegment, Word
from .timestamps import seconds_to_ms


def _optional_float(value: Any) -> float | None:
    try:
        result = float(value)
        return result if result == result else None
    except (TypeError, ValueError):
        return None


def normalize_word_segments(items: list[dict[str, Any]], *, time_unit: str = "seconds",
                            text_key: str = "text", start_key: str = "start", end_key: str = "end",
                            confidence_key: str = "confidence", speaker_key: str = "speaker_id",
                            segment_confidence_key: str = "confidence", language: str | None = None,
                            chunk_id: str | None = None) -> list[SpeechSegment]:
    """Convert provider-native segment objects without estimating missing timestamps."""
    multiplier = 1 if time_unit == "milliseconds" else 1000
    segments: list[SpeechSegment] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        try:
            start = _timestamp_ms(item[start_key], multiplier)
            end = _timestamp_ms(item[end_key], multiplier)
        except (KeyError, TypeError, ValueError) as e:
            raise TimestampError("MISSING_TIMESTAMP", f"Provider segment {idx} has no usable timestamps") from e
        text = str(item.get(text_key) or "").strip()
        if not text:
            continue
        words: list[Word] = []
        raw_words = item.get("words") or []
        if raw_words and not isinstance(raw_words, list):
            raise ValueError(f"Provider segment {idx} words field must be a list")
        for widx, w in enumerate(raw_words):
            if not isinstance(w, dict):
                continue
            wtext = w.get("text", w.get("word", w.get("punctuated_word")))
            wtext = str(wtext or "").strip()
            if not wtext:
                continue
            try:
                ws = _timestamp_ms(w.get(start_key, w.get("start")), multiplier)
                we = _timestamp_ms(w.get(end_key, w.get("end")), multiplier)
            except (TypeError, ValueError) as e:
                raise TimestampError("MISSING_WORD_TIMESTAMP", f"Provider word {widx} has no usable timestamps") from e
            words.append(Word(text=wtext, start_ms=ws, end_ms=we,
                              confidence=_optional_float(w.get(confidence_key)),
                              speaker_id=str(w.get(speaker_key)) if w.get(speaker_key) is not None else None,
                              chunk_id=chunk_id))
        segments.append(SpeechSegment(text=text, start_ms=start, end_ms=end, words=words,
                                      language=str(item.get("language") or language) if item.get("language") or language else None,
                                      speaker_id=str(item.get(speaker_key)) if item.get(speaker_key) is not None else None,
                                      confidence=_optional_float(item.get(segment_confidence_key)),
                                      quality={k: item[k] for k in ("avg_logprob", "no_speech_prob", "compression_ratio") if item.get(k) is not None},
                                      chunk_id=chunk_id, segment_id=str(item.get("id", idx))))
    return segments


def dedupe_chunk_words(segments: list[SpeechSegment]) -> tuple[list[SpeechSegment], int]:
    """Only collapse identical lexical items whose timestamps coincide in chunk overlap."""
    candidates = sorted((w for seg in segments for w in seg.words), key=lambda w: (w.start_ms, w.end_ms, w.text.casefold()))
    kept: list[Word] = []
    duplicates = 0
    for word in candidates:
        key = _word_key(word.text)
        duplicate = next((prev for prev in reversed(kept)
                          if word.start_ms - prev.start_ms > -350 and word.start_ms - prev.start_ms <= 350
                          and _word_key(prev.text) == key
                          and abs(word.end_ms - prev.end_ms) <= 500), None)
        if duplicate is not None and word.chunk_id != duplicate.chunk_id:
            duplicates += 1
            continue
        kept.append(word)
    return kept, duplicates


def _word_key(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[^\w]+", "", value, flags=re.UNICODE)


def _timestamp_ms(value: Any, multiplier: int) -> int:
    try:
        number = Decimal(str(value))
    except Exception as e:
        raise ValueError("Provider timestamp is not numeric") from e
    if not number.is_finite() or number < 0:
        raise ValueError("Provider timestamp must be finite and non-negative")
    return int((number * multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def serialize_text(segments: list[SpeechSegment], *, detected_language: str | None,
                   video_duration_ms: int, video_id: str, source_filename: str,
                   provider: str, model: str | None) -> tuple[dict[str, Any], str, str]:
    from .timestamps import format_ms
    words: list[Word] = []
    seen: set[int] = set()
    for segment in segments:
        segment.words.sort(key=lambda w: (w.start_ms, w.end_ms, w.text))
        for word in segment.words:
            if id(word) not in seen:
                seen.add(id(word))
                words.append(word)
    words.sort(key=lambda w: (w.start_ms, w.end_ms, w.text))
    for i, word in enumerate(words, 1):
        word.word_id = f"W{i:06d}"
    json_segments = []
    for i, segment in enumerate(segments, 1):
        segment.segment_id = f"L{i:06d}"
        item = segment.to_dict()
        item["start_time"] = format_ms(segment.start_ms)
        item["end_time"] = format_ms(segment.end_ms)
        json_segments.append(item)
    body = {
        "schema_version": "1.0", "video_id": video_id, "source_filename": source_filename,
        "source_sha256": None, "video_duration_ms": video_duration_ms,
        "audio_stream": {}, "audio_timeline_mapping": {}, "provider": provider, "model": model,
        "actual_model": None, "detected_language": detected_language, "language_confidence": None,
        "status": "completed" if json_segments else "no_speech",
        "capabilities": {}, "timestamp_precision": "milliseconds",
        "segments": json_segments, "words": [word.to_dict() for word in words],
        "silence_intervals": [], "quality_indicators": {}, "warnings": [], "errors": [],
    }
    txt = [f"VIDEO: {source_filename}", f"PROVIDER: {provider}", f"MODEL: {model or 'unknown'}",
           f"DETECTED LANGUAGE: {detected_language or 'unknown'}", ""]
    jsonl = []
    for seg in json_segments:
        txt.extend((f"[{seg['segment_id']}] [{seg['start_time']} - {seg['end_time']}]", seg["text"], ""))
        jsonl.append(seg)
    return body, "\n".join(txt), "\n".join(__import__("json").dumps(x, ensure_ascii=False) for x in jsonl) + ("\n" if jsonl else "")
