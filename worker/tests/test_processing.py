from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.core.exceptions import TransientStorageError
from app.db.models import ProcessingStatus
from app.db.repository import ProcessingRepository
from app.dsp.resampling import resample_waveform
from app.services.checksum import sha256_file
from app.services.processing_service import ProcessingService
from app.storage.local import LocalResearchStorage

RegisterSource = Callable[..., tuple[str, Path, str]]


@pytest.mark.parametrize("sample_rate", [44_100, 48_000, 16_000])
def test_end_to_end_supported_rates(
    sample_rate: int,
    service: ProcessingService,
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    recording_id, source, source_hash = register_source(sample_rate=sample_rate)
    outcome = service.process(recording_id)
    record = repository.get(recording_id)
    assert outcome.status == ProcessingStatus.COMPLETED.value
    assert record is not None
    assert record.derived_ready is True
    assert record.processing_status == ProcessingStatus.COMPLETED.value
    assert record.source_sha256 == source_hash == sha256_file(source)
    assert record.derived_sha256 is not None
    assert record.processing_provenance is not None
    with sf.SoundFile(record.derived_object_path) as output:
        assert (output.samplerate, output.channels, output.subtype) == (16_000, 1, "PCM_16")


def test_second_task_is_idempotent_without_rewrite(
    service: ProcessingService,
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    recording_id, _, _ = register_source()
    service.process(recording_id)
    record = repository.get(recording_id)
    assert record is not None and record.derived_object_path is not None
    derivative = Path(record.derived_object_path)
    first_stat = derivative.stat()
    second = service.process(recording_id)
    second_stat = derivative.stat()
    assert second.idempotent is True
    assert second.status == ProcessingStatus.COMPLETED.value
    assert second_stat.st_ino == first_stat.st_ino
    assert second_stat.st_mtime_ns == first_stat.st_mtime_ns


def test_completed_record_with_missing_output_moves_to_review(
    service: ProcessingService,
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    recording_id, _, _ = register_source()
    service.process(recording_id)
    record = repository.get(recording_id)
    assert record is not None and record.derived_object_path is not None
    Path(record.derived_object_path).unlink()
    result = service.process(recording_id)
    refreshed = repository.get(recording_id)
    assert result.error_code == "COMPLETED_DERIVATIVE_MISSING"
    assert refreshed is not None
    assert refreshed.processing_status == ProcessingStatus.NEEDS_REVIEW.value
    assert refreshed.derived_ready is False


def test_source_hash_mismatch_is_permanent_and_never_publishes(
    service: ProcessingService,
    repository: ProcessingRepository,
    storage: LocalResearchStorage,
    register_source: RegisterSource,
) -> None:
    recording_id, source, _ = register_source()
    with source.open("ab") as file_handle:
        file_handle.write(b"changed")
    result = service.process(recording_id)
    record = repository.get(recording_id)
    assert result.error_code == "SOURCE_HASH_MISMATCH"
    assert record is not None and record.processing_status == ProcessingStatus.NEEDS_REVIEW.value
    assert not storage.derived_exists(recording_id)


@pytest.mark.parametrize(
    ("source_kind", "error_code"),
    [("stereo", "SOURCE_NOT_MONO"), ("corrupt", "SOURCE_WAV_INVALID")],
)
def test_scientific_source_errors_need_review(
    source_kind: str,
    error_code: str,
    settings: Settings,
    service: ProcessingService,
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    if source_kind == "stereo":
        recording_id, _, _ = register_source(channels=2)
    else:
        recording_id = str(uuid.uuid4())
        path = settings.local_raw_master_root / f"{recording_id}.wav"
        path.write_bytes(b"corrupt wav")
        repository.register(
            recording_id=recording_id,
            source_object_path=path.name,
            source_sha256=sha256_file(path),
            source_sample_rate=48_000,
            source_encoding="IEEE_FLOAT_32",
        )
    outcome = service.process(recording_id)
    record = repository.get(recording_id)
    assert outcome.error_code == error_code
    assert record is not None and record.processing_status == ProcessingStatus.NEEDS_REVIEW.value


def test_nonfinite_source_needs_review(
    service: ProcessingService,
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    samples = np.array([0.0, np.nan, np.inf, -np.inf], dtype=np.float32)
    recording_id, _, _ = register_source(sample_rate=16_000, duration=4 / 16_000, waveform=samples)
    outcome = service.process(recording_id)
    record = repository.get(recording_id)
    assert outcome.error_code == "SOURCE_NONFINITE_SAMPLE"
    assert record is not None and record.processing_status == ProcessingStatus.NEEDS_REVIEW.value


def test_publication_failure_is_retryable_and_temp_is_hidden(
    settings: Settings,
    repository: ProcessingRepository,
    storage: LocalResearchStorage,
    register_source: RegisterSource,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recording_id, _, _ = register_source()

    def fail_publish(_: str, __: Path) -> str:
        raise TransientStorageError()

    monkeypatch.setattr(storage, "publish_derived", fail_publish)
    service = ProcessingService(settings, repository, storage)
    with pytest.raises(TransientStorageError):
        service.process(recording_id)
    record = repository.get(recording_id)
    assert record is not None
    assert record.processing_status == ProcessingStatus.FAILED_RETRYABLE.value
    assert record.retry_count == 1
    assert not storage.derived_exists(recording_id)
    assert list(settings.local_derived_root.glob(".*.tmp.wav")) == []


class CommitFailOnceRepository(ProcessingRepository):
    failed = False

    def mark_completed(self, recording_id: str, **kwargs: Any) -> None:
        if not self.failed:
            self.failed = True
            raise OperationalError("UPDATE", {}, RuntimeError("database unavailable"))
        super().mark_completed(recording_id, **kwargs)


def test_db_commit_failure_reconciles_published_output_on_retry(
    settings: Settings,
    repository: ProcessingRepository,
    storage: LocalResearchStorage,
    register_source: RegisterSource,
) -> None:
    recording_id, _, _ = register_source()
    failing = CommitFailOnceRepository(repository.session_factory)
    service = ProcessingService(settings, failing, storage)
    with pytest.raises(OperationalError):
        service.process(recording_id)
    assert storage.derived_exists(recording_id)
    failed_record = repository.get(recording_id)
    assert failed_record is not None
    assert failed_record.processing_status == ProcessingStatus.FAILED_RETRYABLE.value
    recovered = service.process(recording_id)
    final_record = repository.get(recording_id)
    assert recovered.status == ProcessingStatus.COMPLETED.value
    assert final_record is not None and final_record.derived_ready is True


def test_identical_sources_produce_identical_derivative_hashes(
    service: ProcessingService,
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    rate = 44_100
    axis = np.arange(rate, dtype=np.float64) / rate
    samples = (0.2 * np.sin(2 * np.pi * 1_337 * axis)).astype(np.float32)
    first_id, _, _ = register_source(sample_rate=rate, duration=1.0, waveform=samples)
    second_id, _, _ = register_source(sample_rate=rate, duration=1.0, waveform=samples)
    service.process(first_id)
    service.process(second_id)
    first = repository.get(first_id)
    second = repository.get(second_id)
    assert first is not None and second is not None
    assert first.derived_sha256 == second.derived_sha256


def test_atomic_claim_allows_only_one_concurrent_owner(
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    recording_id, _, _ = register_source()
    barrier = threading.Barrier(3)
    results: list[bool] = []

    def attempt() -> None:
        barrier.wait()
        results.append(repository.claim(recording_id).claimed)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join()
    assert sorted(results) == [False, True]


def test_expired_processing_lease_is_discoverable_and_reclaimable(
    repository: ProcessingRepository,
    register_source: RegisterSource,
) -> None:
    recording_id, _, _ = register_source()
    assert repository.claim(recording_id).claimed is True
    assert recording_id in repository.stale_processing_ids(0)
    assert repository.claim(recording_id, lease_seconds=0).claimed is True


def test_concurrent_duplicate_tasks_run_dsp_and_publish_once(
    settings: Settings,
    repository: ProcessingRepository,
    storage: LocalResearchStorage,
    register_source: RegisterSource,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recording_id, _, _ = register_source()
    entered_dsp = threading.Event()
    release_dsp = threading.Event()
    calls = 0

    def controlled_resample(*args: Any, **kwargs: Any) -> np.ndarray:
        nonlocal calls
        calls += 1
        entered_dsp.set()
        assert release_dsp.wait(timeout=5)
        return resample_waveform(*args, **kwargs)

    monkeypatch.setattr("app.services.processing_service.resample_waveform", controlled_resample)
    first_service = ProcessingService(settings, repository, storage)
    first_outcomes: list[str] = []

    def first_task() -> None:
        first_outcomes.append(first_service.process(recording_id).status)

    thread = threading.Thread(target=first_task)
    thread.start()
    assert entered_dsp.wait(timeout=5)
    duplicate = ProcessingService(settings, repository, storage).process(recording_id)
    release_dsp.set()
    thread.join(timeout=5)

    assert first_outcomes == [ProcessingStatus.COMPLETED.value]
    assert duplicate.status == ProcessingStatus.PROCESSING.value
    assert duplicate.idempotent is True
    assert calls == 1
    assert len(list(settings.local_derived_root.glob(f"{recording_id}_16k.wav"))) == 1
    assert list(settings.local_derived_root.glob(".*.tmp.wav")) == []


def test_existing_different_derivative_requires_review(
    settings: Settings,
    service: ProcessingService,
    repository: ProcessingRepository,
    storage: LocalResearchStorage,
    register_source: RegisterSource,
) -> None:
    recording_id, _, _ = register_source()
    alien = np.zeros(100, dtype=np.int16)
    sf.write(storage.derived_locator(recording_id), alien, 16_000, subtype="PCM_16")
    outcome = service.process(recording_id)
    record = repository.get(recording_id)
    assert outcome.error_code == "EXISTING_DERIVATIVE_MISMATCH"
    assert record is not None and record.processing_status == ProcessingStatus.NEEDS_REVIEW.value
    assert Path(storage.derived_locator(recording_id)).exists()


def test_source_master_is_not_modified(
    service: ProcessingService,
    register_source: RegisterSource,
) -> None:
    recording_id, source, original_hash = register_source()
    original_mode = source.stat().st_mode
    service.process(recording_id)
    assert sha256_file(source) == original_hash
    assert source.stat().st_mode == original_mode


def test_unknown_recording_does_not_create_state(service: ProcessingService) -> None:
    outcome = service.process(str(uuid.uuid4()))
    assert outcome.status == "NOT_FOUND"
    assert outcome.error_code == "RECORD_NOT_FOUND"
