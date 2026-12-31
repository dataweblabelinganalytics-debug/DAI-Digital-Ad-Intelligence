from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pytest

from digital_content_detection.logging_utils import JsonlLogger
from digital_content_detection.segmentation.benchmark import evaluate_boundaries, load_ground_truth
from digital_content_detection.segmentation.configuration import SegmentationConfigurationError, validate_segmentation_config
from digital_content_detection.segmentation.engine import SegmentationEngine, transcript_hash
from digital_content_detection.segmentation.exceptions import IncompatibleTranscriptError, SemanticModelError
from digital_content_detection.segmentation.features import find_transition_cues, lexical_change, score_signals
from digital_content_detection.segmentation.manager import SegmentationManager, segmentation_fingerprint
from digital_content_detection.segmentation.semantic import SemanticEncoder
from digital_content_detection.segmentation.text import build_analysis_units, normalize_for_analysis


ROOT = Path(__file__).resolve().parents[1]


def seg_config(strategy="hybrid"):
    return {"enabled": True, "strategy": strategy, "sensitivity": "balanced",
            "model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "model_revision": None,
            "backend": "onnx", "device": "cpu", "cpu_threads": 2, "batch_size": 8,
            "model_cache_directory": ROOT / "work/models/segmentation",
            "embedding_cache_directory": ROOT / "work/cache/segmentation_embeddings",
            "local_files_only": True, "target_unit_seconds": 2, "max_unit_seconds": 4,
            "left_context_units": 2, "right_context_units": 2, "include_context_units": 1,
            "normalize_unicode": "NFC", "strip_punctuation": False,
            "punctuation_handling": "preserve", "speech_gap_threshold_seconds": 2,
            "short_segment_review_seconds": 3,
            "weights": {"semantic": .50, "lexical": .15, "transition": .25, "gap": .10},
            "thresholds": {"conservative": .68, "balanced": .54, "sensitive": .42},
            "strong_transition_threshold": .80, "contextual_support_threshold": .30,
            "auto_fallback": False, "cache": True, "resume": True, "force_reprocess": False,
            "max_concurrent_videos": 1,
            "transition_phrases_file": ROOT / "config/transition_phrases.yaml"}


def transcript(texts, *, duration_ms=None, provider="test", word_timing=False, mapping=True):
    rows = []
    for index, text in enumerate(texts):
        start = index * 2000
        row = {"segment_id": f"L{index+1:06d}", "start_ms": start, "end_ms": start+2000,
               "start_time": f"00:00:{start/1000:06.3f}", "end_time": f"00:00:{(start+2000)/1000:06.3f}",
               "text": text, "language": "en", "speaker_id": None, "words": []}
        if word_timing:
            tokens = text.split()
            size = 2000 // max(1, len(tokens))
            row["words"] = [{"word_id": f"W{index+1:02d}{j+1:03d}", "text": token,
                             "start_ms": start+j*size, "end_ms": start+(j+1)*size}
                            for j, token in enumerate(tokens)]
        rows.append(row)
    duration_ms = duration_ms or max(2000, len(rows)*2000)
    return {"schema_version": "1.0", "video_id": "synthetic-video", "source_filename": "synthetic.mp4",
            "source_sha256": "a"*64, "video_duration_ms": duration_ms, "provider": provider, "model": "mock",
            "actual_model": "mock", "detected_language": "en",
            "audio_timeline_mapping": "WAV time 0 is video timeline start" if mapping else None,
            "audio_stream": {"timeline_mapping": "WAV time 0 is video timeline start" if mapping else None},
            "segments": rows, "warnings": []}


