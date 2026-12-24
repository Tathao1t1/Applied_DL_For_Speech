from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

RunMode = Literal["development", "production"]
StorageBackend = Literal["local", "gcs"]


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name, str(default)).strip().lower()
    if value not in {"true", "false", "1", "0"}:
        raise ValueError(f"{name} must be true or false")
    return value in {"true", "1"}


@dataclass(frozen=True, slots=True)
class Settings:
    phase4_pipeline_version: str = "phase4-1.0.0"
    prompt_registry_path: Path = Path("config/prompt_registry.reference.json")
    prompt_registry_ready: bool = False
    mfa_executable: str = "mfa"
    mfa_dictionary: str = "english_us_arpa"
    mfa_acoustic_model: str = "english_us_arpa"
    mfa_config_path: Path | None = None
    mfa_validate_timeout_seconds: int = 1800
    mfa_align_timeout_seconds: int = 3600
    textgrid_time_tolerance_seconds: float = 0.01
    word_tier_aliases: tuple[str, ...] = ("words", "word")
    phone_tier_aliases: tuple[str, ...] = ("phones", "phone")
    database_url: str = "sqlite:///phase4.db"
    phase2_metadata_root: Path = Path("../upload_server/storage/RAW_MASTER")
    alignment_storage_root: Path = Path("storage/ALIGNMENT_RUNS")
    mfa_temp_root: Path | None = None
    dataset_output_root: Path = Path("storage/datasets")
    storage_backend: StorageBackend = "local"
    gcs_phase2_bucket: str | None = None
    gcs_alignment_bucket: str | None = None
    split_random_seed: int = 42
    checksum_chunk_size: int = 1024 * 1024

    @classmethod
    def from_environment(cls) -> Settings:
        backend = os.getenv("STORAGE_BACKEND", "local")
        if backend not in {"local", "gcs"}:
            raise ValueError("STORAGE_BACKEND must be local or gcs")
        config_path = os.getenv("MFA_CONFIG_PATH")
        temp_root = os.getenv("MFA_TEMP_ROOT")
        settings = cls(
            phase4_pipeline_version=os.getenv("PHASE4_PIPELINE_VERSION", "phase4-1.0.0"),
            prompt_registry_path=Path(
                os.getenv("PROMPT_REGISTRY_PATH", "config/prompt_registry.reference.json")
            ),
            prompt_registry_ready=_bool_env("PROMPT_REGISTRY_READY"),
            mfa_executable=os.getenv("MFA_EXECUTABLE", "mfa"),
            mfa_dictionary=os.getenv("MFA_DICTIONARY", "english_us_arpa"),
            mfa_acoustic_model=os.getenv("MFA_ACOUSTIC_MODEL", "english_us_arpa"),
            mfa_config_path=Path(config_path) if config_path else None,
            mfa_validate_timeout_seconds=int(os.getenv("MFA_VALIDATE_TIMEOUT_SECONDS", "1800")),
            mfa_align_timeout_seconds=int(os.getenv("MFA_ALIGN_TIMEOUT_SECONDS", "3600")),
            textgrid_time_tolerance_seconds=float(
                os.getenv("TEXTGRID_TIME_TOLERANCE_SECONDS", "0.01")
            ),
            database_url=os.getenv("DATABASE_URL", "sqlite:///phase4.db"),
            phase2_metadata_root=Path(
                os.getenv("PHASE2_METADATA_ROOT", "../upload_server/storage/RAW_MASTER")
            ),
            alignment_storage_root=Path(
                os.getenv("ALIGNMENT_STORAGE_ROOT", "storage/ALIGNMENT_RUNS")
            ),
            mfa_temp_root=Path(temp_root) if temp_root else None,
            dataset_output_root=Path(os.getenv("DATASET_OUTPUT_ROOT", "storage/datasets")),
            storage_backend=cast(StorageBackend, backend),
            gcs_phase2_bucket=os.getenv("GCS_PHASE2_BUCKET"),
            gcs_alignment_bucket=os.getenv("GCS_ALIGNMENT_BUCKET"),
            split_random_seed=int(os.getenv("SPLIT_RANDOM_SEED", "42")),
        )
        if settings.storage_backend == "gcs" and not (
            settings.gcs_phase2_bucket and settings.gcs_alignment_bucket
        ):
            raise ValueError("GCS phase2 and alignment buckets are required")
        if settings.mfa_validate_timeout_seconds <= 0 or settings.mfa_align_timeout_seconds <= 0:
            raise ValueError("MFA timeouts must be positive")
        return settings
