from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

Environment = Literal["local", "test", "production"]
StorageBackend = Literal["local", "gcs"]


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    value = default if raw is None else int(raw)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _positive_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    value = default if raw is None else float(raw)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    environment: Environment = "local"
    storage_backend: StorageBackend = "local"
    storage_root: Path = Path("storage")
    gcs_bucket: str | None = None
    consent_gcs_bucket: str | None = None
    max_upload_bytes: int = 8 * 1024 * 1024
    max_block_upload_bytes: int = 128 * 1024 * 1024
    chunk_size: int = 1024 * 1024
    max_metadata_bytes: int = 128 * 1024
    max_consent_bytes: int = 4 * 1024 * 1024
    duration_tolerance_ms: float = 200.0
    max_wav_duration_ms: float = 15_600.0
    max_block_wav_duration_ms: float = 130_200.0
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)

    @classmethod
    def from_environment(cls) -> Settings:
        environment = os.getenv("ENVIRONMENT", "local")
        if environment not in {"local", "test", "production"}:
            raise ValueError("ENVIRONMENT must be local, test, or production")
        storage_backend = os.getenv("STORAGE_BACKEND", "local")
        if storage_backend not in {"local", "gcs"}:
            raise ValueError("STORAGE_BACKEND must be local or gcs")
        origins = tuple(
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
            if origin.strip()
        )
        if environment == "production" and "*" in origins:
            raise ValueError("Wildcard CORS is forbidden in production")
        gcs_bucket = os.getenv("GCS_BUCKET") or None
        if storage_backend == "gcs" and not gcs_bucket:
            raise ValueError("GCS_BUCKET is required for GCS storage")
        return cls(
            environment=cast(Environment, environment),
            storage_backend=cast(StorageBackend, storage_backend),
            storage_root=Path(os.getenv("STORAGE_ROOT", "storage")),
            gcs_bucket=gcs_bucket,
            consent_gcs_bucket=os.getenv("CONSENT_GCS_BUCKET") or None,
            max_upload_bytes=_positive_int("MAX_UPLOAD_BYTES", 8 * 1024 * 1024),
            max_block_upload_bytes=_positive_int(
                "MAX_BLOCK_UPLOAD_BYTES", 128 * 1024 * 1024
            ),
            chunk_size=_positive_int("UPLOAD_CHUNK_SIZE", 1024 * 1024),
            max_metadata_bytes=_positive_int("MAX_METADATA_BYTES", 128 * 1024),
            max_consent_bytes=_positive_int("MAX_CONSENT_BYTES", 4 * 1024 * 1024),
            duration_tolerance_ms=_positive_float("DURATION_TOLERANCE_MS", 200.0),
            max_wav_duration_ms=_positive_float("MAX_WAV_DURATION_MS", 15_600.0),
            max_block_wav_duration_ms=_positive_float(
                "MAX_BLOCK_WAV_DURATION_MS", 130_200.0
            ),
            cors_origins=origins,
        )
