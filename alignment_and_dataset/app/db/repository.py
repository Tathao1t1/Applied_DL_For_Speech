from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.alignment.schema import AlignmentManifest
from app.db.models import AlignmentBatch, AlignmentRecord, AlignmentStatus


class AlignmentRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def create_batch(self, manifest: AlignmentManifest, run_mode: str) -> None:
        with self.session_factory.begin() as session:
            session.add(
                AlignmentBatch(
                    batch_id=manifest.batch_id,
                    phase4_pipeline_version=manifest.phase4_pipeline_version,
                    prompt_registry_version=manifest.prompt_registry_version,
                    run_mode=run_mode,
                    status=AlignmentStatus.PENDING.value,
                    expected_recordings=len(manifest.recordings),
                    manifest=manifest.to_dict(),
                    created_at=datetime.now(timezone.utc),
                )
            )
            session.add_all(
                [
                    AlignmentRecord(
                        batch_id=manifest.batch_id,
                        recording_id=record.recording_id,
                        speaker_id=record.speaker_id,
                        prompt_id=record.prompt_id,
                        canonical_text=record.canonical_text,
                        derived_object_path=record.derived_audio_path,
                        source_sha256=record.source_sha256,
                        derived_sha256=record.derived_sha256,
                        status=AlignmentStatus.PENDING.value,
                        capture_qc_class=record.capture_qc_class,
                        snr_db=record.snr_db,
                        phase3_clipping=record.phase3_clipping,
                    )
                    for record in manifest.recordings
                ]
            )

    def set_batch_status(
        self,
        batch_id: str,
        status: AlignmentStatus,
        *,
        error_code: str | None = None,
        values: dict[str, Any] | None = None,
    ) -> None:
        updates: dict[str, Any] = {"status": status.value, "last_error_code": error_code}
        updates.update(values or {})
        if status == AlignmentStatus.READY_FOR_ANNOTATION:
            updates["completed_at"] = datetime.now(timezone.utc)
        with self.session_factory.begin() as session:
            session.execute(
                update(AlignmentBatch).where(AlignmentBatch.batch_id == batch_id).values(**updates)
            )

    def set_all_record_status(
        self,
        batch_id: str,
        status: AlignmentStatus,
        *,
        failure_code: str | None = None,
    ) -> None:
        with self.session_factory.begin() as session:
            session.execute(
                update(AlignmentRecord)
                .where(AlignmentRecord.batch_id == batch_id)
                .values(status=status.value, failure_code=failure_code)
            )

    def complete_record(
        self,
        batch_id: str,
        recording_id: str,
        *,
        textgrid_object_path: str,
        textgrid_sha256: str,
        parsed_alignment: dict[str, Any],
    ) -> None:
        with self.session_factory.begin() as session:
            session.execute(
                update(AlignmentRecord)
                .where(
                    AlignmentRecord.batch_id == batch_id,
                    AlignmentRecord.recording_id == recording_id,
                )
                .values(
                    status=AlignmentStatus.READY_FOR_ANNOTATION.value,
                    textgrid_object_path=textgrid_object_path,
                    textgrid_sha256=textgrid_sha256,
                    parsed_alignment=parsed_alignment,
                    failure_code=None,
                )
            )

    def fail_record(self, batch_id: str, recording_id: str, code: str) -> None:
        with self.session_factory.begin() as session:
            session.execute(
                update(AlignmentRecord)
                .where(
                    AlignmentRecord.batch_id == batch_id,
                    AlignmentRecord.recording_id == recording_id,
                )
                .values(status=AlignmentStatus.NEEDS_REVIEW.value, failure_code=code)
            )

    def records(self, batch_id: str) -> list[AlignmentRecord]:
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(AlignmentRecord)
                    .where(AlignmentRecord.batch_id == batch_id)
                    .order_by(AlignmentRecord.recording_id)
                )
            )

    def batch(self, batch_id: str) -> AlignmentBatch | None:
        with self.session_factory() as session:
            return session.get(AlignmentBatch, batch_id)

    def previously_ready_ids(self, pipeline_version: str) -> set[str]:
        with self.session_factory() as session:
            return set(
                session.scalars(
                    select(AlignmentRecord.recording_id)
                    .join(AlignmentBatch, AlignmentBatch.batch_id == AlignmentRecord.batch_id)
                    .where(
                        AlignmentBatch.phase4_pipeline_version == pipeline_version,
                        AlignmentRecord.status == AlignmentStatus.READY_FOR_ANNOTATION.value,
                    )
                )
            )
