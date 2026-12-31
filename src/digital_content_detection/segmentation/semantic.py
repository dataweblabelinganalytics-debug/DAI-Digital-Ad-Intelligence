from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from .exceptions import SemanticModelError


class SemanticEncoder:
    """Lazy CPU sentence encoder with content-addressed local embedding cache."""

    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.model = None
        self.initialization_ms: int | None = None
        self.encode_ms = 0
        self.resolved_revision: str | None = None

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        self._load()
        cache_dir = Path(self.config["embedding_cache_directory"])
        cache_enabled = bool(self.config.get("cache", True))
        keys = [self._key(text) for text in texts]
        rows: dict[str, list[float]] = {}
        missing: list[tuple[str, str]] = []
        if cache_enabled:
            for key in dict.fromkeys(keys):
                path = cache_dir / f"{key}.json"
                if path.is_file():
                    try:
                        payload = json.loads(path.read_text(encoding="utf-8"))
                        if payload.get("fingerprint") == key and isinstance(payload.get("embedding"), list):
                            rows[key] = payload["embedding"]
                            continue
                    except (OSError, ValueError):
                        pass
                missing.append((key, texts[keys.index(key)]))
        else:
            missing = list(dict.fromkeys(zip(keys, texts)))
        if missing:
            try:
                started = time.perf_counter()
                encoded = self.model.encode([text for _, text in missing], batch_size=self.config["batch_size"],
                                            show_progress_bar=False, convert_to_numpy=True, normalize_embeddings=True)
                self.encode_ms += round((time.perf_counter() - started) * 1000)
                for (key, _), vector in zip(missing, encoded, strict=True):
                    values = [float(x) for x in vector.tolist()]
                    rows[key] = values
                    if cache_enabled:
                        cache_dir.mkdir(parents=True, exist_ok=True)
                        path = cache_dir / f"{key}.json"
                        tmp = path.with_suffix(".tmp")
                        tmp.write_text(json.dumps({"fingerprint": key, "embedding": values}), encoding="utf-8")
                        tmp.replace(path)
            except Exception as error:
                raise SemanticModelError("EMBEDDING_FAILED", f"Local semantic embedding failed: {type(error).__name__}: {error}") from error
        return [rows[key] for key in keys]

    def _key(self, text: str) -> str:
        payload = {"model": self.config["model"], "revision": self.config.get("model_revision") or self.resolved_revision,
                   "backend": self.config["backend"], "text": text}
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

    def _load(self) -> None:
        if self.model is not None:
            return
        try:
            cache_directory = Path(self.config["model_cache_directory"]).resolve()
            cache_directory.mkdir(parents=True, exist_ok=True)
            # Optimum's ONNX loader uses huggingface_hub directly; keep its cache
            # aligned with SentenceTransformer's cache_folder for offline reuse.
            os.environ.setdefault("HF_HUB_CACHE", str(cache_directory))
            os.environ.setdefault("OMP_NUM_THREADS", str(self.config["cpu_threads"]))
            os.environ.setdefault("MKL_NUM_THREADS", str(self.config["cpu_threads"]))
            import torch
            torch.set_num_threads(int(self.config["cpu_threads"]))
            from sentence_transformers import SentenceTransformer
        except Exception as error:
            raise SemanticModelError("SEMANTIC_DEPENDENCY_MISSING", "Install the optional semantic engine: python -m pip install -e '.[segmentation-semantic]'") from error
        try:
            started = time.perf_counter()
            self.model = SentenceTransformer(
                self.config["model"], backend=self.config["backend"], device="cpu",
                cache_folder=str(self.config["model_cache_directory"]),
                revision=self.config.get("model_revision"), local_files_only=self.config.get("local_files_only", False))
            self.initialization_ms = round((time.perf_counter() - started) * 1000)
            self.resolved_revision = _resolve_snapshot(self.config["model_cache_directory"], self.config["model"])
        except Exception as error:
            self.model = None
            raise SemanticModelError("SEMANTIC_MODEL_INITIALIZATION_FAILED", f"Could not load {self.config['model']} using backend {self.config['backend']}: {type(error).__name__}: {error}") from error


def _resolve_snapshot(cache_root: str | Path, model_id: str) -> str | None:
    repo_dir = "models--" + model_id.replace("/", "--")
    snapshots = Path(cache_root) / repo_dir / "snapshots"
    if snapshots.is_dir():
        commits = sorted(p.name for p in snapshots.iterdir() if p.is_dir())
        return commits[-1] if commits else None
    return None
