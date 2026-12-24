"""Create authoritative Phase 3 processing records.

Revision ID: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audio_processing_records",
        sa.Column("recording_id", sa.String(36), primary_key=True),
        sa.Column("source_object_path", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("source_sample_rate", sa.Integer(), nullable=False),
        sa.Column("source_encoding", sa.String(32), nullable=False),
        sa.Column("source_clipping_detected", sa.Boolean(), nullable=True),
        sa.Column("processing_status", sa.String(32), nullable=False),
        sa.Column("derived_ready", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("derived_object_path", sa.Text(), nullable=True),
        sa.Column("derived_sha256", sa.String(64), nullable=True),
        sa.Column("pipeline_version", sa.String(64), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processing_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.Column("processing_provenance", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint(
            "processing_status IN "
            "('PENDING','PROCESSING','COMPLETED','FAILED_RETRYABLE','NEEDS_REVIEW')",
            name="ck_processing_status",
        ),
    )
    op.create_index(
        "ix_audio_processing_records_processing_status",
        "audio_processing_records",
        ["processing_status"],
    )


def downgrade() -> None:
    op.drop_index("ix_audio_processing_records_processing_status")
    op.drop_table("audio_processing_records")
