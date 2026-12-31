from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any

from .exceptions import IncompatibleTranscriptError


@dataclass
class AnalysisUnit:
    unit_id: str
    start_ms: int
    end_ms: int
    text: str
    normalized_text: str
    source_refs: list[dict[str, Any]] = field(default_factory=list)
    source_line_ids: list[str] = field(default_factory=list)
    source_word_ids: list[str] = field(default_factory=list)
    speaker_ids: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_for_analysis(text: str, *, form: str = "NFC", strip_punctuation: bool = False) -> str:
    normalized = unicodedata.normalize(form, text)
    normalized = re.sub(r"\s+", " ", normalized).strip().casefold()
    if strip_punctuation:
        normalized = "".join(ch if unicodedata.category(ch)[0] in {"L", "M", "N"} or ch.isspace() else " " for ch in normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def build_analysis_units(transcript: dict[str, Any], config: dict[str, Any]) -> tuple[list[AnalysisUnit], list[str]]:
    segments = transcript.get("segments")
    duration = transcript.get("video_duration_ms")
    if not isinstance(duration, int) or duration <= 0:
        raise IncompatibleTranscriptError("MISSING_VIDEO_DURATION", "Timestamp-based segmentation requires a positive integer video_duration_ms")
    if not isinstance(segments, list):
        raise IncompatibleTranscriptError("MISSING_SEGMENTS", "Transcript must contain a segments array")
    warnings: list[str] = []
    target = round(config["target_unit_seconds"] * 1000)
    maximum = round(config["max_unit_seconds"] * 1000)
    form = config.get("normalize_unicode", "NFC")
    units: list[AnalysisUnit] = []
    pending: list[dict[str, Any]] = []

    def emit(items: list[dict[str, Any]], index: int, *, force_segment: bool = False) -> None:
        if not items:
            return
        refs: list[dict[str, Any]] = []
        line_ids: list[str] = []
        word_ids: list[str] = []
        speakers: list[str] = []
        languages: list[str] = []
        texts: list[str] = []
        for item in items:
            if item["kind"] == "segment":
                line_id = item["line_id"]
                refs.append({"line_id": line_id, "word_ids": [], "word_indexes": []})
                texts.append(item["text"])
                if item.get("speaker_id") is not None:
                    speakers.append(str(item["speaker_id"]))
                if item.get("language"):
                    languages.append(str(item["language"]))
            else:
                line_id = item["line_id"]
                if refs and refs[-1]["line_id"] == line_id:
                    ref = refs[-1]
                else:
                    ref = {"line_id": line_id, "word_ids": [], "word_indexes": []}
                    refs.append(ref)
                if item.get("word_id") is not None:
                    ref["word_ids"].append(str(item["word_id"]))
                    word_ids.append(str(item["word_id"]))
                else:
                    ref["word_indexes"].append(item["word_index"])
                texts.append(item["text"])
                if item.get("speaker_id") is not None:
                    speakers.append(str(item["speaker_id"]))
                if item.get("language"):
                    languages.append(str(item["language"]))
            line_ids.append(line_id)
        original = _join_text(texts)
        units.append(AnalysisUnit(
            unit_id=f"U{index:06d}", start_ms=min(x["start_ms"] for x in items),
            end_ms=max(x["end_ms"] for x in items), text=original,
            normalized_text=normalize_for_analysis(original, form=form, strip_punctuation=config.get("strip_punctuation", False)),
            source_refs=_dedupe_refs(refs), source_line_ids=list(dict.fromkeys(line_ids)),
            source_word_ids=list(dict.fromkeys(word_ids)), speaker_ids=list(dict.fromkeys(speakers)),
            languages=list(dict.fromkeys(languages))))

    segment_rows: list[dict[str, Any]] = []
    for i, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise IncompatibleTranscriptError("INVALID_SEGMENT", f"Transcript segment {i} must be an object")
        line_id = segment.get("segment_id")
        start, end = segment.get("start_ms"), segment.get("end_ms")
        if not isinstance(line_id, str) or not line_id:
            raise IncompatibleTranscriptError("MISSING_LINE_ID", f"Transcript segment {i} has no stable segment_id")
        if not isinstance(start, int) or not isinstance(end, int) or start < 0 or start >= duration or end <= start or end > duration:
            raise IncompatibleTranscriptError("INVALID_SEGMENT_TIME", f"Transcript segment {line_id} has invalid millisecond timestamps")
        segment_rows.append({"segment": segment, "line_id": line_id, "start_ms": start, "end_ms": min(end, duration), "order": i})
    segment_rows.sort(key=lambda row: (row["start_ms"], row["end_ms"], row["order"]))

    unit_index = 1
    for row in segment_rows:
        segment = row["segment"]
        line_id = row["line_id"]
        words = segment.get("words") or []
        if not isinstance(words, list):
            raise IncompatibleTranscriptError("INVALID_WORDS", f"Transcript segment {line_id} words must be an array")
        if words:
            for widx, word in enumerate(words):
                if not isinstance(word, dict):
                    raise IncompatibleTranscriptError("INVALID_WORD", f"Transcript word {widx} in {line_id} must be an object")
                start, end = word.get("start_ms"), word.get("end_ms")
                if not isinstance(start, int) or not isinstance(end, int) or start < 0 or start >= duration or end <= start or end > duration:
                    raise IncompatibleTranscriptError("INVALID_WORD_TIME", f"Transcript word {widx} in {line_id} has invalid millisecond timestamps")
                if start < row["start_ms"] - 1000 or end > row["end_ms"] + 1000:
                    warnings.append(f"Word timestamp in {line_id} lies outside its segment estimate; retained as supplied")
                value = word.get("text", word.get("word"))
                if not isinstance(value, str) or not value.strip():
                    continue
                pending_item = {"kind": "word", "line_id": line_id, "word_id": word.get("word_id"),
                               "word_index": widx, "text": value, "start_ms": start, "end_ms": min(end, duration),
                               "speaker_id": word.get("speaker_id", segment.get("speaker_id")),
                               "language": segment.get("language")}
                pending_span = (max(item["end_ms"] for item in pending) - min(item["start_ms"] for item in pending)) if pending else 0
                sentence_ended = bool(pending and re.search(r"[.!?。！？]\s*$", pending[-1]["text"]))
                if pending and (pending_span >= maximum or pending_span >= target and sentence_ended):
                    emit(pending, unit_index)
                    unit_index += 1
                    pending = []
                if pending and max(pending[-1]["end_ms"], pending_item["end_ms"]) - pending[0]["start_ms"] > maximum:
                    emit(pending, unit_index)
                    unit_index += 1
                    pending = []
                pending.append(pending_item)
                if pending_item["end_ms"] - pending[0]["start_ms"] >= target and re.search(r"[.!?。！？]\s*$", value):
                    emit(pending, unit_index)
                    unit_index += 1
                    pending = []
        else:
            value = segment.get("text")
            if not isinstance(value, str) or not value.strip():
                continue
            item = {"kind": "segment", "line_id": line_id, "text": value,
                    "start_ms": row["start_ms"], "end_ms": row["end_ms"],
                    "speaker_id": segment.get("speaker_id"), "language": segment.get("language")}
            if pending and item["end_ms"] - pending[0]["start_ms"] > maximum:
                emit(pending, unit_index)
                unit_index += 1
                pending = []
            pending.append(item)
            span = pending[-1]["end_ms"] - pending[0]["start_ms"]
            if span >= target or span >= maximum:
                emit(pending, unit_index)
                unit_index += 1
                pending = []
            if item["end_ms"] - item["start_ms"] > maximum:
                warnings.append(f"Long segment-only transcript row {line_id} could not be subdivided without word timestamps")
    if pending:
        emit(pending, unit_index)
    return units, list(dict.fromkeys(warnings))


def _join_text(texts: list[str]) -> str:
    if not texts:
        return ""
    if all(text[:1].isspace() for text in texts[1:]):
        return "".join(texts).strip()
    return re.sub(r"\s+", " ", " ".join(t.strip() for t in texts if t.strip())).strip()


def _dedupe_refs(refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for ref in refs:
        existing = merged.setdefault(ref["line_id"], {"line_id": ref["line_id"], "word_ids": [], "word_indexes": []})
        existing["word_ids"].extend(ref["word_ids"])
        existing["word_indexes"].extend(ref["word_indexes"])
    return list(merged.values())
