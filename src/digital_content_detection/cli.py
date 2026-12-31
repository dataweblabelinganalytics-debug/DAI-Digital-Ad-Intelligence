from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import load_config
from .logging_utils import JsonlLogger, configure_console
from .media import SUPPORTED_EXTENSIONS, discover_files, process_one

FUTURE_COMMANDS = {"classify", "export", "run", "resume"}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dcds", description="Local-first Digital Content Detection System")
    p.add_argument("--config", default="config/settings.yaml", help="YAML configuration file")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Check local Phase 1 runtime and paths")
    ingest = sub.add_parser("ingest", help="Probe local videos and extract mono 16 kHz WAV audio")
    ingest.add_argument("--input", help="Override configured input folder")
    ingest.add_argument("--recursive", action=argparse.BooleanOptionalAction, default=None)
    ingest.add_argument("--manifest", help="Optional JSON manifest containing a files array")
    transcribe = sub.add_parser("transcribe", help="Transcribe Phase 1 extracted audio into timestamped JSON/TXT")
    transcribe.add_argument("--provider", choices=["faster_whisper", "assemblyai", "deepgram", "sarvam", "groq", "openai", "google", "azure"])
    transcribe.add_argument("--model", help="Override the configured provider model")
    transcribe.add_argument("--force", action="store_true", help="Create a new output version and reprocess")
    transcribe.add_argument("--file-id", action="append", help="Limit to one or more ingested video IDs")
    transcribe.add_argument("--list-providers", action="store_true", help="List provider adapters and capabilities")
    segment = sub.add_parser("segment", help="Detect proposed logical content boundaries from existing transcripts")
    segment.add_argument("--strategy", choices=["hybrid", "semantic", "lexical"])
    segment.add_argument("--sensitivity", choices=["conservative", "balanced", "sensitive"])
    segment.add_argument("--force", action="store_true", help="Ignore segmentation cache and save a new version")
    segment.add_argument("--file-id", action="append", help="Limit to one or more video IDs")
    evaluate = sub.add_parser("segment-eval", help="Compare predicted boundaries with a labeled ground-truth JSON")
    evaluate.add_argument("--prediction", required=True, help="Path to logical_segments.json")
    evaluate.add_argument("--reference", required=True, help="Path to a ground-truth annotation JSON")
    evaluate.add_argument("--tolerances-seconds", default="1,2,5")
    sub.add_parser("providers", help="List supported transcription providers and capabilities")
    sub.add_parser("transcription-config", help="Show selected transcription configuration with secrets redacted")
    sub.add_parser("models", help="List Faster-Whisper model identifiers supported by the installed version")
    for command in sorted(FUTURE_COMMANDS):
        sub.add_parser(command, help=f"{command} (implemented in a later phase)")
    return p


