from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def evaluate_boundaries(predicted: list[int], reference: list[int], *, duration_ms: int,
                        tolerances_ms: list[int], bin_ms: int = 1000) -> dict[str, Any]:
    predicted = sorted(int(x) for x in predicted if 0 < int(x) < duration_ms)
    reference = sorted(int(x) for x in reference if 0 < int(x) < duration_ms)
    scores = {}
    for tolerance in tolerances_ms:
        pairs = _match_one_to_one(predicted, reference, tolerance)
        tp = len(pairs)
        fp, fn = len(predicted)-tp, len(reference)-tp
        precision = tp/(tp+fp) if tp+fp else (1.0 if not reference else 0.0)
        recall = tp/(tp+fn) if tp+fn else (1.0 if not predicted else 0.0)
        f1 = 2*precision*recall/(precision+recall) if precision+recall else 0.0
        errors = [abs(predicted[i]-reference[j]) for i,j in pairs]
        scores[str(tolerance)] = {"tolerance_ms": tolerance, "true_positive": tp,
                                 "false_splits": fp, "missed_boundaries": fn,
                                 "precision": precision, "recall": recall, "f1": f1,
                                 "mean_absolute_deviation_ms": sum(errors)/len(errors) if errors else None,
                                 "matches": [{"predicted_ms": predicted[i], "reference_ms": reference[j],
                                              "absolute_error_ms": abs(predicted[i]-reference[j])} for i,j in pairs]}
    pk, windowdiff = _pk_windowdiff(predicted, reference, duration_ms, bin_ms)
    return {"duration_ms": duration_ms, "predicted_boundaries_ms": predicted,
            "reference_boundaries_ms": reference, "tolerance_metrics": scores,
            "pk": pk, "windowdiff": windowdiff, "bin_ms": bin_ms}


def load_ground_truth(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("boundaries_ms"), list):
        raise ValueError("Ground truth JSON requires video_id, duration_ms and boundaries_ms")
    if not isinstance(data.get("duration_ms"), int) or data["duration_ms"] <= 0:
        raise ValueError("Ground truth duration_ms must be a positive integer")
    if any(not isinstance(value, int) or value <= 0 or value >= data["duration_ms"] for value in data["boundaries_ms"]):
        raise ValueError("Reference boundaries must be integer milliseconds inside the media duration")
    if data.get("schema_version") not in {None, "1.0"}:
        raise ValueError("Unsupported ground truth schema_version")
    return data


def prediction_boundaries(path: Path) -> tuple[list[int], int]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("segments"), list):
        raise ValueError("Prediction JSON must be a logical_segments.json object")
    duration = data.get("video_duration_ms")
    if not isinstance(duration, int) or duration <= 0:
        raise ValueError("Prediction is missing a valid video_duration_ms")
    return sorted({int(row["start_ms"]) for row in data["segments"] if 0 < int(row["start_ms"]) < duration}), duration


def _match_one_to_one(predicted: list[int], reference: list[int], tolerance: int) -> list[tuple[int,int]]:
    # Dynamic programming maximizes match count first, then minimizes total deviation.
    rows, cols = len(predicted), len(reference)
    dp: list[list[tuple[int, int, list[tuple[int,int]]]]] = [[(0, 0, []) for _ in range(cols+1)] for _ in range(rows+1)]
    for i in range(1, rows+1):
        for j in range(1, cols+1):
            choices = [dp[i-1][j], dp[i][j-1]]
            error = abs(predicted[i-1]-reference[j-1])
            if error <= tolerance:
                count, cost, pairs = dp[i-1][j-1]
                choices.append((count+1, cost+error, pairs+[(i-1,j-1)]))
            dp[i][j] = sorted(choices, key=lambda x: (-x[0], x[1]))[0]
    return dp[rows][cols][2]


def _pk_windowdiff(predicted: list[int], reference: list[int], duration_ms: int,
                   bin_ms: int) -> tuple[float | None, float | None]:
    sample_count = max(1, (duration_ms + bin_ms - 1)//bin_ms)
    average_segment_ms = duration_ms/(len(reference)+1) if reference else duration_ms
    k = max(1, round((average_segment_ms/2)/bin_ms))
    if sample_count <= k:
        return None, None
    pk_values, wd_values = [], []
    for i in range(sample_count-k):
        t1 = i*bin_ms
        t2 = min(duration_ms-1, (i+k)*bin_ms)
        ref_same = _count_before(reference, t1) == _count_before(reference, t2)
        pred_same = _count_before(predicted, t1) == _count_before(predicted, t2)
        pk_values.append(float(ref_same != pred_same))
        ref_count = _count_in(reference, t1, t2)
        pred_count = _count_in(predicted, t1, t2)
        wd_values.append(float(ref_count != pred_count))
    return (sum(pk_values)/len(pk_values) if pk_values else None,
            sum(wd_values)/len(wd_values) if wd_values else None)


def _count_before(boundaries: list[int], timestamp: int) -> int:
    return sum(value <= timestamp for value in boundaries)


def _count_in(boundaries: list[int], left: int, right: int) -> int:
    return sum(left < value <= right for value in boundaries)
