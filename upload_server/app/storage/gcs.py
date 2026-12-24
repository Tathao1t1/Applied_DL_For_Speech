from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterable
from typing import Any

from app.core.errors import ConsentConflictError, StorageError
from app.storage.base import StagedAudio

logger = logging.getLogger("capt.ingestion")


class GCSResearchStorage:
    """Private-bucket adapter. Metadata creation is the research-record commit marker."""

    def __init__(
        self,
        bucket_name: str,
        client: Any | None = None,
        consent_bucket_name: str | None = None,
    ) -> None:
        if client is None:
            try:
                from google.cloud import storage
            except ImportError as exc:  # pragma: no cover - optional production extra
                raise RuntimeError("Install the 'gcs' dependency extra for GCS storage") from exc
            client = storage.Client()
        self._client = client
        self._bucket = self._client.bucket(bucket_name)
        # A separate bucket keeps the encrypted name/code key apart from the audio entirely.
        self._consent_bucket = (
            self._client.bucket(consent_bucket_name) if consent_bucket_name else self._bucket
        )

    async def stage_audio(self, recording_id: str, chunks: AsyncIterable[bytes]) -> StagedAudio:
        name = f"STAGING/{recording_id}.wav"
        blob = self._bucket.blob(name, chunk_size=1024 * 1024)
        writer = None
        try:
            writer = await asyncio.to_thread(blob.open, "wb", if_generation_match=0)
            async for chunk in chunks:
                await asyncio.to_thread(writer.write, chunk)
            await asyncio.to_thread(writer.close)
        except Exception:
            if writer is not None:
                try:
                    await asyncio.to_thread(writer.close)
                except Exception:
                    logger.warning("gcs_staging_writer_cleanup_failed")
            try:
                await asyncio.to_thread(blob.delete)
            except Exception:
                logger.warning("gcs_staging_object_cleanup_failed")
            raise
        return StagedAudio(recording_id=recording_id, locator=name)

    async def commit(
        self,
        staged: StagedAudio,
        metadata_json: bytes,
        idempotency_digest: str | None,
    ) -> None:
        stage_audio = self._bucket.blob(staged.locator)
        stage_metadata = self._bucket.blob(f"STAGING/{staged.recording_id}.json")
        final_audio_name = f"RAW_MASTER/{staged.recording_id}.wav"
        final_metadata_name = f"RAW_MASTER/{staged.recording_id}.json"
        created: list[Any] = []
        try:
            await asyncio.to_thread(
                stage_metadata.upload_from_string,
                metadata_json,
                content_type="application/json",
                if_generation_match=0,
            )
            final_audio = await asyncio.to_thread(
                self._bucket.copy_blob,
                stage_audio,
                self._bucket,
                final_audio_name,
                if_generation_match=0,
            )
            created.append(final_audio)
            final_metadata = await asyncio.to_thread(
                self._bucket.copy_blob,
                stage_metadata,
                self._bucket,
                final_metadata_name,
                if_generation_match=0,
            )
            created.append(final_metadata)
            if idempotency_digest:
                marker = self._bucket.blob(f"IDEMPOTENCY/{idempotency_digest}")
                await asyncio.to_thread(
                    marker.upload_from_string,
                    b"accepted\n",
                    content_type="text/plain",
                    if_generation_match=0,
                )
                created.append(marker)
        except Exception as exc:
            for blob in reversed(created):
                try:
                    await asyncio.to_thread(blob.delete)
                except Exception:
                    logger.warning("gcs_partial_commit_cleanup_failed")
            raise StorageError("GCS commit failed") from exc
        finally:
            await self.cleanup(staged.recording_id)

    async def cleanup(self, recording_id: str) -> None:
        for name in (f"STAGING/{recording_id}.wav", f"STAGING/{recording_id}.json"):
            blob = self._bucket.blob(name)
            try:
                await asyncio.to_thread(blob.delete)
            except Exception:
                logger.warning("gcs_staging_object_cleanup_failed")

    async def idempotency_committed(self, digest: str) -> bool:
        blob = self._bucket.blob(f"IDEMPOTENCY/{digest}")
        return bool(await asyncio.to_thread(blob.exists))

    async def store_consent(self, speaker_id: str, consent_id: str, record_json: bytes) -> None:
        blob = self._consent_bucket.blob(f"CONSENT/{speaker_id}/{consent_id}.json")
        try:
            await asyncio.to_thread(
                blob.upload_from_string,
                record_json,
                content_type="application/json",
                if_generation_match=0,
            )
        except Exception as exc:
            if type(exc).__name__ == "PreconditionFailed":
                raise ConsentConflictError() from exc
            raise StorageError("GCS consent write failed") from exc
