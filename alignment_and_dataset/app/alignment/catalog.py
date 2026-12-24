from __future__ import annotations

import json
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.alignment.schema import ReadyRecording
from app.core.errors import ManifestError
from app.storage.base import Phase4Storage


class Phase3ReadyCatalog:
    """Read-only bridge from Phase 3 readiness to exact Phase 2 metadata objects."""

    def __init__(self, engine: Engine, storage: Phase4Storage) -> None:
        self.engine = engine
        self.storage = storage

    def select_ready(
        self, *, limit: int = 1000, exclude_ids: set[str] | None = None
    ) -> list[ReadyRecording]:
        query = text(
            "SELECT recording_id, source_sha256, derived_object_path, derived_sha256, "
            "processing_provenance FROM audio_processing_records "
            "WHERE derived_ready = true AND processing_status = 'COMPLETED' "
            "ORDER BY recording_id LIMIT :limit"
        )
        try:
            with self.engine.connect() as connection:
                rows = connection.execute(query, {"limit": limit}).mappings().all()
        except SQLAlchemyError as exc:
            raise ManifestError("Unable to query Phase 3 readiness table") from exc
        excluded = exclude_ids or set()
        records: list[ReadyRecording] = []
        for row in rows:
            identifier = str(row["recording_id"])
            if identifier in excluded:
                continue
            metadata = self.storage.resolve_phase2_metadata(identifier)
            records.append(self._combine(row, metadata))
        return records

    @staticmethod
    def _combine(row: Any, metadata: dict[str, Any]) -> ReadyRecording:
        audio = metadata.get("audio")
        qc = metadata.get("qc_metrics")
        provenance = row["processing_provenance"]
        if isinstance(provenance, str):
            provenance = json.loads(provenance)
        if not isinstance(audio, dict) or not isinstance(qc, dict):
            raise ManifestError("Phase 2 research metadata is incomplete")
        if not isinstance(provenance, dict):
            provenance = {}
        phase3_qc = provenance.get("qc", {})
        if not isinstance(phase3_qc, dict):
            phase3_qc = {}
        try:
            return ReadyRecording(
                recording_id=str(row["recording_id"]),
                speaker_id=str(metadata["speaker_id"]),
                prompt_id=str(metadata["prompt_id"]),
                derived_audio_path=str(row["derived_object_path"]),
                source_sha256=str(row["source_sha256"]),
                derived_sha256=str(row["derived_sha256"]),
                derived_ready=True,
                prompt_registry_version=(
                    str(metadata["prompt_registry_version"])
                    if metadata.get("prompt_registry_version") is not None
                    else None
                ),
                capture_qc_class=(
                    str(qc["overall_qc_class"]) if qc.get("overall_qc_class") is not None else None
                ),
                snr_db=float(qc["snr_db"]) if qc.get("snr_db") is not None else None,
                phase3_clipping=(
                    bool(phase3_qc["quantization_clipping_detected"])
                    if phase3_qc.get("quantization_clipping_detected") is not None
                    else None
                ),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ManifestError("Phase 2/3 record contract is incomplete") from exc