def _doctor(config_path: Path) -> int:
    try:
        config = load_config(config_path)
    except Exception as e:
        logging.error("CONFIG_INVALID: %s", e)
        return 2
    checks: list[tuple[str, bool, str]] = []
    for name in ("python", "ffmpeg", "ffprobe"):
        found = sys.executable if name == "python" else shutil.which(name)
        checks.append((name, bool(found), str(found) if found else "not found on PATH"))
    for key in ("input", "output", "work", "logs", "template", "sources"):
        path = config.path(key)
        ok = path.exists() if key in {"template", "sources"} else (path.exists() or path.parent.exists())
        checks.append((f"path:{key}", ok, str(path)))
    for modelkey in ("asr_path", "segmentation_path"):
        path = config.setting("models", modelkey)
        checks.append((f"model:{modelkey}", not path or Path(path).exists(), str(path or "not configured (expected in Phase 1)")))
    db = config.path("database")
    db_status = "not created; database implementation is Phase 5"
    if db.exists():
        try:
            with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
                conn.execute("SELECT 1")
            db_status = "existing SQLite file opens successfully"
        except sqlite3.Error as e:
            db_status = f"existing SQLite file cannot be opened: {e}"
    checks.append(("database", True, f"{db} ({db_status})"))
    try:
        from .transcription.configuration import build_transcription_config, load_environment
        from .transcription.registry import REGISTRY, get_provider
        env = load_environment(config.root)
        selected = build_transcription_config(config, env)
        provider = get_provider(selected["provider"])
        provider.validate(selected, env)
        if selected["provider"] != "faster_whisper" and not selected.get("allow_cloud"):
            checks.append(("cloud_upload_authorization", True, "disabled; enable ALLOW_CLOUD_TRANSCRIPTION to permit audio upload"))
        elif selected["provider"] != "faster_whisper" and not selected.get("allow_paid") and not selected.get("provider_hard_spending_limit_configured"):
            checks.append(("provider_usage_control", False, "configure a provider-side hard spending limit and free_quota_max_minutes, or authorize paid use explicitly"))
        else:
            checks.append(("provider_configuration", True, f"{selected['provider']} / {selected['model']}; cloud calls are never made by doctor"))
        if selected["provider"] == "faster_whisper":
            import ctranslate2
            supported = ctranslate2.get_supported_compute_types(selected.get("device", "cpu"))
            checks.append(("transcription_dependency", True, f"faster-whisper and CTranslate2 available; compute={selected.get('compute_type')} supported={selected.get('compute_type') in supported}"))
            checks.append(("cpu", os.cpu_count() is not None, f"logical processors={os.cpu_count()}"))
            model_cache = Path(selected["model_cache_directory"])
            checks.append(("model_cache", model_cache.exists() or model_cache.parent.exists(), f"{model_cache} (model weights are not downloaded by doctor)"))
            registration = REGISTRY[selected["provider"]]
            if selected["model"] not in provider.available_models() and not selected.get("model_path") and "/" not in selected["model"]:
                checks.append(("model", False, f"unsupported identifier; supported local names: {', '.join(provider.available_models())}"))
            else:
                checks.append(("model", True, f"{selected['model']} supported by installed faster-whisper; weights are not loaded"))
    except Exception as e:
        checks.append(("transcription_configuration", False, f"{getattr(e, 'code', type(e).__name__)}: {e}"))
    checks.append(("external_classification_ai", True, "separate from speech-to-text; disabled until Phase 4"))
    try:
        from .segmentation.configuration import build_segmentation_config
        selected_segment = build_segmentation_config(config)
        checks.append(("segmentation_configuration", True,
                       f"enabled={selected_segment['enabled']} strategy={selected_segment['strategy']} sensitivity={selected_segment['sensitivity']}"))
        if not selected_segment["transition_phrases_file"].is_file():
            checks.append(("transition_phrases", False, f"not found: {selected_segment['transition_phrases_file']}"))
        else:
            checks.append(("transition_phrases", True, str(selected_segment["transition_phrases_file"])))
        model_cache = selected_segment["model_cache_directory"]
        checks.append(("embedding_model_cache", model_cache.exists() or model_cache.parent.exists(),
                       f"{model_cache} (doctor does not download model weights)"))
        if selected_segment["enabled"] and selected_segment["strategy"] in {"semantic", "hybrid"}:
            import importlib.util
            dependency_ok = importlib.util.find_spec("sentence_transformers") is not None
            checks.append(("semantic_dependency", dependency_ok,
                           "available" if dependency_ok else "install with python -m pip install -e '.[segmentation-semantic]'"))
            if selected_segment["backend"] == "onnx":
                onnx_ok = importlib.util.find_spec("onnxruntime") is not None
                checks.append(("onnx_runtime", onnx_ok, "available" if onnx_ok else "install the segmentation-semantic extra"))
    except Exception as error:
        checks.append(("segmentation_configuration", False, f"{getattr(error, 'code', type(error).__name__)}: {error}"))
    for name, ok, detail in checks:
        print(f"{'OK' if ok else 'FAIL'} {name}: {detail}")
    return 0 if all(ok for _, ok, _ in checks) else 1


