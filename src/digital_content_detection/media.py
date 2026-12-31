from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SUPPORTED_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".ts", ".mts", ".m2ts", ".webm",
    ".mpeg", ".mpg", ".m4v", ".wmv", ".flv",
}


class MediaError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def discover_files(input_dir: Path, recursive: bool = True) -> list[Path]:
    iterator = input_dir.rglob("*") if recursive else input_dir.glob("*")
    return sorted((p for p in iterator if p.is_file()), key=lambda p: str(p).casefold())


def run_process(args: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, check=False,
                              shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as e:
        raise MediaError("PROCESS_TIMEOUT", f"Command exceeded {timeout}s timeout") from e
    except OSError as e:
        raise MediaError("PROCESS_START_FAILED", str(e)) from e


def probe(path: Path, ffprobe: str, timeout: int) -> dict[str, Any]:
    result = run_process([ffprobe, "-v", "error", "-show_format", "-show_streams",
                          "-of", "json", str(path)], timeout)
    if result.returncode != 0:
        raise MediaError("FFPROBE_FAILED", result.stderr.strip() or "ffprobe could not read media")
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        raise MediaError("FFPROBE_INVALID_JSON", "ffprobe returned invalid JSON") from e
    if not isinstance(data.get("streams"), list):
        raise MediaError("FFPROBE_NO_STREAMS", "ffprobe returned no stream list")
    return data


def _float_or_none(value: Any) -> float | None:
    try:
        number = float(value)
        return number if number == number and abs(number) != float("inf") else None
    except (TypeError, ValueError):
        return None


def process_one(path: Path, *, root: Path, work_dir: Path, ffmpeg: str, ffprobe: str,
                ffmpeg_timeout: int, ffprobe_timeout: int, requested_stream: int | None,
                sample_rate: int, channels: int, log: Any,
                source_metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    file_id = uuid.uuid5(uuid.NAMESPACE_URL, str(path.resolve())).hex[:16]
    started = time.monotonic()
    record: dict[str, Any] = {"file_id": file_id, "path": str(path.resolve()),
                              "status": "error", "sha256": None}
    if source_metadata:
        record["source_metadata"] = source_metadata
    if path.suffix.casefold() not in SUPPORTED_EXTENSIONS:
        record.update(status="unsupported", error_code="UNSUPPORTED_EXTENSION",
                      message=f"Unsupported video extension: {path.suffix or '(none)'}")
        log.log(file_id=file_id, stage="discover", level="warning", duration_ms=0,
                error_code=record["error_code"], message=record["message"])
        return record
    try:
        digest = sha256_file(path)
        data = probe(path, ffprobe, ffprobe_timeout)
        streams = data["streams"]
        video_streams = [s for s in streams if s.get("codec_type") == "video"]
        audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
        if not video_streams:
            raise MediaError("NO_VIDEO_STREAM", "No video stream found")
        video = video_streams[0]
        video_start = _float_or_none(video.get("start_time"))
        if video_start is None:
            video_start = _float_or_none(data.get("format", {}).get("start_time")) or 0.0
        duration = _float_or_none(video.get("duration"))
        if duration is None:
            duration = _float_or_none(data.get("format", {}).get("duration"))
        if duration is None or duration < 0:
            raise MediaError("UNKNOWN_DURATION", "Could not determine a valid media duration")
        selected = None
        if requested_stream is not None:
            selected = next((s for s in audio_streams if s.get("index") == requested_stream), None)
            if selected is None:
                raise MediaError("AUDIO_STREAM_NOT_FOUND", f"Configured audio stream index {requested_stream} is unavailable")
        elif audio_streams:
            selected = audio_streams[0]

        target_dir = work_dir / file_id
        target_dir.mkdir(parents=True, exist_ok=True)
        probe_path = target_dir / "probe.json"
        probe_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        audio_path = target_dir / "audio.wav"
        extraction: dict[str, Any] | None = None
        if selected is None:
            record.update(status="no_audio", error_code="NO_AUDIO_STREAM",
                          message="Video has no audio stream; transcript cannot be created")
        else:
            audio_start = _float_or_none(selected.get("start_time"))
            if audio_start is None:
                audio_start = video_start
            offset = audio_start - video_start
            filt = f"asetpts=PTS-{video_start:.9f}/TB,aresample={sample_rate}:async=1:first_pts=0"
            cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-copyts",
                   "-i", str(path), "-map", f"0:{selected['index']}", "-vn", "-af", filt,
                   "-ac", str(channels), "-ar", str(sample_rate), "-c:a", "pcm_s16le", str(audio_path)]
            result = run_process(cmd, ffmpeg_timeout)
            if result.returncode != 0 or not audio_path.exists() or audio_path.stat().st_size == 0:
                try:
                    audio_path.unlink(missing_ok=True)
                except OSError:
                    pass
                raise MediaError("AUDIO_EXTRACTION_FAILED", result.stderr.strip() or "FFmpeg did not create audio output")
            extraction = {"path": str(audio_path), "sample_rate": sample_rate,
                          "channels": channels, "codec": "pcm_s16le",
                          "audio_stream_index": selected["index"],
                          "audio_stream_start_time_seconds": audio_start,
                          "video_timeline_start_time_seconds": video_start,
                          "audio_offset_from_video_start_seconds": offset,
                          "timeline_mapping": "WAV time 0 is video timeline start; initial audio offset is represented by silence when positive"}
            record.update(status="ingested", message="Media probed and local audio extracted")

        record.update(sha256=digest, source_size_bytes=path.stat().st_size,
                      media_duration_seconds=duration,
                      timeline_start_seconds=video_start,
                      video_stream_index=video.get("index"),
                      audio_stream_index=selected.get("index") if selected else None,
                      audio=extraction, probe_json=str(probe_path),
                      ingested_at_utc=datetime.now(timezone.utc).isoformat())
        per_file = target_dir / "manifest.json"
        per_file.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        elapsed = round((time.monotonic() - started) * 1000)
        log.log(file_id=file_id, stage="ingest", level="info" if record["status"] == "ingested" else "warning",
                duration_ms=elapsed, error_code=record.get("error_code"), message=record["message"])
        return record
    except MediaError as e:
        record.update(status="error", error_code=e.code, message=str(e))
    except Exception as e:
        record.update(status="error", error_code="INGEST_UNEXPECTED_ERROR",
                      message=f"Unexpected local processing error: {e}", exception=type(e).__name__)
    elapsed = round((time.monotonic() - started) * 1000)
    log.log(file_id=file_id, stage="ingest", level="error", duration_ms=elapsed,
            error_code=record["error_code"], message=record["message"],
            exception=record.get("exception"))
    return record

