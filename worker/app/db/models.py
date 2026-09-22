from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ProcessingStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED_RETRYABLE = "FAILED_RETRYABLE"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class ProcessingRecord(Base):
    __tablename__ = "audio_processing_records"
    __table_args__ = (
        CheckConstraint(
            "processing_status IN "
            "('PENDING','PROCESSING','COMPLETED','FAILED_RETRYABLE','NEEDS_REVIEW')",
            name="ck_processing_status",
        ),
    )

    recording_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_object_path: Mapped[str] = mapped_column(Text, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_sample_rate: Mapped[int] = mapped_column(Integer, nullable=False)
    source_encoding: Mapped[str] = mapped_column(String(32), nullable=False)
    source_clipping_detected: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProcessingStatus.PENDING.value, index=True
    )
    derived_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    derived_object_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    derived_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pipeline_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_provenance: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=True
    )