def _manifest_paths(path: Path, root: Path) -> list[tuple[Path, dict[str, object]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, list):
        raise ValueError("Manifest must be a JSON object with a files array")
    result: list[tuple[Path, dict[str, object]]] = []
    for item in files:
        raw = item.get("path") if isinstance(item, dict) else item
        if not isinstance(raw, str):
            raise ValueError("Each manifest entry must be a path string or an object with a path")
        p = Path(raw).expanduser()
        resolved = (root / p).resolve() if not p.is_absolute() else p.resolve()
        metadata = item.get("metadata", {}) if isinstance(item, dict) else {}
        if not isinstance(metadata, dict):
            raise ValueError("Manifest entry metadata must be an object")
        result.append((resolved, metadata))
    return result


def _ingest(args: argparse.Namespace) -> int:
    try:
        config = load_config(Path(args.config))
        input_dir = Path(args.input).expanduser().resolve() if args.input else config.path("input")
        recursive = args.recursive if args.recursive is not None else bool(config.setting("media", "recursive", True))
        sources_manifest = Path(args.manifest).expanduser().resolve() if args.manifest else config.path("manifest")
        if args.manifest and not sources_manifest.exists():
            raise FileNotFoundError(f"Manifest not found: {sources_manifest}")
        manifest_entries = _manifest_paths(sources_manifest, config.root) if sources_manifest.exists() else []
        if args.manifest or manifest_entries:
            file_entries = manifest_entries
        else:
            file_entries = [(p, {}) for p in discover_files(input_dir, recursive)]
    except Exception as e:
        logging.error("INGEST_SETUP_FAILED: %s", e)
        return 2
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    run_dir = config.path("work") / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    logger = JsonlLogger(config.path("logs") / "pipeline.jsonl", run_id)
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        logging.error("FFMPEG_NOT_FOUND: install FFmpeg and ensure ffmpeg/ffprobe are on PATH")
        return 2
    results = []
    for path, metadata in file_entries:
        results.append(process_one(path, root=config.root, work_dir=run_dir,
                                   ffmpeg=ffmpeg, ffprobe=ffprobe,
                                   ffmpeg_timeout=int(config.setting("media", "ffmpeg_timeout_seconds", 1800)),
                                   ffprobe_timeout=int(config.setting("media", "ffprobe_timeout_seconds", 120)),
                                   requested_stream=config.setting("media", "audio_stream_index"),
                                   sample_rate=int(config.setting("media", "sample_rate", 16000)),
                                   channels=int(config.setting("media", "channels", 1)), log=logger,
                                   source_metadata=metadata))
    run_manifest = {"run_id": run_id, "created_at_utc": datetime.now(timezone.utc).isoformat(),
                    "config_path": str(Path(args.config).resolve()), "files": results}
    (run_dir / "run_manifest.json").write_text(json.dumps(run_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = {state: sum(r["status"] == state for r in results) for state in ("ingested", "no_audio", "unsupported", "error")}
    print(f"run_id={run_id} total={len(results)} " + " ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"manifest={run_dir / 'run_manifest.json'}")
    return 1 if counts["error"] or counts["unsupported"] else 0


def main(argv: list[str] | None = None) -> int:
    configure_console()
    args = _parser().parse_args(argv)
    if args.command in FUTURE_COMMANDS:
        print(f"{args.command} is not available yet in the current implementation.", file=sys.stderr)
        return 2
    if args.command == "doctor":
        return _doctor(Path(args.config))
    if args.command == "ingest":
        return _ingest(args)
    if args.command == "segment":
        return _segment(args)
    if args.command == "segment-eval":
        return _segment_eval(args)
    if args.command in {"providers", "models", "transcription-config", "transcribe"}:
        return _transcription_command(args)
    return 2


def _transcription_command(args: argparse.Namespace) -> int:
    try:
        from .transcription.configuration import build_transcription_config, load_environment, redacted_config
        from .transcription.manager import TranscriptionManager, discover_ingested_manifests
        from .transcription.registry import REGISTRY, get_provider, list_providers
        config = load_config(Path(args.config))
        env = load_environment(config.root)
    except Exception as e:
        logging.error("TRANSCRIPTION_SETUP_FAILED: %s", e)
        return 2
    if args.command == "providers" or (args.command == "transcribe" and args.list_providers):
        print(json.dumps(list_providers(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "transcription-config":
        selected = build_transcription_config(config, env)
        print(json.dumps(redacted_config(selected), ensure_ascii=False, indent=2, default=str))
        return 0
    if args.command == "models":
        try:
            provider = get_provider("faster_whisper")
            print(json.dumps({"faster_whisper_version": __import__("faster_whisper").__version__,
                              "models": provider.available_models()}, indent=2))
            return 0
        except Exception as e:
            logging.error("LOCAL_MODELS_UNAVAILABLE: %s", e)
            return 2
    try:
        selected = build_transcription_config(config, env)
        if args.provider:
            selected = build_transcription_config(config, {**env, "TRANSCRIPTION_PROVIDER": args.provider,
                                                           **({"TRANSCRIPTION_MODEL": args.model} if args.model else {})})
        if args.model:
            selected["model"] = args.model
        if args.force:
            selected["force_reprocess"] = True
        manifests = discover_ingested_manifests(config.path("work"))
        if args.file_id:
            wanted = set(args.file_id)
            manifests = [m for m in manifests if m.get("file_id") in wanted]
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        logger = JsonlLogger(config.path("logs") / "transcription.jsonl", run_id)
        manager = TranscriptionManager(work_dir=config.path("work"), output_dir=config.path("work"),
                                       log=logger, config=selected, env=env)
        results = []
        for source in manifests:
            results.append(manager.process(source, force=args.force))
        manager.close()
        counts = {state: sum(r.get("status") == state for r in results)
                  for state in ("completed", "no_speech", "partial", "failed")}
        print(f"provider={selected['provider']} model={selected['model']} run_id={run_id} total={len(results)} " +
              " ".join(f"{k}={v}" for k, v in counts.items()))
        for result in results:
            if result.get("status") in {"failed", "partial"}:
                print(json.dumps(result, ensure_ascii=False, default=str))
        return 1 if counts["failed"] or counts["partial"] else 0
    except Exception as e:
        logging.error("TRANSCRIPTION_FAILED: %s", e)
        return 2


def _segment(args: argparse.Namespace) -> int:
    try:
        from .segmentation.configuration import build_segmentation_config, validate_segmentation_config
        from .segmentation.manager import SegmentationManager, discover_transcripts
        config = load_config(Path(args.config))
        selected = build_segmentation_config(config)
        if args.strategy:
            selected["strategy"] = args.strategy
        if args.sensitivity:
            selected["sensitivity"] = args.sensitivity
        validate_segmentation_config(selected)
        if not selected["enabled"]:
            print("Segmentation is disabled in configuration.", file=sys.stderr)
            return 2
        transcripts = discover_transcripts(config.path("work"))
        if args.file_id:
            requested = set(args.file_id)
            transcripts = [path for path in transcripts if path.parent.parent.parent.name in requested]
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        logger = JsonlLogger(config.path("logs") / "segmentation.jsonl", run_id)
        manager = SegmentationManager(work_dir=config.path("work"), output_dir=config.path("output"),
                                      log=logger, config=selected)
    except Exception as error:
        logging.error("SEGMENTATION_SETUP_FAILED: %s", error)
        return 2
    results = [manager.process(path, force=args.force or selected.get("force_reprocess", False)) for path in transcripts]
    counts = {state: sum(result["status"] == state for result in results)
              for state in ("completed", "no_speech", "partial", "cached", "failed")}
    print(f"total={len(results)} " + " ".join(f"{key}={value}" for key, value in counts.items()))
    for result in results:
        if result["status"] == "failed":
            print(f"video_id={result.get('video_id')} failed={result.get('error_code')}: {result.get('message')}", file=sys.stderr)
        elif result.get("output_dir"):
            print(f"video_id={result.get('video_id')} status={result['status']} output={result['output_dir']}")
    return 1 if counts["failed"] or counts["partial"] else 0


def _segment_eval(args: argparse.Namespace) -> int:
    try:
        from .segmentation.benchmark import evaluate_boundaries, load_ground_truth, prediction_boundaries
        reference = load_ground_truth(Path(args.reference))
        prediction_path = Path(args.prediction)
        prediction = json.loads(prediction_path.read_text(encoding="utf-8"))
        if prediction.get("video_id") and reference.get("video_id") and prediction["video_id"] != reference["video_id"]:
            raise ValueError("Prediction and ground truth video_id values do not match")
        boundaries, duration = prediction_boundaries(prediction_path)
        if duration != reference["duration_ms"]:
            raise ValueError("Prediction and ground truth duration_ms values do not match")
        tolerances = [round(float(value.strip()) * 1000) for value in args.tolerances_seconds.split(",") if value.strip()]
        if not tolerances or any(value <= 0 for value in tolerances):
            raise ValueError("Provide one or more positive tolerance seconds, e.g. 1,2,5")
        metrics = evaluate_boundaries(boundaries, reference["boundaries_ms"], duration_ms=duration,
                                      tolerances_ms=tolerances)
        print(json.dumps({"video_id": reference.get("video_id"), "prediction": str(prediction_path),
                          "reference": str(Path(args.reference)), **metrics}, ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        logging.error("SEGMENTATION_EVALUATION_FAILED: %s", error)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
