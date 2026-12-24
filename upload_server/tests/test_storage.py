from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.core.errors import StorageError
from app.storage.local import LocalResearchStorage
from tests.conftest import post_upload


async def one_chunk(value: bytes) -> AsyncIterator[bytes]:
    yield value


@pytest.mark.asyncio
async def test_local_commit_rolls_back_if_second_move_fails(
    storage: LocalResearchStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recording_id = "550e8400-e29b-41d4-a716-446655440000"
    staged = await storage.stage_audio(recording_id, one_chunk(b"audio"))
    real_replace = os.replace
    call_count = 0

    def failing_replace(source: Path, destination: Path) -> None:
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise OSError("simulated metadata move failure")
        real_replace(source, destination)

    monkeypatch.setattr(os, "replace", failing_replace)
    with pytest.raises(StorageError):
        await storage.commit(staged, b"{}", None)
    assert not list(storage.raw_master.iterdir())


@pytest.mark.asyncio
async def test_ten_simultaneous_uploads_commit_unique_records(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    responses = await asyncio.gather(
        *[
            post_upload(
                client,
                wav_factory(),
                metadata_factory(),
                headers={"Idempotency-Key": f"concurrent-{index:02d}"},
            )
            for index in range(10)
        ]
    )
    assert {response.status_code for response in responses} == {201}
    assert len(list(storage.raw_master.glob("*.wav"))) == 10
    assert len(list(storage.raw_master.glob("*.json"))) == 10


@pytest.mark.asyncio
async def test_idempotency_key_does_not_duplicate_a_committed_record(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    headers = {"Idempotency-Key": "stable-upload-key"}
    first = await post_upload(client, wav_factory(), metadata_factory(), headers=headers)
    second = await post_upload(client, wav_factory(), metadata_factory(), headers=headers)
    assert first.status_code == second.status_code == 201
    assert len(list(storage.raw_master.glob("*.wav"))) == 1
    assert len(list(storage.raw_master.glob("*.json"))) == 1
