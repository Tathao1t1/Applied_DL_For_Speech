from __future__ import annotations

import uuid

from app.alignment.schema import AlignmentManifest, ManifestRecording, ReadyRecording
from app.core.errors import DerivedNotReadyError, ManifestError
from app.prompts.registry import PromptRegistry


def new_batch_id() -> str:
    return f"ALIGN_{uuid.uuid4().hex.upper()}"


def build_manifest(
    records: list[ReadyRecording],
    registry: PromptRegistry,
    pipeline_version: str,
    batch_id: str | None = None,
) -> AlignmentManifest:
    if not records:
        raise ManifestError("Batch has no recordings")
    identifiers = [record.recording_id for record in records]
    if len(identifiers) != len(set(identifiers)):
        raise ManifestError("Duplicate recording_id")
    manifest_records: list[ManifestRecording] = []
    for record in sorted(records, key=lambda item: item.recording_id):
        if not record.derived_ready:
            raise DerivedNotReadyError(record.recording_id)
        if not all(
            (
                record.recording_id,
                record.speaker_id,
                record.prompt_id,
                record.derived_audio_path,
                record.source_sha256,
                record.derived_sha256,
            )
        ):
            raise ManifestError("Required recording field is missing")
        if (
            record.prompt_registry_version is not None
            and record.prompt_registry_version != registry.version
        ):
            raise ManifestError(
                "Recording prompt registry version does not match alignment registry"
            )
        prompt = registry.resolve(record.prompt_id)
        manifest_records.append(
            ManifestRecording(
                recording_id=record.recording_id,
                speaker_id=record.speaker_id,
                prompt_id=record.prompt_id,
                canonical_text=prompt.canonical_text,
                derived_audio_path=record.derived_audio_path,
                source_sha256=record.source_sha256,
                derived_sha256=record.derived_sha256,
                derived_ready=True,
                capture_qc_class=record.capture_qc_class,
                snr_db=record.snr_db,
                phase3_clipping=record.phase3_clipping,
            )
        )
    return AlignmentManifest(
        batch_id=batch_id or new_batch_id(),
        phase4_pipeline_version=pipeline_version,
        prompt_registry_version=registry.version,
        recordings=tuple(manifest_records),
    )
