from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.main import create_app
from app.storage.local import LocalResearchStorage
from tests.conftest import post_upload


async def configured_client(
    tmp_path: Path,
    max_bytes: int,
) -> tuple[httpx.AsyncClient, LocalResearchStorage]:
    storage = LocalResearchStorage(tmp_path / f"storage-{max_bytes}")
    settings = Settings(
        environment="test",
        storage_root=storage.root,
        max_upload_bytes=max_bytes,
        chunk_size=97,
    )
    app = create_app(settings=settings, storage=storage)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ), storage


@pytest.mark.asyncio
@pytest.mark.parametrize("limit_delta", [1, 0])
async def test_below_and_exact_size_limit_are_accepted(
    tmp_path: Path,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
    limit_delta: int,
) -> None:
    wav = wav_factory()
    client, _ = await configured_client(tmp_path, len(wav) + limit_delta)
    async with client:
        response = await post_upload(client, wav, metadata_factory())
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_above_size_limit_is_413_and_commits_nothing(
    tmp_path: Path,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    wav = wav_factory()
    client, storage = await configured_client(tmp_path, len(wav) - 1)
    async with client:
        response = await post_upload(client, wav, metadata_factory())
    assert response.status_code == 413
    assert not list(storage.raw_master.iterdir())
    assert not list(storage.staging.iterdir())
