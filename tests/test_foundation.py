from __future__ import annotations

import json
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from digital_content_detection.cli import main
from digital_content_detection.logging_utils import JsonlLogger
from digital_content_detection.media import process_one

ROOT = Path(__file__).resolve().parents[1]


def ffmpeg(*args: str) -> None:
    result = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                            capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr


def make_video(path: Path, with_audio: bool = True, offset: float = 0) -> None:
    if with_audio:
        ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=64x64:r=10:d=2",
               "-itsoffset", str(offset), "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5",
               "-map", "0:v:0", "-map", "1:a:0", "-t", "2", "-c:v", "mpeg4", "-c:a", "aac", str(path))
    else:
        ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=64x64:r=10:d=2",
               "-c:v", "mpeg4", str(path))


class MemoryLogger:
    def __init__(self):
        self.rows = []

    def log(self, **kwargs):
        self.rows.append(kwargs)


@pytest.fixture
def media_tools():
    import shutil
    return shutil.which("ffmpeg"), shutil.which("ffprobe")


def run_one(path: Path, dest: Path, media_tools, logger=None):
    ffmpeg_path, ffprobe_path = media_tools
    assert ffmpeg_path and ffprobe_path
    return process_one(path, root=ROOT, work_dir=dest, ffmpeg=ffmpeg_path, ffprobe=ffprobe_path,
                       ffmpeg_timeout=60, ffprobe_timeout=30, requested_stream=None,
                       sample_rate=16000, channels=1, log=logger or MemoryLogger())


def test_template_exact_headers_and_empty_records():
    import openpyxl
    workbook = openpyxl.load_workbook(ROOT / "templates" / "Template.xlsx", read_only=True, data_only=True)
    assert workbook.sheetnames == ["expressreport"]
    sheet = workbook["expressreport"]
    expected = ["Sr No", "Channel Name", "Content Type", "Commercial", "Promo", "Brand Name", "Product Name",
                "Channel Code", "Week", "Week Day", "Program Date", "Channel Language", "Program Name", "Story",
                "Sub-Story", "Story Genre", "Sub-Story Genre", "Sub-Story Category", "Program Start Time",
                "Clip Start Time", "Program End Time", "Clip End Time", "Duration (HH:MM:SS)", "Duration (seconds)",
                "Geography", "Story Format", "LIVE status", "Telecast Format", "Personality", "Guest", "Anchor", "Reporter"]
    assert [sheet.cell(1, col).value for col in range(1, 33)] == expected
    assert sheet.max_column == 32
    assert all(sheet.cell(row, col).value is None for row in range(2, 6) for col in range(1, 33))
    workbook.close()


def test_probe_and_extract_audio_path_with_spaces_and_unicode(tmp_path, media_tools):
    source = tmp_path / "clip with spaces - नमूना.mp4"
    make_video(source, offset=0.4)
    result = run_one(source, tmp_path / "work", media_tools)
    assert result["status"] == "ingested", result
    assert len(result["sha256"]) == 64
    assert result["media_duration_seconds"] == pytest.approx(2, abs=0.1)
    assert result["audio"]["sample_rate"] == 16000
    assert result["audio"]["channels"] == 1
    assert result["audio"]["audio_offset_from_video_start_seconds"] == pytest.approx(0.4, abs=0.1)
    with wave.open(result["audio"]["path"], "rb") as audio:
        assert audio.getframerate() == 16000
        assert audio.getnchannels() == 1
        assert audio.getnframes() >= 28000  # includes preserved initial stream offset
    saved = json.loads((Path(result["probe_json"]).parent / "manifest.json").read_text(encoding="utf-8"))
    assert saved["sha256"] == result["sha256"]
    assert source.exists()


def test_no_audio_is_reported_without_fabricating_transcript(tmp_path, media_tools):
    source = tmp_path / "silent.mp4"
    make_video(source, with_audio=False)
    result = run_one(source, tmp_path / "work", media_tools)
    assert result["status"] == "no_audio"
    assert result["error_code"] == "NO_AUDIO_STREAM"
    assert result["audio"] is None


