from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.alignment.schema import ReadyRecording
from app.core.config import Settings
from app.db.models import Base
from app.db.repository import AlignmentRepository
from app.db.session import create_database_engine, create_session_factory
from app.prompts.registry import PromptRegistry
from app.services.checksum import sha256_file
from app.storage.local import LocalPhase4Storage


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'phase4.db'}",
        prompt_registry_path=Path(__file__).parents[1] / "test_fixtures/prompt_registry.json",
        phase2_metadata_root=tmp_path / "phase2",
        alignment_storage_root=tmp_path / "ALIGNMENT_RUNS",
        dataset_output_root=tmp_path / "datasets",
    )


@pytest.fixture
def repository(settings: Settings) -> AlignmentRepository:
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    return AlignmentRepository(create_session_factory(engine))


@pytest.fixture
def storage(settings: Settings) -> LocalPhase4Storage:
    settings.phase2_metadata_root.mkdir(parents=True)
    return LocalPhase4Storage(settings.phase2_metadata_root, settings.alignment_storage_root)


@pytest.fixture
def registry(settings: Settings) -> PromptRegistry:
    return PromptRegistry.load(settings.prompt_registry_path)


@pytest.fixture
def make_ready(tmp_path: Path, settings: Settings) -> Callable[..., ReadyRecording]:
    derived_root = tmp_path / "derived"
    derived_root.mkdir()

    def make(
        *,
        speaker_id: str = "SPK_TEST_A",
        prompt_id: str = "TEST_001",
        duration: float = 1.0,
    ) -> ReadyRecording:
        recording_id = str(uuid.uuid4())
        axis = np.arange(round(16_000 * duration), dtype=np.float64) / 16_000
        samples = (0.1 * np.sin(2 * np.pi * 440 * axis)).astype(np.float32)
        path = derived_root / f"{recording_id}_16k.wav"
        sf.write(path, samples, 16_000, subtype="PCM_16", format="WAV")
        source_hash = "a" * 64
        metadata = {
            "recording_id": recording_id,
            "speaker_id": speaker_id,
            "prompt_id": prompt_id,
            "audio": {"sha256": source_hash},
            "qc_metrics": {"overall_qc_class": "PASS", "snr_db": 25.0},
        }
        settings.phase2_metadata_root.mkdir(parents=True, exist_ok=True)
        (settings.phase2_metadata_root / f"{recording_id}.json").write_text(
            json.dumps(metadata), encoding="utf-8"
        )
        return ReadyRecording(
            recording_id=recording_id,
            speaker_id=speaker_id,
            prompt_id=prompt_id,
            derived_audio_path=str(path),
            source_sha256=source_hash,
            derived_sha256=sha256_file(path),
            capture_qc_class="PASS",
            snr_db=25.0,
            phase3_clipping=False,
        )

    return make
