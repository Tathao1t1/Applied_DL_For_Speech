from __future__ import annotations

from app.core.exceptions import OutputQcError
from app.dsp.wav_io import OutputAudioInfo, SourceAudio


def validate_serialized_output(
    *,
    source: SourceAudio,
    output: OutputAudioInfo,
    expected_frames: int,
    target_sample_rate: int,
    frame_tolerance: int,
    duration_tolerance_seconds: float,
) -> None:
    if output.sample_rate != target_sample_rate:
        raise OutputQcError("OUTPUT_SAMPLE_RATE_INVALID")
    if output.channels != 1:
        raise OutputQcError("OUTPUT_CHANNEL_INVALID")
    if output.subtype != "PCM_16":
        raise OutputQcError("OUTPUT_ENCODING_INVALID")
    if output.file_size <= 44:
        raise OutputQcError("OUTPUT_WAV_INVALID")
    if abs(output.frame_count - expected_frames) > frame_tolerance:
        raise OutputQcError("OUTPUT_FRAME_COUNT_MISMATCH")
    if abs(source.duration_seconds - output.duration_seconds) > duration_tolerance_seconds:
        raise OutputQcError("OUTPUT_DURATION_MISMATCH")
