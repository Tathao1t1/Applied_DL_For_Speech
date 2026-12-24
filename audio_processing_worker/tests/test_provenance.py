from collections.abc import Callable
from pathlib import Path

from app.core.config import Settings
from app.db.repository import ProcessingRepository
from app.services.processing_service import ProcessingService


def test_provenance_freezes_chain_and_dsp_configuration(
    settings: Settings,
    service: ProcessingService,
    repository: ProcessingRepository,
    register_source: Callable[..., tuple[str, Path, str]],
) -> None:
    recording_id, _, source_hash = register_source(sample_rate=44_100)
    service.process(recording_id)
    record = repository.get(recording_id)
    assert record is not None and record.processing_provenance is not None
    provenance = record.processing_provenance
    assert provenance["source"]["sha256"] == source_hash
    assert provenance["output"]["sha256"] == record.derived_sha256
    assert provenance["resampling"] == {
        "algorithm": "scipy.signal.resample_poly",
        "resampling_performed": True,
        "target_sample_rate": 16_000,
        "up": 160,
        "down": 441,
        "window": "kaiser",
        "window_beta": 5.0,
        "padtype": "constant",
    }
    assert provenance["quantization"]["scale"] == 32767
    assert provenance["quantization"]["rounding"] == "numpy.rint"
    assert provenance["qc"]["source_checksum_match"] is True
    assert provenance["qc"]["quantization_clipping_detected"] is False
    assert set(provenance["software"]) == {
        "python_version",
        "numpy_version",
        "scipy_version",
        "soundfile_version",
    }
    assert record.pipeline_version == settings.pipeline_version
