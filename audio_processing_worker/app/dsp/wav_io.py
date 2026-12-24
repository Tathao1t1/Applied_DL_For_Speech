from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from app.core.exceptions import (
    OutputQcError,
    SourceEncodingError,
    SourceNonfiniteError,
    SourceNotMonoError,
    SourceWavInvalidError,
)


@dataclass(frozen=True, slots=True)
class SourceAudio:
    waveform: np.ndarray
    sample_rate: int
    frame_count: int
    duration_seconds: float
    subtype: str
    peak_float: float
    min_float: float
    max_float: float


@dataclass(frozen=True, slots=True)
class OutputAudioInfo:
    sample_rate: int
    channels: int
    frame_count: int
    duration_seconds: float
    subtype: str
    file_size: int


def read_and_validate_source(path: Path, max_duration_seconds: float) -> SourceAudio:
    try:
        info = sf.info(path)
    except Exception as exc:
        raise SourceWavInvalidError() from exc
    if info.format != "WAV" or info.frames <= 0 or info.samplerate <= 0:
        raise SourceWavInvalidError()
    if info.channels != 1:
        raise SourceNotMonoError()
    if info.subtype != "FLOAT":
        raise SourceEncodingError()
    if info.duration > max_duration_seconds:
        raise SourceWavInvalidError("Source duration exceeds configured maximum")
    try:
        waveform, sample_rate = sf.read(path, dtype="float64", always_2d=False)
    except Exception as exc:
        raise SourceWavInvalidError() from exc
    samples = np.asarray(waveform, dtype=np.float64)
    if samples.ndim != 1 or samples.size != info.frames:
        raise SourceWavInvalidError()
    if not np.isfinite(samples).all():
        raise SourceNonfiniteError()
    return SourceAudio(
        waveform=samples,
        sample_rate=int(sample_rate),
        frame_count=int(info.frames),
        duration_seconds=float(info.frames / info.samplerate),
        subtype=info.subtype,
        peak_float=float(np.max(np.abs(samples))),
        min_float=float(np.min(samples)),
        max_float=float(np.max(samples)),
    )


def write_pcm16_wav(path: Path, pcm16: np.ndarray, sample_rate: int) -> None:
    sf.write(path, pcm16, sample_rate, subtype="PCM_16", format="WAV")


def inspect_output(path: Path) -> OutputAudioInfo:
    try:
        info = sf.info(path)
    except Exception as exc:
        raise OutputQcError("OUTPUT_WAV_INVALID") from exc
    return OutputAudioInfo(
        sample_rate=int(info.samplerate),
        channels=int(info.channels),
        frame_count=int(info.frames),
        duration_seconds=float(info.frames / info.samplerate),
        subtype=info.subtype,
        file_size=path.stat().st_size,
    )
