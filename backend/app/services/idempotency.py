from __future__ import annotations

import asyncio
import hashlib
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.core.errors import IdempotencyKeyError

_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{8,128}$")


def idempotency_digest(key: str | None) -> str | None:
    if key is None:
        return None
    if not _KEY_PATTERN.fullmatch(key):
        raise IdempotencyKeyError()
    return hashlib.sha256(key.encode("ascii")).hexdigest()


class IdempotencyCoordinator:
    """Serializes matching keys in one process; storage markers survive restarts."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._guard = asyncio.Lock()

    @asynccontextmanager
    async def hold(self, digest: str | None) -> AsyncIterator[None]:
        if digest is None:
            yield
            return
        async with self._guard:
            lock = self._locks.setdefault(digest, asyncio.Lock())
        async with lock:
            yield
