from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.services.checksum import sha256_file


def _reference(reference: str) -> dict[str, str | None]:
    path = Path(reference)
    checksum: str | None = None
    kind = "managed_model_name"
    if path.is_file():
        checksum = sha256_file(path)
        kind = "custom_file"
    elif path.is_dir():
        digest = hashlib.sha256()
        for child in sorted(item for item in path.rglob("*") if item.is_file()):
            digest.update(str(child.relative_to(path)).encode())
            digest.update(sha256_file(child).encode())
        checksum = digest.hexdigest()
        kind = "custom_directory"
    return {"reference": reference, "kind": kind, "sha256": checksum}


def build_batch_provenance(
    *,
    settings: Settings,
    batch_id: str,
    registry_version: str,
    mfa_version: str,
    recording_count: int,
    speaker_count: int,
) -> dict[str, Any]:
    config_checksum = (
        sha256_file(settings.mfa_config_path)
        if settings.mfa_config_path is not None and settings.mfa_config_path.is_file()
        else None
    )
    return {
        "batch_id": batch_id,
        "phase4_pipeline_version": settings.phase4_pipeline_version,
        "prompt_registry": {"version": registry_version},
        "mfa": {
            "version": mfa_version,
            "dictionary": _reference(settings.mfa_dictionary),
            "acoustic_model": _reference(settings.mfa_acoustic_model),
            "config_path": str(settings.mfa_config_path) if settings.mfa_config_path else None,
            "config_sha256": config_checksum,
        },
        "input": {"recording_count": recording_count, "speaker_count": speaker_count},
        "alignment_interpretation": "machine_generated_boundaries_not_gold_error_labels",
    }
