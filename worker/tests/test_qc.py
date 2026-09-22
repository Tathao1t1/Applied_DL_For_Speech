from pathlib import Path

import numpy as np
import pytest

from app.core.exceptions import OutputQcError
from app.dsp.qc import validate_serialized_output
from app.dsp.wav_io import OutputAudioInfo, SourceAudio, inspect_output, write_pcm16_wav


def _source() -> SourceAudio:
    return SourceAudio(np.zeros(48_000), 48_000, 48_000, 1.0, "FLOAT", 0.0, 0.0, 0.0)


def test_written_wav_is_actual_16k_mono_pcm16(tmp_path: Path) -> None:
    path = tmp_path / "output.wav"
    write_pcm16_wav(path, np.zeros(16_000, dtype=np.int16), 16_000)
    info = inspect_output(path)
    assert (info.sample_rate, info.channels, info.subtype, info.frame_count) == (
        16_000,
        1,
        "PCM_16",
        16_000,
    )
    validate_serialized_output(
        source=_source(),
        output=info,
        expected_frames=16_000,
        target_sample_rate=16_000,
        frame_tolerance=1,
        duration_tolerance_seconds=0.05,
    )


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("sample_rate", 8_000, "OUTPUT_SAMPLE_RATE_INVALID"),
        ("channels", 2, "OUTPUT_CHANNEL_INVALID"),
        ("subtype", "FLOAT", "OUTPUT_ENCODING_INVALID"),
        ("frame_count", 15_990, "OUTPUT_FRAME_COUNT_MISMATCH"),
    ],
)
def test_qc_rejects_invalid_serialized_metadata(field: str, value: object, code: str) -> None:
    values = dict(
        sample_rate=16_000,
        channels=1,
        frame_count=16_000,
        duration_seconds=1.0,
        subtype="PCM_16",
        file_size=32_044,
    )
    values[field] = value
    output = OutputAudioInfo(**values)  # type: ignore[arg-type]
    with pytest.raises(OutputQcError) as captured:
        validate_serialized_output(
            source=_source(),
            output=output,
            expected_frames=16_000,
            target_sample_rate=16_000,
            frame_tolerance=1,
            duration_tolerance_seconds=0.05,
        )
    assert captured.value.code == code


def test_inspection_rejects_corrupt_output(tmp_path: Path) -> None:
    path = tmp_path / "bad.wav"
    path.write_bytes(b"not wav")
    with pytest.raises(OutputQcError, match="OUTPUT_WAV_INVALID"):
        inspect_output(path)
