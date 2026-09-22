from collections.abc import Callable
from pathlib import Path

import pytest

from app.celery_app import celery_app
from app.db.models import ProcessingStatus
from app.db.repository import ProcessingRepository
from app.services.registration import enqueue_after_commit


def test_celery_delivery_settings_are_safe_for_idempotent_cpu_work() -> None:
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.task_track_started is True
    assert celery_app.conf.worker_prefetch_multiplier == 1
    assert celery_app.conf.task_reject_on_worker_lost is True


def test_broker_failure_does_not_lose_pending_database_row(
    repository: ProcessingRepository,
    register_source: Callable[..., tuple[str, Path, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recording_id, _, _ = register_source()

    def fail_delay(_: str) -> None:
        raise ConnectionError("Redis unavailable")

    monkeypatch.setattr("app.tasks.audio_processing.process_recording.delay", fail_delay)
    with pytest.raises(ConnectionError):
        enqueue_after_commit(recording_id)
    record = repository.get(recording_id)
    assert record is not None
    assert record.processing_status == ProcessingStatus.PENDING.value