def test_corrupt_and_unsupported_files_do_not_abort_batch(tmp_path, media_tools):
    corrupt = tmp_path / "broken.mkv"
    corrupt.write_bytes(b"not a media container")
    unsupported = tmp_path / "notes.txt"
    unsupported.write_text("not video", encoding="utf-8")
    first = run_one(corrupt, tmp_path / "work", media_tools)
    second = run_one(unsupported, tmp_path / "work", media_tools)
    assert first["status"] == "error"
    assert first["error_code"] == "FFPROBE_FAILED"
    assert second["status"] == "unsupported"


def test_cli_ingest_and_future_commands(tmp_path, capsys):
    project = tmp_path / "project"
    for name in ("config", "input_videos", "output", "work", "logs", "templates"):
        (project / name).mkdir(parents=True, exist_ok=True)
    (project / "config" / "sources.yaml").write_text("sources: []\n", encoding="utf-8")
    (project / "config" / "input_manifest.json").write_text('{"files": []}', encoding="utf-8")
    (project / "config" / "settings.yaml").write_text(
        "paths:\n  input: input_videos\n  output: output\n  work: work\n  logs: logs\n  template: templates/Template.xlsx\n  database: output/dcds.sqlite3\n  sources: config/sources.yaml\n  manifest: config/input_manifest.json\nmedia:\n  recursive: true\n  ffmpeg_timeout_seconds: 60\n  ffprobe_timeout_seconds: 30\n  sample_rate: 16000\n  channels: 1\nmodels: {}\nai: {}\n", encoding="utf-8")
    make_video(project / "input_videos" / "ok.mp4")
    config = str(project / "config" / "settings.yaml")
    assert main(["--config", config, "ingest"]) == 0
    output = capsys.readouterr().out
    assert "ingested=1" in output
    run_manifest = next((project / "work").glob("*/run_manifest.json"))
    assert json.loads(run_manifest.read_text(encoding="utf-8"))["files"][0]["status"] == "ingested"
    assert main(["--config", config, "classify"]) == 2
    assert "not available yet" in capsys.readouterr().err


def test_cli_batch_keeps_processing_after_bad_files(tmp_path, capsys):
    project = tmp_path / "batch-project"
    for name in ("config", "input_videos", "output", "work", "logs", "templates"):
        (project / name).mkdir(parents=True, exist_ok=True)
    (project / "config" / "sources.yaml").write_text("sources: []\n", encoding="utf-8")
    (project / "config" / "input_manifest.json").write_text('{"files": []}', encoding="utf-8")
    (project / "config" / "settings.yaml").write_text(
        "paths:\n  input: input_videos\n  output: output\n  work: work\n  logs: logs\n  template: templates/Template.xlsx\n  database: output/dcds.sqlite3\n  sources: config/sources.yaml\n  manifest: config/input_manifest.json\nmedia:\n  recursive: true\n  ffmpeg_timeout_seconds: 60\n  ffprobe_timeout_seconds: 30\n  sample_rate: 16000\n  channels: 1\nmodels: {}\nai: {}\n", encoding="utf-8")
    make_video(project / "input_videos" / "a-valid.mp4")
    make_video(project / "input_videos" / "b-silent.mp4", with_audio=False)
    (project / "input_videos" / "c-broken.mkv").write_bytes(b"broken")
    (project / "input_videos" / "d-not-video.txt").write_text("text", encoding="utf-8")
    config = str(project / "config" / "settings.yaml")
    assert main(["--config", config, "ingest"]) == 1
    output = capsys.readouterr().out
    assert "total=4" in output
    assert "ingested=1" in output and "no_audio=1" in output
    assert "unsupported=1" in output and "error=1" in output
    run_manifest = next((project / "work").glob("*/run_manifest.json"))
    statuses = {row["status"] for row in json.loads(run_manifest.read_text(encoding="utf-8"))["files"]}
    assert statuses == {"ingested", "no_audio", "unsupported", "error"}

