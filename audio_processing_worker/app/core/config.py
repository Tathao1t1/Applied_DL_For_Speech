from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

StorageBackend = Literal["local", "gcs"]


@dataclass(frozen=True, slots=True)
class Settings:
    target_sample_rate: int = 16_000
    resample_window: str = "kaiser"
    resample_kaiser_beta: float = 5.0
    resample_padtype: str = "constant"
    pipeline_version: str = "phase3-1.0.0"
    max_duration_seconds: float = 16.0
    output_frame_tolerance: int = 1
    duration_tolerance_seconds: float = 0.05
    significant_clip_count: int = 100
    checksum_chunk_size: int = 1024 * 1024
    processing_lease_seconds: int = 900
    redis_visibility_timeout_seconds: int = 3600
    database_url: str = "sqlite:///phase3.db"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    storage_backend: StorageBackend = "local"
    local_raw_master_root: Path = Path("../upload_server/storage/RAW_MASTER")
    local_derived_root: Path = Path("storage/DERIVED_16K")
    gcs_raw_bucket: str | None = None
    gcs_derived_bucket: str | None = None

    @classmethod
    def from_environment(cls) -> Settings:
        backend = os.getenv("STORAGE_BACKEND", "local")
        if backend not in {"local", "gcs"}:
            raise ValueError("STORAGE_BACKEND must be local or gcs")
        settings = cls(
            target_sample_rate=int(os.getenv("TARGET_SAMPLE_RATE", "16000")),
            resample_window=os.getenv("RESAMPLE_WINDOW", "kaiser"),
            resample_kaiser_beta=float(os.getenv("RESAMPLE_KAISER_BETA", "5.0")),
            resample_padtype=os.getenv("RESAMPLE_PADTYPE", "constant"),
            pipeline_version=os.getenv("PIPELINE_VERSION", "phase3-1.0.0"),
            max_duration_seconds=float(os.getenv("MAX_DURATION_SECONDS", "16.0")),
            output_frame_tolerance=int(os.getenv("OUTPUT_FRAME_TOLERANCE", "1")),
            duration_tolerance_seconds=float(os.getenv("DURATION_TOLERANCE_SECONDS", "0.05")),
            significant_clip_count=int(os.getenv("SIGNIFICANT_CLIP_COUNT", "100")),
            checksum_chunk_size=int(os.getenv("CHECKSUM_CHUNK_SIZE", str(1024 * 1024))),
            processing_lease_seconds=int(os.getenv("PROCESSING_LEASE_SECONDS", "900")),
            redis_visibility_timeout_seconds=int(
                os.getenv("REDIS_VISIBILITY_TIMEOUT_SECONDS", "3600")
            ),
            database_url=os.getenv("DATABASE_URL", "sqlite:///phase3.db"),
            celery_broker_url=os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0"),
            celery_result_backend=os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1"),
            storage_backend=cast(StorageBackend, backend),
            local_raw_master_root=Path(
                os.getenv("LOCAL_RAW_MASTER_ROOT", "../upload_server/storage/RAW_MASTER")
            ),
            local_derived_root=Path(os.getenv("LOCAL_DERIVED_ROOT", "storage/DERIVED_16K")),
            gcs_raw_bucket=os.getenv("GCS_RAW_BUCKET"),
            gcs_derived_bucket=os.getenv("GCS_DERIVED_BUCKET"),
        )
        if settings.target_sample_rate != 16_000:
            raise ValueError("Phase 3 target sample rate is fixed at 16000")
        if settings.resample_window != "kaiser":
            raise ValueError("Phase 3 pipeline phase3-1.0.0 requires the Kaiser window")
        if settings.processing_lease_seconds <= 0:
            raise ValueError("PROCESSING_LEASE_SECONDS must be positive")
        if settings.storage_backend == "gcs" and not (
            settings.gcs_raw_bucket and settings.gcs_derived_bucket
        ):
            raise ValueError("Both GCS bucket settings are required")
        return settings
