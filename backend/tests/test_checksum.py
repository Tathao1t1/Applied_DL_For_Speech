from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest

from app.services.checksum import sha256_for_chunks
from app.storage.local import LocalResearchStorage
from tests.conftest import post_upload


async def chunks(value: bytes, chunk_size: int) -> AsyncIterator[bytes]:
    for offset in range(0, len(value), chunk_size):
        yield value[offset : offset + chunk_size]


@pytest.mark.asyncio
async def test_checksum_is_independent_of_chunk_size() -> None:
    value = b"known fixture" * 10_000
    expected = hashlib.sha256(value).hexdigest()
    assert await sha256_for_chunks(chunks(value, 1)) == expected
    assert await sha256_for_chunks(chunks(value, 1_024)) == expected
    assert await sha256_for_chunks(chunks(value, len(value))) == expected


@pytest.mark.asyncio
async def test_master_checksum_is_saved(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    wav = wav_factory()
    response = await post_upload(client, wav, metadata_factory())
    assert response.status_code == 201
    saved = json.loads(next(storage.raw_master.glob("*.json")).read_text())
    assert next(storage.raw_master.glob("*.wav")).read_bytes() == wav
    assert saved["audio"]["sha256"] == hashlib.sha256(wav).hexdigest()
    assert saved["audio"]["size_bytes"] == len(wav)
