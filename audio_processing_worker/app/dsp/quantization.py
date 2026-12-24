from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class QuantizationResult:
    pcm16: np.ndarray
    clip_count: int
    clipping_detected: bool
    peak_float: float
    min_float: float
    max_float: float


def quantize_pcm16(waveform: np.ndarray) -> QuantizationResult:
    samples = np.asarray(waveform, dtype=np.float64)
    if samples.ndim != 1 or samples.size == 0:
        raise ValueError("Quantization requires a non-empty mono waveform")
    if not np.isfinite(samples).all():
        raise ValueError("Quantization input must be finite")
    clip_count = int(np.count_nonzero((samples > 1.0) | (samples < -1.0)))
    clipped = np.clip(samples, -1.0, 1.0)
    scaled = np.rint(clipped * 32767.0)
    pcm16 = np.clip(scaled, -32768, 32767).astype(np.int16)
    return QuantizationResult(
        pcm16=pcm16,
        clip_count=clip_count,
        clipping_detected=clip_count > 0,
        peak_float=float(np.max(np.abs(samples))),
        min_float=float(np.min(samples)),
        max_float=float(np.max(samples)),
    )
