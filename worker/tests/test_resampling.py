from __future__ import annotations

import numpy as np
import pytest

from app.dsp.resampling import (
    ResampleRatio,
    calculate_expected_frames,
    calculate_resample_ratio,
    resample_waveform,
)


@pytest.mark.parametrize(
    ("source_rate", "expected"),
    [
        (48_000, ResampleRatio(1, 3)),
        (44_100, ResampleRatio(160, 441)),
        (96_000, ResampleRatio(1, 6)),
        (16_000, ResampleRatio(1, 1)),
    ],
)
def test_gcd_ratios(source_rate: int, expected: ResampleRatio) -> None:
    assert calculate_resample_ratio(source_rate, 16_000) == expected


@pytest.mark.parametrize("rate", [0, -1])
def test_ratio_rejects_invalid_rate(rate: int) -> None:
    with pytest.raises(ValueError):
        calculate_resample_ratio(rate, 16_000)


@pytest.mark.parametrize(
    ("source_rate", "duration"),
    [
        (44_100, 0.1),
        (44_100, 1.0),
        (44_100, 4.23),
        (44_100, 15.5),
        (48_000, 0.1),
        (48_000, 1.0),
        (48_000, 4.23),
        (48_000, 15.5),
    ],
)
def test_duration_frame_counts(source_rate: int, duration: float) -> None:
    frames = round(source_rate * duration)
    ratio = calculate_resample_ratio(source_rate, 16_000)
    output = resample_waveform(
        np.zeros(frames), ratio, window="kaiser", kaiser_beta=5.0, padtype="constant"
    )
    assert len(output) == calculate_expected_frames(frames, ratio)


@pytest.mark.parametrize("frequency", [1_000, 3_000, 6_000])
def test_passband_tones_are_retained(frequency: int) -> None:
    rate = 48_000
    axis = np.arange(rate, dtype=np.float64) / rate
    source = np.sin(2 * np.pi * frequency * axis)
    output = resample_waveform(
        source, ResampleRatio(1, 3), window="kaiser", kaiser_beta=5.0, padtype="constant"
    )
    settled = output[200:-200]
    rms = float(np.sqrt(np.mean(np.square(settled))))
    assert 0.60 < rms < 0.78


def test_above_nyquist_tone_is_strongly_attenuated() -> None:
    rate = 48_000
    axis = np.arange(rate, dtype=np.float64) / rate
    in_band = np.sin(2 * np.pi * 1_000 * axis)
    out_band = np.sin(2 * np.pi * 10_000 * axis)
    retained = resample_waveform(
        in_band,
        ResampleRatio(1, 3),
        window="kaiser",
        kaiser_beta=5.0,
        padtype="constant",
    )[200:-200]
    attenuated = resample_waveform(
        out_band,
        ResampleRatio(1, 3),
        window="kaiser",
        kaiser_beta=5.0,
        padtype="constant",
    )[200:-200]
    retained_rms = np.sqrt(np.mean(np.square(retained)))
    attenuated_rms = np.sqrt(np.mean(np.square(attenuated)))
    assert attenuated_rms / retained_rms < 0.01


def test_16khz_path_copies_without_resampling() -> None:
    source = np.array([0.1, -0.2, 0.3])
    output = resample_waveform(
        source, ResampleRatio(1, 1), window="kaiser", kaiser_beta=5.0, padtype="constant"
    )
    np.testing.assert_array_equal(output, source)
    assert output is not source
