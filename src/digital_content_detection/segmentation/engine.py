from __future__ import annotations

import hashlib
import json
import math
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..transcription.metrics import ProcessMetrics
from ..transcription.timestamps import format_ms
from . import ENGINE_VERSION, SCHEMA_VERSION
from .exceptions import SegmentationError
from .features import find_transition_cues, gap_change, lexical_change, load_transition_phrases, score_signals
from .semantic import SemanticEncoder
from .text import AnalysisUnit, build_analysis_units


def transcript_hash(transcript: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(transcript, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class SegmentationEngine:
    def __init__(self, config: dict[str, Any], *, encoder: Any | None = None):
        self.config = config
        self.encoder = encoder
        self.model_init_ms: int | None = None
        self.embedding_ms = 0

    def run(self, transcript: dict[str, Any], phrase_version: str, phrases: list[dict[str, str]]) -> dict[str, Any]:
        metrics = ProcessMetrics()
        started = time.perf_counter()
        units, warnings = build_analysis_units(transcript, self.config)
        timeline_mapping = transcript.get("audio_timeline_mapping") or transcript.get("audio_stream", {}).get("timeline_mapping")
        if not timeline_mapping:
            warnings.append("Audio-to-video timeline mapping is unspecified; all output intervals require review")
        if transcript.get("status") == "partial":
            warnings.append("Input transcription is partial; segmentation intervals require review and are not cache-complete")
        candidates, features = self._score_candidates(units, phrases, int(transcript["video_duration_ms"]))
        groups = self._form_groups(len(units), candidates)
        duration = int(transcript["video_duration_ms"])
        segments = self._make_segments(transcript, units, groups, duration)
        unobserved = _unobserved_intervals(transcript, duration, round(self.config["speech_gap_threshold_seconds"] * 1000))
        if not transcript.get("segments"):
            warnings.append("No timestamped speech segments were present; entire media duration is unobserved")
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        resource_metrics = metrics.finish()
        if self.encoder is not None:
            self.model_init_ms = getattr(self.encoder, "initialization_ms", None)
            self.embedding_ms = int(getattr(self.encoder, "encode_ms", 0))
        return {
            "schema_version": SCHEMA_VERSION, "video_id": transcript.get("video_id"),
            "source_filename": transcript.get("source_filename"), "source_sha256": transcript.get("source_sha256"),
            "transcription_artifact_hash": transcript_hash(transcript),
            "transcription_provider": transcript.get("provider"), "transcription_model": transcript.get("actual_model", transcript.get("model")),
            "transcription_language": transcript.get("detected_language"), "video_duration_ms": duration,
            "transcription_status": transcript.get("status"),
            "audio_timeline_mapping": timeline_mapping,
            "timeline_mapping_specified": bool(timeline_mapping),
            "segmentation_strategy": self.config["strategy"], "sensitivity": self.config["sensitivity"],
            "status": "partial" if transcript.get("status") == "partial" else ("no_speech" if not units else "completed"), "segments": segments,
            "unobserved_intervals": unobserved, "warnings": list(dict.fromkeys(warnings)), "errors": [],
            "metrics": {"analysis_unit_count": len(units), "candidate_count": len(candidates),
                        "accepted_boundary_count": sum(bool(x["accepted"]) and not x["is_endpoint"] for x in candidates),
                        "rejected_boundary_count": sum(not x["accepted"] for x in candidates),
                        "review_boundary_count": sum(bool(x["needs_review"]) for x in candidates),
                        "logical_segment_count": len(segments), "processing_duration_ms": elapsed_ms,
                        "model_initialization_duration_ms": self.model_init_ms, "embedding_duration_ms": self.embedding_ms,
                        "real_time_factor": elapsed_ms / (duration if duration else 1), "resource_metrics": resource_metrics},
            "phrase_dictionary_version": phrase_version,
            "configuration": _safe_config(self.config),
            "processed_at_utc": datetime.now(timezone.utc).isoformat(),
            "resolved_model_revision": getattr(self.encoder, "resolved_revision", None),
            "_analysis_units": [unit.to_dict() for unit in units],
            "_boundary_candidates": candidates,
            "_features": features,
        }

    def _score_candidates(self, units: list[AnalysisUnit], phrases: list[dict[str, str]], duration_ms: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        endpoints = [self._endpoint_candidate("B000000", 0, "start", units[0] if units else None, 0)]
        if not units:
            return [endpoints[0], self._endpoint_candidate("B000001", 0, "end", None, duration_ms)], []
        if len(units) == 1:
            return [endpoints[0], self._endpoint_candidate("B000001", len(units), "end", units[0], duration_ms)], []
        contexts: list[tuple[str, str]] = []
        pairs: list[tuple[int, int, str, str]] = []
        left_count = self.config["left_context_units"]
        right_count = self.config["right_context_units"]
        for boundary in range(1, len(units)):
            left_units = units[max(0, boundary-left_count):boundary] if left_count else units[boundary-1:boundary]
            right_units = units[boundary:min(len(units), boundary+right_count)] if right_count else units[boundary:boundary+1]
            left = " ".join(x.normalized_text for x in left_units if x.normalized_text)
            right = " ".join(x.normalized_text for x in right_units if x.normalized_text)
            contexts.append((left, right))
            pairs.append((boundary-1, boundary, left, right))
        semantic_values: list[float | None] = [None] * len(pairs)
        if self.config["strategy"] in {"hybrid", "semantic"}:
            encoder = self.encoder or SemanticEncoder(self.config)
            self.encoder = encoder
            vectors = encoder.encode([side for pair in contexts for side in pair])
            semantic_values = [_semantic_change(vectors[i*2], vectors[i*2+1]) for i in range(len(pairs))]
        candidates = list(endpoints)
        features: list[dict[str, Any]] = []
        gap_threshold = round(self.config["speech_gap_threshold_seconds"] * 1000)
        weights = self.config["weights"]
        if self.config["strategy"] == "semantic":
            weights = {"semantic": 1.0, "lexical": 0, "transition": 0, "gap": 0}
        elif self.config["strategy"] == "lexical":
            weights = {"semantic": 0, "lexical": 0.65, "transition": 0.25, "gap": 0.10}
        for index, (left_idx, right_idx, left, right) in enumerate(pairs):
            previous, following = units[left_idx], units[right_idx]
            gap = max(0, following.start_ms - previous.end_ms)
            matches = find_transition_cues(previous.text, following.text, phrases)
            semantic = semantic_values[index]
            lexical = lexical_change(left, right) if self.config["strategy"] != "semantic" else None
            transition = (0.85 if matches else 0.0) if self.config["strategy"] != "semantic" else None
            gap_signal = gap_change(gap, gap_threshold) if self.config["strategy"] != "semantic" else None
            signals = {"semantic": semantic, "lexical": lexical, "transition": transition, "gap": gap_signal}
            score = score_signals(signals, weights)
            candidate = {
                "boundary_id": f"B{index+1:06d}", "candidate_index": right_idx,
                "timestamp_ms": _boundary_time(previous, following),
                "start_time": format_ms(_boundary_time(previous, following)),
                "uncertainty_interval_ms": {"start_ms": min(previous.end_ms, following.start_ms),
                                            "end_ms": max(previous.end_ms, following.start_ms)},
                "uncertainty_ms": abs(following.start_ms - previous.end_ms),
                "overlap_between_units": previous.end_ms > following.start_ms,
                "left_unit_ids": [u.unit_id for u in units[max(0, right_idx-left_count):right_idx]],
                "right_unit_ids": [u.unit_id for u in units[right_idx:min(len(units), right_idx+right_count)]],
                "source_line_ids": list(dict.fromkeys(previous.source_line_ids + following.source_line_ids)),
                "source_word_ids": list(dict.fromkeys(previous.source_word_ids + following.source_word_ids)),
                "signals": signals, "transition_cues": matches, "transcript_gap_ms": gap,
                "speaker_change": bool(set(previous.speaker_ids) and set(following.speaker_ids) and set(previous.speaker_ids).isdisjoint(following.speaker_ids)),
                "boundary_score": score, "smoothed_score": score, "accepted": False,
                "decision_reason": "pending_local_peak_check", "needs_review": False, "is_endpoint": False,
            }
            candidates.append(candidate)
            features.append({"boundary_id": candidate["boundary_id"], "left_unit_ids": candidate["left_unit_ids"],
                             "right_unit_ids": candidate["right_unit_ids"], "signals": signals,
                             "boundary_score": score, "transition_cues": matches,
                             "transcript_gap_ms": gap, "speaker_change": candidate["speaker_change"]})
        interior = candidates[1:]
        threshold = self.config["thresholds"][self.config["sensitivity"]]
        for i, candidate in enumerate(interior):
            previous_score = interior[i-1]["boundary_score"] if i else 0.0
            next_score = interior[i+1]["boundary_score"] if i+1 < len(interior) else 0.0
            # Keep the local boundary signal dominant. Equal neighbor weighting
            # can wash out a short, sharp topic change between timestamped units.
            candidate["smoothed_score"] = .8*candidate["boundary_score"] + .1*previous_score + .1*next_score
            candidate["decision_score"] = candidate["smoothed_score"]
            is_peak = candidate["boundary_score"] >= previous_score and candidate["boundary_score"] >= next_score
            contextual = max(candidate["signals"].get("semantic") or 0.0, candidate["signals"].get("lexical") or 0.0)
            cue_supported = bool(candidate["transition_cues"]) and contextual >= self.config["contextual_support_threshold"]
            candidate["accepted"] = candidate["decision_score"] >= threshold and is_peak
            if candidate["accepted"]:
                candidate["decision_reason"] = "smoothed_threshold_and_local_peak"
            elif cue_supported and candidate["decision_score"] >= threshold * .85:
                candidate["accepted"] = True
                candidate["decision_reason"] = "transition_cue_with_contextual_support"
            else:
                candidate["decision_reason"] = "below_threshold_or_not_local_peak"
            candidate["needs_review"] = candidate["overlap_between_units"] or candidate["uncertainty_ms"] >= gap_threshold and gap_threshold > 0
            candidate["reason_codes"] = _reason_codes(candidate["signals"], candidate["transition_cues"], candidate["accepted"])
        candidates.append(self._endpoint_candidate(f"B{len(units):06d}", len(units), "end", units[-1], duration_ms))
        return candidates, features

    @staticmethod
    def _endpoint_candidate(boundary_id: str, index: int, kind: str, unit: AnalysisUnit | None,
                            timestamp: int) -> dict[str, Any]:
        return {"boundary_id": boundary_id, "candidate_index": index, "timestamp_ms": timestamp,
                "start_time": format_ms(timestamp), "uncertainty_interval_ms": {"start_ms": timestamp, "end_ms": timestamp},
                "uncertainty_ms": 0, "overlap_between_units": False,
                "left_unit_ids": [unit.unit_id] if unit and kind == "end" else [],
                "right_unit_ids": [unit.unit_id] if unit and kind == "start" else [],
                "source_line_ids": list(unit.source_line_ids) if unit else [],
                "source_word_ids": list(unit.source_word_ids) if unit else [],
                "signals": {}, "transition_cues": [],
                "transcript_gap_ms": 0, "speaker_change": False, "boundary_score": 1.0,
                "smoothed_score": 1.0, "accepted": True, "decision_reason": f"timeline_{kind}_endpoint",
                "needs_review": False, "is_endpoint": True, "reason_codes": [f"timeline_{kind}"]}

    def _form_groups(self, unit_count: int, candidates: list[dict[str, Any]]) -> list[tuple[int, int, dict[str, Any] | None, dict[str, Any] | None]]:
        if unit_count == 0:
            return []
        accepted = [x for x in candidates if x["accepted"] and not x["is_endpoint"]]
        accepted.sort(key=lambda x: x["candidate_index"])
        groups = []
        first = 0
        previous_boundary = None
        for candidate in accepted:
            boundary = candidate["candidate_index"]
            if boundary <= first:
                continue
            groups.append((first, boundary, previous_boundary, candidate))
            first = boundary
            previous_boundary = candidate
        groups.append((first, unit_count, previous_boundary, None))
        return groups

    def _make_segments(self, transcript: dict[str, Any], units: list[AnalysisUnit], groups: list[tuple[int, int, dict[str, Any] | None, dict[str, Any] | None]], duration: int) -> list[dict[str, Any]]:
        result = []
        for index, (start_i, end_i, left_boundary, right_boundary) in enumerate(groups, start=1):
            group = units[start_i:end_i]
            start_ms = 0 if left_boundary is None else int(left_boundary["timestamp_ms"])
            end_ms = duration if right_boundary is None else int(right_boundary["timestamp_ms"])
            if end_ms <= start_ms:
                raise SegmentationError("NON_POSITIVE_SEGMENT", f"Boundary refinement produced non-positive segment {index}")
            refs = _merge_source_refs(group)
            text = _join_owned_text(group)
            duration_ms = end_ms - start_ms
            adjacent_boundaries = [b for b in (left_boundary, right_boundary) if b]
            needs_review = (duration_ms < round(self.config["short_segment_review_seconds"] * 1000)
                            and not any(b["transition_cues"] and b["boundary_score"] >= self.config["strong_transition_threshold"] for b in adjacent_boundaries))
            if not transcript.get("audio_timeline_mapping") and not transcript.get("audio_stream", {}).get("timeline_mapping"):
                needs_review = True
            if transcript.get("status") == "partial":
                needs_review = True
            result.append({
                "content_segment_id": f"C{index:06d}", "start_ms": start_ms, "end_ms": end_ms,
                "start_time": format_ms(start_ms), "end_time": format_ms(end_ms), "duration_ms": duration_ms,
                "source_line_ids": list(dict.fromkeys(line for unit in group for line in unit.source_line_ids)),
                "source_word_ids": list(dict.fromkeys(word for unit in group for word in unit.source_word_ids)),
                "source_word_ranges": refs, "analysis_unit_ids": [unit.unit_id for unit in group], "text": text,
                "start_boundary_id": left_boundary["boundary_id"] if left_boundary else "B000000",
                "end_boundary_id": right_boundary["boundary_id"] if right_boundary else f"B{len(units):06d}",
                "start_boundary_score": left_boundary["boundary_score"] if left_boundary else 1.0,
                "end_boundary_score": right_boundary["boundary_score"] if right_boundary else 1.0,
                "boundary_reasons": list(dict.fromkeys(code for b in adjacent_boundaries for code in b.get("reason_codes", []))),
                "boundary_uncertainty": {"start": left_boundary["uncertainty_interval_ms"] if left_boundary else {"start_ms": 0, "end_ms": 0},
                                         "end": right_boundary["uncertainty_interval_ms"] if right_boundary else {"start_ms": duration, "end_ms": duration}},
                "needs_review": needs_review or any(b.get("needs_review") for b in adjacent_boundaries),
                "review_reasons": (["short_segment"] if needs_review else []) + (["uncertain_boundary"] if any(b.get("needs_review") for b in adjacent_boundaries) else []),
                "context_before": _context_records(units[max(0, start_i-self.config["include_context_units"]):start_i]),
                "context_after": _context_records(units[end_i:min(len(units), end_i+self.config["include_context_units"])]),
            })
        return result


def _semantic_change(left: list[float], right: list[float]) -> float:
    dot = sum(a*b for a, b in zip(left, right, strict=True))
    denom = math.sqrt(sum(a*a for a in left) * sum(b*b for b in right))
    similarity = max(-1.0, min(1.0, dot/denom)) if denom else 0.0
    return max(0.0, min(1.0, 1.0-similarity))


def _boundary_time(previous: AnalysisUnit, following: AnalysisUnit) -> int:
    low, high = sorted((previous.end_ms, following.start_ms))
    return low if low == high else (low + high) // 2


def _reason_codes(signals: dict[str, float | None], cues: list[dict[str, str]], accepted: bool) -> list[str]:
    reasons = [f"{name}_change" for name, value in signals.items() if value is not None and value >= .4]
    if cues:
        reasons.append("transition_phrase")
    if not accepted:
        reasons.append("candidate_rejected")
    return reasons or (["no_strong_signal"] if accepted else ["weak_change"])


def _merge_source_refs(units: list[AnalysisUnit]) -> list[dict[str, Any]]:
    refs: dict[str, dict[str, Any]] = {}
    for unit in units:
        for source in unit.source_refs:
            target = refs.setdefault(source["line_id"], {"line_id": source["line_id"], "word_ids": [], "word_indexes": []})
            target["word_ids"].extend(source["word_ids"])
            target["word_indexes"].extend(source["word_indexes"])
    return list(refs.values())


def _join_owned_text(units: list[AnalysisUnit]) -> str:
    from .text import _join_text
    return _join_text([unit.text for unit in units])


def _context_records(units: list[AnalysisUnit]) -> list[dict[str, Any]]:
    return [{"unit_id": unit.unit_id, "source_line_ids": unit.source_line_ids,
             "start_ms": unit.start_ms, "end_ms": unit.end_ms, "text": unit.text,
             "ownership": "context"} for unit in units]


def _unobserved_intervals(transcript: dict[str, Any], duration: int, review_threshold: int) -> list[dict[str, Any]]:
    spans = []
    for segment in transcript.get("segments", []):
        start, end = segment.get("start_ms"), segment.get("end_ms")
        if isinstance(start, int) and isinstance(end, int) and end > start:
            spans.append((max(0, start), min(duration, end)))
    spans.sort()
    covered_until = 0
    gaps = []
    for start, end in spans:
        if start > covered_until:
            gaps.append((covered_until, start))
        covered_until = max(covered_until, end)
    if covered_until < duration:
        gaps.append((covered_until, duration))
    return [{"start_ms": start, "end_ms": end, "duration_ms": end-start,
             "start_time": format_ms(start), "end_time": format_ms(end),
             "evidence": "uncovered_by_transcript_timestamps", "acoustic_silence_confirmed": False,
             "needs_review": end-start >= review_threshold}
            for start, end in gaps if end > start]


def _safe_config(config: dict[str, Any]) -> dict[str, Any]:
    return {key: (str(value) if isinstance(value, Path) else value)
            for key, value in config.items() if "key" not in key.casefold() and "token" not in key.casefold()}
