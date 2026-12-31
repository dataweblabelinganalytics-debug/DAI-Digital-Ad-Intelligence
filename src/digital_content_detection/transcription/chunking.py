from __future__ import annotations

import wave
from pathlib import Path

from .exceptions import TranscriptionError
from .schemas import AudioChunk


def make_audio_chunks(path: Path, temp_dir: Path, *, chunk_seconds: int,
                      overlap_seconds: float, max_duration_seconds: float | None,
                      max_file_bytes: int | None) -> tuple[list[AudioChunk], int]:
    try:
        with wave.open(str(path), "rb") as source:
            params = source.getparams()
            if params.comptype != "NONE" or params.sampwidth != 2:
                raise TranscriptionError("UNSUPPORTED_AUDIO_ARTIFACT", "Expected uncompressed 16-bit PCM WAV from Phase 1")
            rate, frames = params.framerate, params.nframes
    except (wave.Error, OSError) as e:
        raise TranscriptionError("CORRUPT_AUDIO_ARTIFACT", f"Cannot read extracted WAV: {e}") from e
    if rate <= 0 or frames < 0:
        raise TranscriptionError("CORRUPT_AUDIO_ARTIFACT", "Invalid WAV sample rate or frame count")
    duration_ms = round(frames * 1000 / rate)
    max_frames = chunk_seconds * rate
    if max_duration_seconds:
        max_frames = min(max_frames, int(max_duration_seconds * rate))
    if max_file_bytes:
        # 16-bit PCM frame bytes; keep provider uploads below their advertised cap.
        max_frames = min(max_frames, max(1, max_file_bytes // params.nchannels // params.sampwidth))
    if frames <= max_frames:
        return [AudioChunk("C0001", str(path), 0, duration_ms, 0, duration_ms)], duration_ms
    overlap_frames = max(0, int(overlap_seconds * rate))
    temp_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[AudioChunk] = []
    core_start = 0
    index = 1
    while core_start < frames:
        core_end = min(frames, core_start + max_frames)
        start = max(0, core_start - (overlap_frames if core_start else 0))
        end = min(frames, core_end + (overlap_frames if core_end < frames else 0))
        chunk_path = temp_dir / f"chunk_{index:05d}.wav"
        with wave.open(str(path), "rb") as source:
            source.setpos(start)
            data = source.readframes(end - start)
        with wave.open(str(chunk_path), "wb") as target:
            target.setparams(params._replace(nframes=0))
            target.writeframes(data)
        chunks.append(AudioChunk(f"C{index:04d}", str(chunk_path), round(start * 1000 / rate),
                                 round(end * 1000 / rate), round(core_start * 1000 / rate),
                                 round(core_end * 1000 / rate)))
        core_start = core_end
        index += 1
    return chunks, duration_ms
