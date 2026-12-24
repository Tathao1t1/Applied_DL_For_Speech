from __future__ import annotations

from collections.abc import AsyncIterable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StagedAudio:
    recording_id: str
    locator: str


class ResearchStorage(Protocol):
    async def stage_audio(self, recording_id: str, chunks: AsyncIterable[bytes]) -> StagedAudio: ...

    async def commit(
        self,
        staged: StagedAudio,
        metadata_json: bytes,
        idempotency_digest: str | None,
    ) -> None: ...

    async def cleanup(self, recording_id: str) -> None: ...

    async def idempotency_committed(self, digest: str) -> bool: ...

    async def store_consent(self, speaker_id: str, consent_id: str, record_json: bytes) -> None:
        """Write-once store for encrypted consent records, kept apart from RAW_MASTER."""
        ...
