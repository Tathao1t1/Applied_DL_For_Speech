from __future__ import annotations

import hashlib
from collections.abc import AsyncIterable


class IncrementalSha256:
    def __init__(self) -> None:
        self._hasher = hashlib.sha256()

    def update(self, chunk: bytes) -> None:
        self._hasher.update(chunk)

    @property
    def hexdigest(self) -> str:
        return self._hasher.hexdigest()


async def sha256_for_chunks(chunks: AsyncIterable[bytes]) -> str:
    hasher = IncrementalSha256()
    async for chunk in chunks:
        hasher.update(chunk)
    return hasher.hexdigest
