from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class AlignmentStatus(str, enum.Enum):
    PENDING = "PENDING"
    CORPUS_READY = "CORPUS_READY"
    VALIDATING = "VALIDATING"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    ALIGNING = "ALIGNING"
    ALIGNED = "ALIGNED"
    ALIGNMENT_QC_FAILED = "ALIGNMENT_QC_FAILED"
    READY_FOR_ANNOTATION = "READY_FOR_ANNOTATION"
    NEEDS_REVIEW = "NEEDS_REVIEW"


STATUS_CHECK = (
    "status IN ('PENDING','CORPUS_READY','VALIDATING','VALIDATION_FAILED','ALIGNING',"
    "'ALIGNED','ALIGNMENT_QC_FAILED','READY_FOR_ANNOTATION','NEEDS_REVIEW')"
)


class AlignmentBatch(Base):
    __tablename__ = "alignment_batches"
    __table_args__ = (CheckConstraint(STATUS_CHECK, name="ck_alignment_batch_status"),)

    batch_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    phase4_pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    prompt_registry_version: Mapped[str] = mapped_column(String(128), nullable=False)
    run_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    expected_recordings: Mapped[int] = mapped_column(Integer, nullable=False)
    aligned_recordings: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    needs_review: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    manifest: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False
    )
    provenance: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql")
    )
    validation_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql")
    )
    alignment_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))


class AlignmentRecord(Base):
    __tablename__ = "alignment_records"
    __table_args__ = (CheckConstraint(STATUS_CHECK, name="ck_alignment_record_status"),)

    batch_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("alignment_batches.batch_id"), primary_key=True
    )
    recording_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    speaker_id: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_id: Mapped[str] = mapped_column(String(128), nullable=False)
    canonical_text: Mapped[str] = mapped_column(Text, nullable=False)
    derived_object_path: Mapped[str] = mapped_column(Text, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    derived_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    textgrid_object_path: Mapped[str | None] = mapped_column(Text)
    textgrid_sha256: Mapped[str | None] = mapped_column(String(64))
    parsed_alignment: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql")
    )
    failure_code: Mapped[str | None] = mapped_column(String(64))
    sample_rate: Mapped[int] = mapped_column(Integer, nullable=False, default=16_000)
    capture_qc_class: Mapped[str | None] = mapped_column(String(32))
    snr_db: Mapped[float | None]
    phase3_clipping: Mapped[bool | None] = mapped_column(Boolean)
