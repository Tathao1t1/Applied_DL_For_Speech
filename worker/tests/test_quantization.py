import numpy as np
import pytest

from app.dsp.quantization import quantize_pcm16


def test_quantization_boundary_convention() -> None:
    result = quantize_pcm16(np.array([0.0, 1.0, -1.0, 1.1, -1.1]))
    np.testing.assert_array_equal(result.pcm16, [0, 32767, -32767, 32767, -32767])
    assert result.clip_count == 2
    assert result.clipping_detected is True


def test_rounding_is_numpy_rint() -> None:
    result = quantize_pcm16(np.array([0.5 / 32767, 1.5 / 32767, 2.5 / 32767]))
    np.testing.assert_array_equal(result.pcm16, [0, 2, 2])


@pytest.mark.parametrize("samples", [np.array([]), np.zeros((2, 2)), np.array([np.nan])])
def test_invalid_quantization_input_is_rejected(samples: np.ndarray) -> None:
    with pytest.raises(ValueError):
        quantize_pcm16(samples)


def test_overshoot_never_wraps() -> None:
    result = quantize_pcm16(np.array([4.0, -4.0]))
    assert result.clip_count == 2
    assert result.pcm16.dtype == np.int16
    np.testing.assert_array_equal(result.pcm16, [32767, -32767])