class StubEncoder:
    initialization_ms = 0
    resolved_revision = "stub-revision"

    def __init__(self, similarities):
        self.similarities = list(similarities)
        self.calls = []
        self.encode_ms = 1

    def encode(self, texts):
        self.calls.append(list(texts))
        result = []
        for i, _ in enumerate(texts):
            if i % 2 == 0:
                result.append([1.0, 0.0])
            else:
                sim = self.similarities[i//2]
                result.append([sim, math.sqrt(max(0.0, 1.0-sim*sim))])
        return result


def phrases():
    from digital_content_detection.segmentation.features import load_transition_phrases
    return load_transition_phrases(ROOT / "config/transition_phrases.yaml")


def test_unicode_normalization_preserves_original_transcript():
    raw = "ＡＩ   और  Hinglish,   ब्रेक!"
    digest = hashlib.sha256(raw.encode()).hexdigest()
    normalized = normalize_for_analysis(raw, form="NFKC", strip_punctuation=True)
    assert normalized == "ai और hinglish ब्रेक"
    assert hashlib.sha256(raw.encode()).hexdigest() == digest


def test_analysis_units_use_word_timestamps_stable_ids_and_exact_ownership():
    source = transcript(["Alpha one. Beta two."], word_timing=True)
    source["segments"][0]["words"] = [
        {"word_id": f"W{i:06d}", "text": word, "start_ms": i*500, "end_ms": (i+1)*500}
        for i, word in enumerate(["Alpha", "one.", "Beta", "two."])]
    cfg = seg_config("lexical") | {"target_unit_seconds": 1, "max_unit_seconds": 2}
    units, _ = build_analysis_units(source, cfg)
    assert [u.unit_id for u in units] == ["U000001", "U000002"]
    assert units[0].source_word_ids == ["W000000", "W000001"]
    assert units[1].source_word_ids == ["W000002", "W000003"]
    assert units[0].source_line_ids == units[1].source_line_ids == ["L000001"]
    assert units[0].text == "Alpha one."


def test_long_segment_without_words_is_never_split_using_guessed_times():
    source = transcript(["A long segment about weather and rain."], duration_ms=60_000)
    source["segments"][0]["end_ms"] = 60_000
    source["segments"][0]["end_time"] = "00:01:00.000"
    units, warnings = build_analysis_units(source, seg_config("lexical"))
    assert len(units) == 1 and (units[0].start_ms, units[0].end_ms) == (0, 60_000)
    assert "could not be subdivided" in warnings[0]


@pytest.mark.parametrize("data,code", [
    ({"video_duration_ms": 1000, "segments": [{"start_ms": 0, "end_ms": 100, "text": "x"}]}, "MISSING_LINE_ID"),
    ({"video_duration_ms": 1000, "segments": [{"segment_id": "L1", "start_ms": 900, "end_ms": 1200, "text": "x"}]}, "INVALID_SEGMENT_TIME"),
    ({"video_duration_ms": 1000, "segments": [{"segment_id": "L1", "start_ms": 0, "end_ms": 100, "text": "x", "words": [{"text": "x", "start_ms": 200, "end_ms": 150}]}]}, "INVALID_WORD_TIME"),
    ({"video_duration_ms": 1000}, "MISSING_SEGMENTS"),
])
def test_invalid_or_unreliable_timestamp_input_fails_without_fabrication(data, code):
    with pytest.raises(IncompatibleTranscriptError) as exc:
        build_analysis_units(data, seg_config("lexical"))
    assert exc.value.code == code


def test_segment_level_timestamps_and_missing_optional_speaker_confidence_are_supported():
    source = transcript(["Topic continues.", "It still continues."], provider="deepgram")
    for row in source["segments"]:
        row.pop("words")
        row.pop("speaker_id")
    units, warnings = build_analysis_units(source, seg_config("lexical"))
    assert len(units) == 2
    assert units[0].speaker_ids == [] and not warnings


def test_lexical_strategy_runs_without_embeddings():
    source = transcript(["The weather forecast shows rain today.", "The weather report expects more rain.",
                         "Use promo code now to buy a new blender."])
    version, rows = phrases()
    result = SegmentationEngine(seg_config("lexical")).run(source, version, rows)
    assert result["status"] == "completed"
    assert result["metrics"]["analysis_unit_count"] == 3
    assert result["metrics"]["candidate_count"] == 4
    assert result["metrics"]["logical_segment_count"] >= 1


def test_semantic_context_keeps_same_topic_despite_speaker_and_language_change():
    source = transcript(["The weather today is cloudy.", "Aaj mausam mein badal hain.", "The forecast still expects rain."])
    for index, speaker in enumerate(["speaker_1", "speaker_2", "speaker_1"]):
        source["segments"][index]["speaker_id"] = speaker
    version, rows = phrases()
    encoder = StubEncoder([.98, .98])
    result = SegmentationEngine(seg_config("hybrid"), encoder=encoder).run(source, version, rows)
    assert result["metrics"]["accepted_boundary_count"] == 0
    assert all(c["speaker_change"] for c in result["_boundary_candidates"][1:-1])
    assert encoder.calls


def test_unrelated_topics_make_explainable_local_peak_candidates():
    source = transcript(["The weather forecast covers rain.", "Clouds are moving across the city.",
                         "This laptop uses a fast processor.", "The battery lasts through the day."])
    version, rows = phrases()
    result = SegmentationEngine(seg_config("semantic"), encoder=StubEncoder([.96, .10, .95])).run(source, version, rows)
    interior = result["_boundary_candidates"][1:-1]
    assert interior[1]["accepted"] is True
    assert "semantic_change" in interior[1]["reason_codes"]
    assert result["metrics"]["logical_segment_count"] == 2


def test_smoothing_preserves_an_isolated_strong_semantic_topic_change():
    source = transcript(["Weather forecasts predict rain.", "Clouds are gathering today.",
                         "A laptop uses a fast processor.", "Its battery lasts all day."])
    result = SegmentationEngine(seg_config("semantic"), encoder=StubEncoder([1.0, .30, 1.0])).run(source, *phrases())
    center = result["_boundary_candidates"][2]
    assert center["boundary_score"] == pytest.approx(.70)
    assert center["smoothed_score"] >= .54
    assert center["accepted"] is True


def test_transition_phrase_alone_does_not_force_boundary():
    source = transcript(["We sometimes say buy now in the discussion.", "This sentence repeats buy now exactly."])
    version, rows = phrases()
    result = SegmentationEngine(seg_config("hybrid"), encoder=StubEncoder([1.0])).run(source, version, rows)
    boundary = result["_boundary_candidates"][1]
    assert boundary["transition_cues"] == [] or boundary["accepted"] is False


def test_transition_phrase_supported_by_context_can_preserve_short_ad_interval():
    source = transcript(["The weather forecast says rain.", "This video is sponsored by Bright Light. Use promo code SKY now.",
                         "Now back to our discussion about the weather."])
    version, rows = phrases()
    cfg = seg_config("hybrid") | {"sensitivity": "sensitive", "thresholds": {"conservative": .68, "balanced": .54, "sensitive": .25}}
    result = SegmentationEngine(cfg, encoder=StubEncoder([.10, .10])).run(source, version, rows)
    candidates = result["_boundary_candidates"][1:-1]
    assert all(candidate["accepted"] for candidate in candidates)
    assert any(item["kind"] == "sponsor_transition" for item in candidates[0]["transition_cues"])
    assert any(item["kind"] == "return_transition" for item in candidates[1]["transition_cues"])
    assert len(result["segments"]) == 3
    assert "Commercial" not in json.dumps(result)


def test_quoted_promo_phrase_is_only_diagnostic_when_context_does_not_change():
    source = transcript(["The phrase shop now appears in the manual.", "We are still discussing why the phrase shop now is quoted."])
    version, rows = phrases()
    result = SegmentationEngine(seg_config("hybrid"), encoder=StubEncoder([.99])).run(source, version, rows)
    boundary = result["_boundary_candidates"][1]
    assert boundary["transition_cues"]
    assert boundary["accepted"] is False


def test_gap_is_transcript_gap_not_confirmed_silence_and_preserved_unobserved():
    source = transcript(["Beginning speech.", "Speech resumes after a gap."], duration_ms=12_000)
    source["segments"][0]["end_ms"] = 1000
    source["segments"][1]["start_ms"] = 8000
    source["segments"][1]["end_ms"] = 9500
    source["segments"][1]["start_time"] = "00:00:08.000"
    result = SegmentationEngine(seg_config("lexical")).run(source, *phrases())
    gap = result["_boundary_candidates"][1]
    assert gap["transcript_gap_ms"] == 7000
    assert any(not item["acoustic_silence_confirmed"] and item["duration_ms"] >= 7000 for item in result["unobserved_intervals"])


def test_no_speech_video_outputs_no_segments_and_full_unobserved_interval():
    source = transcript([], duration_ms=5000)
    result = SegmentationEngine(seg_config("hybrid")).run(source, *phrases())
    assert result["status"] == "no_speech" and result["segments"] == []
    assert result["unobserved_intervals"][0]["duration_ms"] == 5000
    assert result["metrics"]["logical_segment_count"] == 0


def test_context_is_separate_from_owned_words_and_original_text_is_unchanged():
    source = transcript(["A topic begins here.", "A sponsor message enters.", "The same topic resumes."])
    before = transcript_hash(source)
    result = SegmentationEngine(seg_config("lexical")).run(source, *phrases())
    assert transcript_hash(source) == before
    segment = result["segments"][1] if len(result["segments"]) > 1 else result["segments"][0]
    assert all(record["ownership"] == "context" for record in segment["context_before"] + segment["context_after"])


def test_short_segments_are_preserved_and_marked_for_review():
    source = transcript(["Tiny statement.", "And a second tiny statement."], duration_ms=4000)
    cfg = seg_config("lexical") | {"target_unit_seconds": 1, "max_unit_seconds": 2,
                                     "short_segment_review_seconds": 3,
                                     "thresholds": {"conservative": 0, "balanced": 0, "sensitive": 0}}
    result = SegmentationEngine(cfg).run(source, *phrases())
    assert result["segments"]
    assert all(segment["duration_ms"] < 3000 for segment in result["segments"])


def test_boundary_signal_weights_renormalize_when_features_are_missing():
    assert score_signals({"semantic": None, "lexical": .8, "transition": None, "gap": .2},
                         {"semantic": .5, "lexical": .15, "transition": .25, "gap": .1}) == pytest.approx(.56)


def test_sensitivity_profiles_apply_configured_thresholds():
    source = transcript(["The weather forecast shows rain.", "An unrelated computer announcement begins."])
    version, rows = phrases()
    outputs = []
    for sensitivity in ("conservative", "balanced", "sensitive"):
        cfg = seg_config("semantic") | {"sensitivity": sensitivity}
        outputs.append(SegmentationEngine(cfg, encoder=StubEncoder([.35])).run(source, version, rows)["_boundary_candidates"][1]["accepted"])
    assert outputs == [False, False, True]


def test_unavailable_timeline_mapping_marks_output_for_review():
    source = transcript(["A topic sentence.", "Another related sentence."], mapping=False)
    result = SegmentationEngine(seg_config("lexical")).run(source, *phrases())
    assert any("timeline mapping is unspecified" in w for w in result["warnings"])
    assert all(segment["needs_review"] for segment in result["segments"])


def test_config_rejects_unknown_strategy_and_non_cpu_device():
    cfg = seg_config("bad")
    with pytest.raises(SegmentationConfigurationError):
        validate_segmentation_config(cfg)
    with pytest.raises(SegmentationConfigurationError):
        validate_segmentation_config(seg_config("lexical") | {"device": "cuda"})


def test_segment_only_long_content_preserves_full_timeline_without_forced_split():
    source = transcript(["Long tutorial about one subject."], duration_ms=120_000)
    source["segments"][0]["end_ms"] = 120_000
    result = SegmentationEngine(seg_config("lexical")).run(source, *phrases())
    assert len(result["segments"]) == 1
    assert result["segments"][0]["start_ms"] == 0 and result["segments"][0]["end_ms"] == 120_000
    assert any("could not be subdivided" in warning for warning in result["warnings"])


def test_unobserved_leading_trailing_and_internal_intervals_are_not_filled():
    source = transcript(["Middle words only."], duration_ms=10_000)
    source["segments"][0]["start_ms"] = 2500
    source["segments"][0]["end_ms"] = 5000
    result = SegmentationEngine(seg_config("lexical")).run(source, *phrases())
    assert [(gap["start_ms"], gap["end_ms"]) for gap in result["unobserved_intervals"]] == [(0,2500),(5000,10000)]
    assert result["segments"][0]["start_ms"] == 0 and result["segments"][0]["end_ms"] == 10000


def test_cache_identity_changes_with_transcript_strategy_threshold_and_phrase_dictionary(tmp_path):
    source = transcript(["One topic.", "Second topic."])
    cfg = seg_config("lexical")
    base = segmentation_fingerprint(source, cfg, "1", "a")
    assert base != segmentation_fingerprint(source, cfg | {"sensitivity": "sensitive"}, "1", "a")
    assert base != segmentation_fingerprint(source, cfg | {"strategy": "semantic"}, "1", "a")
    assert base != segmentation_fingerprint(source, cfg, "1", "b")
    changed = transcript(["Edited transcript.", "Second topic."])
    assert base != segmentation_fingerprint(changed, cfg, "1", "a")


def test_manager_writes_json_jsonl_txt_feature_and_candidate_outputs_then_reuses_cache(tmp_path):
    source = transcript(["The weather is cold.", "Snow is expected tonight.", "This is a recipe tutorial."])
    work = tmp_path / "work" / source["video_id"] / "transcription" / "fp"
    work.mkdir(parents=True)
    transcript_path = work / "transcript.json"
    transcript_path.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
    cfg = seg_config("lexical") | {"transition_phrases_file": ROOT / "config/transition_phrases.yaml"}
    manager = SegmentationManager(work_dir=tmp_path / "work", output_dir=tmp_path / "out",
                                  log=JsonlLogger(tmp_path / "logs.jsonl", "test"), config=cfg)
    result = manager.process(transcript_path)
    assert result["status"] == "completed"
    out = Path(result["output_dir"])
    for filename in ("logical_segments.json", "logical_segments.jsonl", "logical_segments.txt",
                     "boundary_candidates.jsonl", "segmentation_metadata.json", "features.jsonl", "analysis_units.jsonl"):
        assert (out / filename).is_file()
    public = json.loads((out / "logical_segments.json").read_text(encoding="utf-8"))
    assert "commercial" not in json.dumps(public).casefold()
    assert len((out / "logical_segments.jsonl").read_text(encoding="utf-8").splitlines()) == len(public["segments"])
    second = manager.process(transcript_path)
    assert second["status"] == "cached" and second["cache"] == "hit"


def test_auto_fallback_is_used_only_when_explicitly_enabled(monkeypatch, tmp_path):
    import digital_content_detection.segmentation.manager as module
    class BrokenEncoder:
        initialization_ms = None
        encode_ms = 0
        resolved_revision = None
        def __init__(self, config):
            pass
        def encode(self, texts):
            raise SemanticModelError("EMBEDDING_FAILED", "synthetic model failure")
    monkeypatch.setattr(module, "SemanticEncoder", BrokenEncoder)
    source = transcript(["First discussion unit.", "A different product tutorial."])
    path = tmp_path / "work" / "synthetic-video" / "transcription" / "fp" / "transcript.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(source), encoding="utf-8")
    cfg = seg_config("hybrid") | {"auto_fallback": True}
    manager = SegmentationManager(work_dir=tmp_path / "work", output_dir=tmp_path / "out",
                                  log=JsonlLogger(tmp_path / "logs.jsonl", "test"), config=cfg)
    result = manager.process(path)
    data = json.loads((Path(result["output_dir"]) / "logical_segments.json").read_text(encoding="utf-8"))
    assert data["fallback_used"] is True and data["requested_strategy"] == "hybrid"
    assert data["segmentation_strategy"] == "lexical"
    assert any("explicitly configured lexical fallback" in warning for warning in data["warnings"])


def test_disabled_fallback_preserves_semantic_failure(monkeypatch, tmp_path):
    import digital_content_detection.segmentation.manager as module
    class BrokenEncoder:
        initialization_ms = None
        encode_ms = 0
        resolved_revision = None
        def __init__(self, config):
            pass
        def encode(self, texts):
            raise SemanticModelError("EMBEDDING_FAILED", "synthetic model failure")
    monkeypatch.setattr(module, "SemanticEncoder", BrokenEncoder)
    source = transcript(["First discussion unit.", "Second different unit."])
    path = tmp_path / "work" / "synthetic-video" / "transcription" / "fp" / "transcript.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(source), encoding="utf-8")
    manager = SegmentationManager(work_dir=tmp_path / "work", output_dir=tmp_path / "out",
                                  log=JsonlLogger(tmp_path / "logs.jsonl", "test"), config=seg_config("hybrid"))
    result = manager.process(path)
    assert result["status"] == "failed" and result["error_code"] == "EMBEDDING_FAILED"


def test_onnx_loader_uses_the_configured_hub_cache(monkeypatch, tmp_path):
    import os
    import sys
    from types import SimpleNamespace
    captured = {}
    monkeypatch.delenv("HF_HUB_CACHE", raising=False)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(set_num_threads=lambda count: None))
    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(
        SentenceTransformer=lambda *args, **kwargs: captured.update(args=args, kwargs=kwargs) or object()))
    cfg = seg_config("semantic") | {"model_cache_directory": tmp_path / "models"}
    encoder = SemanticEncoder(cfg)
    encoder._load()
    assert Path(os.environ["HF_HUB_CACHE"]) == (tmp_path / "models").resolve()
    assert captured["kwargs"]["cache_folder"] == str((tmp_path / "models").resolve())


