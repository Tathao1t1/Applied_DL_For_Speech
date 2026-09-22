from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.signal import resample_poly


@dataclass(frozen=True, slots=True)
class ResampleRatio:
    up: int
    down: int


def calculate_resample_ratio(input_sample_rate: int, target_sample_rate: int) -> ResampleRatio:
    if input_sample_rate <= 0 or target_sample_rate <= 0:
        raise ValueError("Sample rates must be positive")
    divisor = math.gcd(input_sample_rate, target_sample_rate)
    return ResampleRatio(up=target_sample_rate // divisor, down=input_sample_rate // divisor)


def calculate_expected_frames(input_frames: int, ratio: ResampleRatio) -> int:
    if input_frames < 0:
        raise ValueError("Input frames cannot be negative")
    return math.ceil(input_frames * ratio.up / ratio.down)


def resample_waveform(
    waveform: np.ndarray,
    ratio: ResampleRatio,
    *,
    window: str = "kaiser",
    kaiser_beta: float,
    padtype: str,
) -> np.ndarray:
    source: np.ndarray = np.asarray(waveform, dtype=np.float64)
    if ratio.up == ratio.down == 1:
        copied: np.ndarray = source.copy()
        return copied
    result: np.ndarray = np.asarray(
        resample_poly(
            source,
            ratio.up,
            ratio.down,
            window=(window, kaiser_beta),
            padtype=padtype,
        ),
        dtype=np.float64,
    )
    return result
