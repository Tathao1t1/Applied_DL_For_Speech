from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import text

from app.alignment.catalog import Phase3ReadyCatalog
from app.alignment.mfa_runner import CommandResult, ValidationResult
from app.alignment.schema import ReadyRecording
from app.alignment.service import AlignmentService
from app.core.config import Settings
from app.core.errors import MfaValidationFailedError, PromptRegistryNotReadyError
from app.db.models import AlignmentStatus
from app.db.repository import AlignmentRepository
from app.db.session import create_database_engine
from app.development.fixture_mfa import DevelopmentFixtureMfaRunner
from app.prompts.registry import PromptRegistry
from app.storage.local import LocalPhase4Storage


def test_catalog_selects_only_phase3_ready_and_resolves_exact_metadata(
    settings: Settings,
    storage: LocalPhase4Storage,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    engine = create_database_engine(settings.database_url)
    ready = make_ready()
    not_ready = make_ready(speaker_id="SPK_OTHER")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE audio_processing_records (recording_id TEXT, source_sha256 TEXT, "
                "derived_object_path TEXT, derived_sha256 TEXT, derived_ready BOOLEAN, "
                "processing_status TEXT, processing_provenance JSON)"
            )
        )
        for record, is_ready in ((ready, True), (not_ready, False)):
            connection.execute(
                text(
                    "INSERT INTO audio_processing_records VALUES "
                    "(:id,:source,:path,:hash,:ready,:status,:provenance)"
                ),
                {
                    "id": record.recording_id,
                    "source": record.source_sha256,
                    "path": record.derived_audio_path,
                    "hash": record.derived_sha256,
                    "ready": is_ready,
                    "status": "COMPLETED",
                    "provenance": json.dumps({"qc": {"quantization_clipping_detected": False}}),
                },
            )
    selected = Phase3ReadyCatalog(engine, storage).select_ready()
    assert [record.recording_id for record in selected] == [ready.recording_id]
    assert selected[0].speaker_id == ready.speaker_id
    assert selected[0].capture_qc_class == "PASS"


class NeverCalledRunner:
    calls = 0

    def check_version(self) -> str:
        self.calls += 1
        return "unexpected"


class ValidationFailRunner:
    align_calls = 0

    def check_version(self) -> str:
        return "fixture"

    def validate(
        self,
        *,
        batch_id: str,
        corpus_path: Path,
        validation_output: Path,
        expected_files: int,
        speaker_count: int,
    ) -> ValidationResult:
        del batch_id, corpus_path, validation_output, expected_files, speaker_count
        raise MfaValidationFailedError()

    def align(self, *, batch_id: str, corpus_path: Path, alignment_output: Path) -> CommandResult:
        del batch_id, corpus_path, alignment_output
        self.align_calls += 1
        raise AssertionError("Alignment must not run after failed validation")


class MissingOneTextGridRunner(DevelopmentFixtureMfaRunner):
    def __init__(self, missing_recording_id: str) -> None:
        self.missing_recording_id = missing_recording_id

    def align(self, *, batch_id: str, corpus_path: Path, alignment_output: Path) -> CommandResult:
        result = super().align(
            batch_id=batch_id,
            corpus_path=corpus_path,
            alignment_output=alignment_output,
        )
        matches = list(alignment_output.glob(f"*/{self.missing_recording_id}.TextGrid"))
        assert len(matches) == 1
        matches[0].unlink()
        return result


def test_production_readiness_gate_precedes_mfa_and_batch_creation(
    settings: Settings,
    repository: AlignmentRepository,
    storage: LocalPhase4Storage,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    runner = NeverCalledRunner()
    service = AlignmentService(settings, repository, storage, runner)  # type: ignore[arg-type]
    with pytest.raises(PromptRegistryNotReadyError):
        service.run(mode="production", registry=registry, ready_records=[make_ready()])
    assert runner.calls == 0


def test_validation_failure_prevents_alignment_and_is_retained_per_record(
    settings: Settings,
    repository: AlignmentRepository,
    storage: LocalPhase4Storage,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    runner = ValidationFailRunner()
    service = AlignmentService(settings, repository, storage, runner)
    with pytest.raises(MfaValidationFailedError):
        service.run(
            mode="development",
            registry=registry,
            ready_records=[make_ready()],
            batch_id="ALIGN_VALIDATION_FAIL",
        )
    assert runner.align_calls == 0
    batch = repository.batch("ALIGN_VALIDATION_FAIL")
    records = repository.records("ALIGN_VALIDATION_FAIL")
    assert batch is not None and batch.status == AlignmentStatus.VALIDATION_FAILED.value
    assert records[0].failure_code == "MFA_VALIDATION_FAILED"


def test_synthetic_end_to_end_builds_artifacts_dataset_and_ready_state(
    settings: Settings,
    repository: AlignmentRepository,
    storage: LocalPhase4Storage,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    records = [make_ready(speaker_id="SPK_A"), make_ready(speaker_id="SPK_B")]
    service = AlignmentService(settings, repository, storage, DevelopmentFixtureMfaRunner())
    manifest = service.run(
        mode="development",
        registry=registry,
        ready_records=records,
        batch_id="ALIGN_SYNTHETIC",
    )
    batch = repository.batch(manifest.batch_id)
    assert batch is not None
    assert batch.status == AlignmentStatus.READY_FOR_ANNOTATION.value
    assert batch.expected_recordings == batch.aligned_recordings == 2
    assert batch.needs_review == 0
    assert all(
        record.status == AlignmentStatus.READY_FOR_ANNOTATION.value
        for record in repository.records(manifest.batch_id)
    )
    run_root = settings.alignment_storage_root / manifest.batch_id
    assert (run_root / "manifest.json").is_file()
    assert len(list((run_root / "textgrids").glob("*.TextGrid"))) == 2
    assert len(list((run_root / "parsed").glob("*.json"))) == 2
    assert (run_root / "provenance.json").is_file()
    assert (settings.dataset_output_root / manifest.batch_id / "dataset_info.json").is_file()


def test_missing_textgrid_is_accounted_as_review_not_silently_lost(
    settings: Settings,
    repository: AlignmentRepository,
    storage: LocalPhase4Storage,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    present = make_ready(speaker_id="SPK_A")
    missing = make_ready(speaker_id="SPK_B")
    service = AlignmentService(
        settings, repository, storage, MissingOneTextGridRunner(missing.recording_id)
    )
    manifest = service.run(
        mode="development",
        registry=registry,
        ready_records=[present, missing],
        batch_id="ALIGN_PARTIAL",
    )
    batch = repository.batch(manifest.batch_id)
    records = {record.recording_id: record for record in repository.records(manifest.batch_id)}
    assert batch is not None
    assert (batch.expected_recordings, batch.aligned_recordings, batch.needs_review) == (2, 1, 1)
    assert records[present.recording_id].status == AlignmentStatus.READY_FOR_ANNOTATION.value
    assert records[missing.recording_id].status == AlignmentStatus.NEEDS_REVIEW.value
    assert records[missing.recording_id].failure_code == "TEXTGRID_MISSING"
