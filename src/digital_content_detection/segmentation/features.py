from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import yaml


WORD_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)


def lexical_similarity(left: str, right: str) -> float:
    """Cosine over Unicode word/character n-gram counters; no model download required."""
    a = _lexical_vector(left)
    b = _lexical_vector(right)
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    dot = sum(a[k] * b[k] for k in common)
    denom = math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))
    return max(0.0, min(1.0, dot / denom)) if denom else 0.0


def lexical_change(left: str, right: str) -> float:
    return 1.0 - lexical_similarity(left, right)


def _lexical_vector(text: str) -> Counter[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    words = WORD_RE.findall(text)
    vector: Counter[str] = Counter()
    for token in words:
        vector[f"w:{token}"] += 1
    for n in (2, 3):
        vector.update(f"g{n}:" + " ".join(words[i:i+n]) for i in range(max(0, len(words) - n + 1)))
    # Character n-grams provide a language-neutral signal for Hindi, romanized Hindi and code switching.
    compact = " ".join(words)
    padded = f"  {compact}  "
    for n in (3, 4):
        if len(padded) >= n:
            vector.update(f"c{n}:{padded[i:i+n]}" for i in range(len(padded) - n + 1))
    return vector


def load_transition_phrases(path: Path) -> tuple[str, list[dict[str, str]]]:
    if not path.is_file():
        raise ValueError(f"Transition phrase dictionary not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = data.get("phrases") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ValueError("Transition phrase dictionary must contain a phrases array")
    normalized = []
    for i, row in enumerate(entries):
        if not isinstance(row, dict) or not isinstance(row.get("text"), str) or not row["text"].strip():
            raise ValueError(f"Invalid transition phrase row {i}")
        normalized.append({"text": normalize_phrase(row["text"]), "original_text": row["text"].strip(),
                           "language": str(row.get("language", "und")), "kind": str(row.get("kind", "transition"))})
    return str(data.get("version", "0")), normalized


def find_transition_cues(left_text: str, right_text: str,
                         phrases: list[dict[str, str]]) -> list[dict[str, str]]:
    # Include limited context on both sides so a phrase split across adjacent units can match.
    joined = normalize_phrase(f"{left_text} {right_text}")
    matches = []
    for phrase in phrases:
        value = phrase["text"]
        if _contains_phrase(joined, value):
            matches.append({"phrase": phrase["original_text"], "language": phrase["language"], "kind": phrase["kind"]})
    return matches


def normalize_phrase(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def _contains_phrase(text: str, phrase: str) -> bool:
    return f" {phrase} " in f" {text} "


def gap_change(gap_ms: int, threshold_ms: int) -> float:
    if gap_ms <= 0:
        return 0.0
    if threshold_ms <= 0:
        return 1.0
    return min(1.0, gap_ms / threshold_ms)


def score_signals(signals: dict[str, float | None], weights: dict[str, float]) -> float:
    available = [(weights.get(name, 0.0), value) for name, value in signals.items()
                 if value is not None and weights.get(name, 0.0) > 0]
    denominator = sum(weight for weight, _ in available)
    if not denominator:
        return 0.0
    return max(0.0, min(1.0, sum(weight * float(value) for weight, value in available) / denominator))

