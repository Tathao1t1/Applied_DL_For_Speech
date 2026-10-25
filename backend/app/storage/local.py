from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterable
from pathlib import Path

from app.core.errors import ConsentConflictError, StorageError
from app.storage.base import StagedAudio


class LocalResearchStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.staging = self.root / "STAGING"
        self.raw_master = self.root / "RAW_MASTER"
        self.idempotency = self.root / "IDEMPOTENCY"
        self.consent = self.root / "CONSENT"
        for directory in (self.staging, self.raw_master, self.idempotency, self.consent):
            directory.mkdir(parents=True, exist_ok=True)

    async def stage_audio(self, recording_id: str, chunks: AsyncIterable[bytes]) -> StagedAudio:
        path = self.staging / f"{recording_id}.wav"
        try:
            file_handle = await asyncio.to_thread(path.open, "xb")
            try:
                async for chunk in chunks:
                    await asyncio.to_thread(file_handle.write, chunk)
                await asyncio.to_thread(file_handle.flush)
                await asyncio.to_thread(os.fsync, file_handle.fileno())
            finally:
                await asyncio.to_thread(file_handle.close)
        except Exception:
            await asyncio.to_thread(path.unlink, missing_ok=True)
            raise
        return StagedAudio(recording_id=recording_id, locator=str(path))

    async def commit(
        self,
        staged: StagedAudio,
        metadata_json: bytes,
        idempotency_digest: str | None,
    ) -> None:
        stage_audio = Path(staged.locator)
        stage_metadata = self.staging / f"{staged.recording_id}.json"
        stage_marker = (
            self.staging / f"{staged.recording_id}.idempotency" if idempotency_digest else None
        )
        final_audio = self.raw_master / f"{staged.recording_id}.wav"
        final_metadata = self.raw_master / f"{staged.recording_id}.json"
        final_marker = self.idempotency / idempotency_digest if idempotency_digest else None
        moved: list[Path] = []
        try:
            await asyncio.to_thread(self._write_exclusive, stage_metadata, metadata_json)
            if stage_marker is not None:
                await asyncio.to_thread(self._write_exclusive, stage_marker, b"accepted\n")
            if (
                final_audio.exists()
                or final_metadata.exists()
                or (final_marker and final_marker.exists())
            ):
                raise FileExistsError("Immutable destination already exists")
            await asyncio.to_thread(os.replace, stage_audio, final_audio)
            moved.append(final_audio)
            await asyncio.to_thread(os.replace, stage_metadata, final_metadata)
            moved.append(final_metadata)
            if stage_marker is not None and final_marker is not None:
                await asyncio.to_thread(os.replace, stage_marker, final_marker)
                moved.append(final_marker)
            await asyncio.to_thread(os.chmod, final_audio, 0o440)
            await asyncio.to_thread(os.chmod, final_metadata, 0o440)
            await asyncio.to_thread(self._fsync_directory, self.raw_master)
            if final_marker is not None:
                await asyncio.to_thread(self._fsync_directory, self.idempotency)
        except Exception as exc:
            for path in reversed(moved):
                await asyncio.to_thread(path.unlink, missing_ok=True)
            await asyncio.to_thread(stage_metadata.unlink, missing_ok=True)
            if stage_marker is not None:
                await asyncio.to_thread(stage_marker.unlink, missing_ok=True)
            raise StorageError("Local atomic commit failed") from exc

    async def cleanup(self, recording_id: str) -> None:
        for suffix in (".wav", ".json", ".idempotency"):
            await asyncio.to_thread(
                (self.staging / f"{recording_id}{suffix}").unlink,
                missing_ok=True,
            )

    async def idempotency_committed(self, digest: str) -> bool:
        return await asyncio.to_thread((self.idempotency / digest).is_file)

    async def store_consent(self, speaker_id: str, consent_id: str, record_json: bytes) -> None:
        directory = self.consent / speaker_id
        path = directory / f"{consent_id}.json"
        try:
            await asyncio.to_thread(directory.mkdir, exist_ok=True)
            await asyncio.to_thread(self._write_exclusive, path, record_json)
        except FileExistsError as exc:
            raise ConsentConflictError() from exc
        except Exception as exc:
            raise StorageError("Local consent write failed") from exc
        await asyncio.to_thread(os.chmod, path, 0o440)
        await asyncio.to_thread(self._fsync_directory, directory)

    @staticmethod
    def _write_exclusive(path: Path, content: bytes) -> None:
        with path.open("xb") as file_handle:
            file_handle.write(content)
            file_handle.flush()
            os.fsync(file_handle.fileno())

    @staticmethod
    def _fsync_directory(directory: Path) -> None:
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
