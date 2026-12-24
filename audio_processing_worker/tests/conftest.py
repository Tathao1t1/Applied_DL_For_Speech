from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.core.config import Settings
from app.db.models import Base
from app.db.repository import ProcessingRepository
from app.db.session import create_database_engine, create_session_factory
from app.services.checksum import sha256_file
from app.services.processing_service import ProcessingService
from app.storage.local import LocalResearchStorage


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'phase3.db'}",
        local_raw_master_root=tmp_path / "RAW_MASTER",
        local_derived_root=tmp_path / "DERIVED_16K",
    )


@pytest.fixture
def repository(settings: Settings) -> ProcessingRepository:
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    return ProcessingRepository(create_session_factory(engine))


@pytest.fixture
def storage(settings: Settings) -> LocalResearchStorage:
    settings.local_raw_master_root.mkdir(parents=True)
    return LocalResearchStorage(settings.local_raw_master_root, settings.local_derived_root)


@pytest.fixture
def service(
    settings: Settings,
    repository: ProcessingRepository,
    storage: LocalResearchStorage,
) -> ProcessingService:
    return ProcessingService(settings, repository, storage)


@pytest.fixture
def register_source(
    settings: Settings, repository: ProcessingRepository
) -> Callable[..., tuple[str, Path, str]]:
    settings.local_raw_master_root.mkdir(parents=True, exist_ok=True)

    def register(
        *,
        sample_rate: int = 48_000,
        duration: float = 0.25,
        channels: int = 1,
        subtype: str = "FLOAT",
        recording_id: str | None = None,
        waveform: np.ndarray | None = None,
    ) -> tuple[str, Path, str]:
        identifier = recording_id or str(uuid.uuid4())
        frames = round(sample_rate * duration)
        if waveform is None:
            time_axis = np.arange(frames, dtype=np.float64) / sample_rate
            mono = (0.25 * np.sin(2 * np.pi * 1_000 * time_axis)).astype(np.float32)
            samples = mono if channels == 1 else np.column_stack((mono, mono))
        else:
            samples = waveform
        path = settings.local_raw_master_root / f"{identifier}.wav"
        sf.write(path, samples, sample_rate, format="WAV", subtype=subtype)
        digest = sha256_file(path)
        repository.register(
            recording_id=identifier,
            source_object_path=path.name,
            source_sha256=digest,
            source_sample_rate=sample_rate,
            source_encoding="IEEE_FLOAT_32",
            source_clipping_detected=False,
        )
        return identifier, path, digest

    return register
