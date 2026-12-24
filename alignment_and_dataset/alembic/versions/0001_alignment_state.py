"""Create Phase 4 alignment batch and record state.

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


STATUS_CHECK = (
    "status IN ('PENDING','CORPUS_READY','VALIDATING','VALIDATION_FAILED','ALIGNING',"
    "'ALIGNED','ALIGNMENT_QC_FAILED','READY_FOR_ANNOTATION','NEEDS_REVIEW')"
)


def upgrade() -> None:
    op.create_table(
        "alignment_batches",
        sa.Column("batch_id", sa.String(64), primary_key=True),
        sa.Column("phase4_pipeline_version", sa.String(64), nullable=False),
        sa.Column("prompt_registry_version", sa.String(128), nullable=False),
        sa.Column("run_mode", sa.String(16), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("expected_recordings", sa.Integer(), nullable=False),
        sa.Column("aligned_recordings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("needs_review", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("manifest", postgresql.JSONB(), nullable=False),
        sa.Column("provenance", postgresql.JSONB()),
        sa.Column("validation_summary", postgresql.JSONB()),
        sa.Column("alignment_summary", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("last_error_code", sa.String(64)),
        sa.CheckConstraint(STATUS_CHECK, name="ck_alignment_batch_status"),
    )
    op.create_index("ix_alignment_batches_status", "alignment_batches", ["status"])
    op.create_index(
        "ix_alignment_batches_phase4_pipeline_version",
        "alignment_batches",
        ["phase4_pipeline_version"],
    )
    op.create_table(
        "alignment_records",
        sa.Column(
            "batch_id",
            sa.String(64),
            sa.ForeignKey("alignment_batches.batch_id"),
            primary_key=True,
        ),
        sa.Column("recording_id", sa.String(36), primary_key=True),
        sa.Column("speaker_id", sa.String(80), nullable=False),
        sa.Column("prompt_id", sa.String(128), nullable=False),
        sa.Column("canonical_text", sa.Text(), nullable=False),
        sa.Column("derived_object_path", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("derived_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("textgrid_object_path", sa.Text()),
        sa.Column("textgrid_sha256", sa.String(64)),
        sa.Column("parsed_alignment", postgresql.JSONB()),
        sa.Column("failure_code", sa.String(64)),
        sa.Column("sample_rate", sa.Integer(), nullable=False, server_default="16000"),
        sa.Column("capture_qc_class", sa.String(32)),
        sa.Column("snr_db", sa.Float()),
        sa.Column("phase3_clipping", sa.Boolean()),
        sa.CheckConstraint(STATUS_CHECK, name="ck_alignment_record_status"),
    )
    op.create_index("ix_alignment_records_status", "alignment_records", ["status"])


def downgrade() -> None:
    op.drop_index("ix_alignment_records_status")
    op.drop_table("alignment_records")
    op.drop_index("ix_alignment_batches_phase4_pipeline_version")
    op.drop_index("ix_alignment_batches_status")
    op.drop_table("alignment_batches")
