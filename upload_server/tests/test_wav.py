from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tests.conftest import post_upload


@pytest.mark.asyncio
@pytest.mark.parametrize("sample_rate", [44_100, 48_000])
async def test_accepts_native_rate_float32_mono(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
    sample_rate: int,
) -> None:
    response = await post_upload(
        client,
        wav_factory(sample_rate=sample_rate, extra_chunk=True),
        metadata_factory(sample_rate=sample_rate),
    )
    assert response.status_code == 201


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "wav_options",
    [
        {"channels": 2},
        {"audio_format": 1, "bits_per_sample": 16},
        {"audio_format": 1},
        {"include_fmt": False},
        {"include_data": False},
    ],
)
async def test_rejects_non_master_wav_shapes(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
    wav_options: dict[str, Any],
) -> None:
    response = await post_upload(client, wav_factory(**wav_options), metadata_factory())
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_audio"


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_audio", [b"not a wav", b"ID3\x04\x00mp3 payload"])
async def test_rejects_invalid_riff_and_mp3(
    client: httpx.AsyncClient,
    metadata_factory: Callable[..., dict[str, Any]],
    bad_audio: bytes,
) -> None:
    response = await post_upload(client, bad_audio, metadata_factory())
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_rejects_truncated_wav(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    wav = wav_factory()
    response = await post_upload(client, wav[:-13], metadata_factory())
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_rejects_metadata_sample_rate_mismatch(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    response = await post_upload(
        client,
        wav_factory(sample_rate=44_100),
        metadata_factory(sample_rate=48_000),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_rejects_duration_mismatch(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    response = await post_upload(
        client, wav_factory(duration_ms=500), metadata_factory(duration_ms=100)
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_rejects_audio_beyond_phase_one_duration(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    response = await post_upload(
        client,
        wav_factory(duration_ms=15_700),
        metadata_factory(duration_ms=15_700),
    )
    assert response.status_code == 422
