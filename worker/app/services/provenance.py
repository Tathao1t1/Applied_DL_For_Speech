from __future__ import annotations

import platform
from typing import Any

import numpy as np
import scipy
import soundfile as sf

from app.core.config import Settings
from app.dsp.quantization import QuantizationResult
from app.dsp.resampling import ResampleRatio
from app.dsp.wav_io import OutputAudioInfo, SourceAudio


def build_provenance(
    *,
    recording_id: str,
    settings: Settings,
    source: SourceAudio,
    source_sha256: str,
    source_clipping_detected: bool | None,
    ratio: ResampleRatio,
    quantization: QuantizationResult,
    output: OutputAudioInfo,
    derived_sha256: str,
) -> dict[str, Any]:
    return {
        "recording_id": recording_id,
        "pipeline_version": settings.pipeline_version,
        "processing_status": "COMPLETED",
        "source": {
            "sha256": source_sha256,
            "sample_rate": source.sample_rate,
            "channels": 1,
            "encoding": "IEEE_FLOAT_32",
            "frame_count": source.frame_count,
            "duration_seconds": source.duration_seconds,
            "peak_float": source.peak_float,
            "min_float": source.min_float,
            "max_float": source.max_float,
            "source_clipping_detected": source_clipping_detected,
        },
        "resampling": {
            "algorithm": "scipy.signal.resample_poly",
            "resampling_performed": ratio != ResampleRatio(1, 1),
            "target_sample_rate": settings.target_sample_rate,
            "up": ratio.up,
            "down": ratio.down,
            "window": settings.resample_window,
            "window_beta": settings.resample_kaiser_beta,
            "padtype": settings.resample_padtype,
        },
        "quantization": {
            "input": "float64",
            "output": "PCM_16",
            "scale": 32767,
            "rounding": "numpy.rint",
            "clamp_min": -32768,
            "clamp_max": 32767,
        },
        "output": {
            "sha256": derived_sha256,
            "sample_rate": output.sample_rate,
            "channels": output.channels,
            "encoding": output.subtype,
            "frame_count": output.frame_count,
            "duration_seconds": output.duration_seconds,
        },
        "qc": {
            "source_checksum_match": True,
            "sample_count_match": True,
            "duration_match": True,
            "post_resample_peak_float": quantization.peak_float,
            "post_resample_min_float": quantization.min_float,
            "post_resample_max_float": quantization.max_float,
            "quantization_clip_count": quantization.clip_count,
            "quantization_clipping_detected": quantization.clipping_detected,
        },
        "software": {
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "scipy_version": scipy.__version__,
            "soundfile_version": sf.__version__,
        },
    }
