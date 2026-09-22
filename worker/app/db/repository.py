from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import ProcessingRecord, ProcessingStatus


@dataclass(frozen=True, slots=True)
class ClaimResult:
    claimed: bool
    record: ProcessingRecord | None


class ProcessingRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def register(
        self,
        *,
        recording_id: str,
        source_object_path: str,
        source_sha256: str,
        source_sample_rate: int,
        source_encoding: str = "IEEE_FLOAT_32",
        source_clipping_detected: bool | None = None,
    ) -> None:
        with self.session_factory.begin() as session:
            session.add(
                ProcessingRecord(
                    recording_id=recording_id,
                    source_object_path=source_object_path,
                    source_sha256=source_sha256,
                    source_sample_rate=source_sample_rate,
                    source_encoding=source_encoding,
                    source_clipping_detected=source_clipping_detected,
                    processing_status=ProcessingStatus.PENDING.value,
                )
            )

    def get(self, recording_id: str) -> ProcessingRecord | None:
        with self.session_factory() as session:
            return session.get(ProcessingRecord, recording_id)

    def claim(self, recording_id: str, lease_seconds: int = 900) -> ClaimResult:
        now = datetime.now(timezone.utc)
        stale_before = now - timedelta(seconds=lease_seconds)
        with self.session_factory.begin() as session:
            result = session.execute(
                update(ProcessingRecord)
                .where(
                    ProcessingRecord.recording_id == recording_id,
                    or_(
                        ProcessingRecord.processing_status.in_(
                            [
                                ProcessingStatus.PENDING.value,
                                ProcessingStatus.FAILED_RETRYABLE.value,
                            ]
                        ),
                        (
                            (
                                ProcessingRecord.processing_status
                                == ProcessingStatus.PROCESSING.value
                            )
                            & (ProcessingRecord.processing_started_at < stale_before)
                        ),
                    ),
                )
                .values(
                    processing_status=ProcessingStatus.PROCESSING.value,
                    processing_started_at=now,
                    last_attempt_at=now,
                    last_error_code=None,
                    derived_ready=False,
                )
            )
            claimed = isinstance(result, CursorResult) and result.rowcount == 1
        return ClaimResult(claimed=claimed, record=self.get(recording_id))

    def mark_completed(
        self,
        recording_id: str,
        *,
        derived_object_path: str,
        derived_sha256: str,
        pipeline_version: str,
        provenance: dict[str, Any],
    ) -> None:
        with self.session_factory.begin() as session:
            result = session.execute(
                update(ProcessingRecord)
                .where(
                    ProcessingRecord.recording_id == recording_id,
                    ProcessingRecord.processing_status == ProcessingStatus.PROCESSING.value,
                )
                .values(
                    processing_status=ProcessingStatus.COMPLETED.value,
                    derived_ready=True,
                    derived_object_path=derived_object_path,
                    derived_sha256=derived_sha256,
                    pipeline_version=pipeline_version,
                    processing_completed_at=datetime.now(timezone.utc),
                    last_error_code=None,
                    processing_provenance=provenance,
                )
            )
            if not isinstance(result, CursorResult) or result.rowcount != 1:
                raise RuntimeError("Processing record was not owned during completion")

    def mark_needs_review(self, recording_id: str, error_code: str) -> None:
        self._mark_failure(recording_id, ProcessingStatus.NEEDS_REVIEW, error_code, False)

    def mark_retryable(self, recording_id: str, error_code: str) -> None:
        self._mark_failure(recording_id, ProcessingStatus.FAILED_RETRYABLE, error_code, True)

    def _mark_failure(
        self,
        recording_id: str,
        status: ProcessingStatus,
        error_code: str,
        increment_retry: bool,
    ) -> None:
        values: dict[str, Any] = {
            "processing_status": status.value,
            "derived_ready": False,
            "last_error_code": error_code,
        }
        if increment_retry:
            values["retry_count"] = ProcessingRecord.retry_count + 1
        with self.session_factory.begin() as session:
            session.execute(
                update(ProcessingRecord)
                .where(ProcessingRecord.recording_id == recording_id)
                .values(**values)
            )

    def pending_ids(self, limit: int = 100) -> list[str]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(ProcessingRecord.recording_id)
                    .where(ProcessingRecord.processing_status == ProcessingStatus.PENDING.value)
                    .limit(limit)
                )
            )

    def retryable_ids(self, limit: int = 100) -> list[str]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(ProcessingRecord.recording_id)
                    .where(
                        ProcessingRecord.processing_status
                        == ProcessingStatus.FAILED_RETRYABLE.value
                    )
                    .limit(limit)
                )
            )

    def stale_processing_ids(self, lease_seconds: int, limit: int = 100) -> list[str]:
        stale_before = datetime.now(timezone.utc) - timedelta(seconds=lease_seconds)
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(ProcessingRecord.recording_id)
                    .where(
                        ProcessingRecord.processing_status == ProcessingStatus.PROCESSING.value,
                        ProcessingRecord.processing_started_at < stale_before,
                    )
                    .limit(limit)
                )
            )
