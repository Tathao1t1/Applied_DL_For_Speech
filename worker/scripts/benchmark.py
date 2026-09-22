from __future__ import annotations

import json
import tempfile
import time
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf

from app.core.config import Settings
from app.db.models import Base
from app.db.repository import ProcessingRepository
from app.db.session import create_database_engine, create_session_factory
from app.services.checksum import sha256_file
from app.services.processing_service import ProcessingService
from app.storage.local import LocalResearchStorage


def benchmark(sample_rate: int, root: Path) -> dict[str, float | int | str]:
    raw = root / "RAW_MASTER"
    derived = root / "DERIVED_16K"
    raw.mkdir(parents=True)
    settings = Settings(
        database_url=f"sqlite:///{root / 'benchmark.db'}",
        local_raw_master_root=raw,
        local_derived_root=derived,
    )
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    repository = ProcessingRepository(create_session_factory(engine))
    recording_id = str(uuid.uuid4())
    frames = round(sample_rate * 15.5)
    axis = np.arange(frames, dtype=np.float64) / sample_rate
    waveform = (0.2 * np.sin(2 * np.pi * 1_000 * axis)).astype(np.float32)
    source = raw / f"{recording_id}.wav"
    sf.write(source, waveform, sample_rate, format="WAV", subtype="FLOAT")
    repository.register(
        recording_id=recording_id,
        source_object_path=source.name,
        source_sha256=sha256_file(source),
        source_sample_rate=sample_rate,
        source_encoding="IEEE_FLOAT_32",
        source_clipping_detected=False,
    )
    service = ProcessingService(settings, repository, LocalResearchStorage(raw, derived))
    started = time.perf_counter()
    outcome = service.process(recording_id)
    elapsed = time.perf_counter() - started
    return {
        "source_rate_hz": sample_rate,
        "duration_seconds": 15.5,
        "wall_seconds": round(elapsed, 4),
        "status": outcome.status,
    }


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="capt-phase3-benchmark-") as directory:
        root = Path(directory)
        results = [
            benchmark(48_000, root / "48000"),
            benchmark(44_100, root / "44100"),
        ]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
