from __future__ import annotations

from app.db.repository import ProcessingRepository


def register_committed_master(
    repository: ProcessingRepository,
    *,
    recording_id: str,
    source_object_path: str,
    source_sha256: str,
    source_sample_rate: int,
    source_encoding: str = "IEEE_FLOAT_32",
    source_clipping_detected: bool | None = None,
) -> None:
    """Register only after Phase 2 has durably committed its immutable master."""
    repository.register(
        recording_id=recording_id,
        source_object_path=source_object_path,
        source_sha256=source_sha256,
        source_sample_rate=source_sample_rate,
        source_encoding=source_encoding,
        source_clipping_detected=source_clipping_detected,
    )


def enqueue_after_commit(recording_id: str) -> None:
    """Queue after DB commit; a broker failure leaves the authoritative row PENDING."""
    from app.tasks.audio_processing import process_recording

    process_recording.delay(recording_id)