def test_force_manager_writes_preserved_new_version(tmp_path):
    source = transcript(["Single segment."])
    path = tmp_path / "work" / "synthetic-video" / "transcription" / "fp" / "transcript.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(source), encoding="utf-8")
    manager = SegmentationManager(work_dir=tmp_path / "work", output_dir=tmp_path / "out",
                                  log=JsonlLogger(tmp_path / "logs.jsonl", "test"), config=seg_config("lexical"))
    first = manager.process(path)
    forced = manager.process(path, force=True)
    assert first["output_dir"] != forced["output_dir"]
    assert Path(first["output_dir"]).is_dir() and Path(forced["output_dir"]).is_dir()


def test_benchmark_one_to_one_matching_metrics_and_pk_windowdiff(tmp_path):
    truth_path = tmp_path / "annotation.json"
    truth_path.write_text(json.dumps({"schema_version": "1.0", "video_id": "v", "duration_ms": 30_000,
                                     "boundaries_ms": [10_000,20_000]}), encoding="utf-8")
    truth = load_ground_truth(truth_path)
    metrics = evaluate_boundaries([10_400, 10_600, 19_700], truth["boundaries_ms"], duration_ms=30_000,
                                  tolerances_ms=[500,1000])
    assert metrics["tolerance_metrics"]["500"]["true_positive"] == 2
    assert metrics["tolerance_metrics"]["500"]["false_splits"] == 1
    assert metrics["tolerance_metrics"]["500"]["missed_boundaries"] == 0
    assert metrics["pk"] is not None and metrics["windowdiff"] is not None


def test_benchmark_greedy_matching_does_not_double_match_one_reference():
    metrics = evaluate_boundaries([9900, 10100], [10_000], duration_ms=20_000, tolerances_ms=[500])
    row = metrics["tolerance_metrics"]["500"]
    assert row["true_positive"] == 1 and row["false_splits"] == 1


def test_stable_segment_and_candidate_ids_are_repeatable_without_model():
    source = transcript(["One sentence about weather.", "A different subject begins."])
    first = SegmentationEngine(seg_config("lexical")).run(source, *phrases())
    second = SegmentationEngine(seg_config("lexical")).run(source, *phrases())
    assert [row["content_segment_id"] for row in first["segments"]] == [row["content_segment_id"] for row in second["segments"]]
    assert [row["boundary_id"] for row in first["_boundary_candidates"]] == [row["boundary_id"] for row in second["_boundary_candidates"]]

