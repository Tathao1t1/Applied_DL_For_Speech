from __future__ import annotations

import copy
import json
from collections.abc import Callable

import httpx
import pytest

from app.storage.local import LocalResearchStorage
from tests.conftest import post_block_upload, valid_block_metadata


@pytest.mark.asyncio
async def test_valid_prompt_block_and_json_blob_are_accepted(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
) -> None:
    metadata = valid_block_metadata()
    wav = wav_factory(sample_rate=8_000, duration_ms=130_000)
    response = await post_block_upload(client, wav, metadata)

    assert response.status_code == 201
    assert response.json() == {"status": "accepted"}
    stored_metadata_path = next(storage.raw_master.glob("*.json"))
    stored = json.loads(stored_metadata_path.read_text())
    assert stored["recording_type"] == "PROMPT_BLOCK"
    assert len(stored["prompt_windows"]) == 10
    assert stored["prompt_windows"][-1]["end_ms"] == 130_000
    assert "session_id" not in stored
    assert "user_agent_string" not in stored["client_device"]


@pytest.mark.asyncio
async def test_current_100_second_block_is_accepted(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
) -> None:
    metadata = valid_block_metadata(window_ms=10_000, read_ms=7_000)
    wav = wav_factory(sample_rate=8_000, duration_ms=100_000)
    response = await post_block_upload(client, wav, metadata)

    assert response.status_code == 201
    stored = json.loads(next(storage.raw_master.glob("*.json")).read_text())
    assert stored["prompt_windows"][-1]["end_ms"] == 100_000


@pytest.mark.asyncio
async def test_audio_longer_than_prompt_windows_is_rejected(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
) -> None:
    # Regression: the recorder once captured 130 s of audio for a 10 x 10 s schedule.
    metadata = valid_block_metadata(window_ms=10_000, read_ms=7_000)
    metadata["audio"]["duration_ms"] = 130_000
    wav = wav_factory(sample_rate=8_000, duration_ms=130_000)
    response = await post_block_upload(client, wav, metadata)

    assert response.status_code == 422
    assert response.json()["error"] == "invalid_metadata"


@pytest.mark.asyncio
async def test_prompt_windows_must_be_exact_and_contiguous(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
) -> None:
    metadata = copy.deepcopy(valid_block_metadata())
    metadata["prompt_windows"][4]["start_ms"] += 1
    response = await post_block_upload(client, wav_factory(), metadata)

    assert response.status_code == 422
    assert response.json()["error"] == "invalid_metadata"


@pytest.mark.asyncio
async def test_failed_calibration_cannot_be_uploaded(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
) -> None:
    metadata = copy.deepcopy(valid_block_metadata())
    metadata["calibration_qc"]["speech_qc_class"] = "FAIL"
    metadata["calibration_qc"]["overall_qc_class"] = "WARNING"
    response = await post_block_upload(client, wav_factory(), metadata)

    assert response.status_code == 422
    assert response.json()["error"] == "invalid_metadata"


@pytest.mark.asyncio
async def test_block_endpoint_requires_metadata_as_json_file(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
) -> None:
    response = await client.post(
        "/api/v1/recording/block-upload",
        headers={"X-Debug-Speaker-ID": "SPK_TEST_123"},
        data={"metadata": json.dumps(valid_block_metadata())},
        files={"audio_file": ("BLK_001.wav", wav_factory(), "audio/wav")},
    )

    assert response.status_code == 422
    assert response.json()["error"] == "invalid_multipart"


@pytest.mark.asyncio
async def test_block_idempotency_does_not_duplicate_storage(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
) -> None:
    wav = wav_factory(sample_rate=8_000, duration_ms=130_000)
    headers = {"Idempotency-Key": "block-session-one-BLK_001-A1"}
    first = await post_block_upload(client, wav, valid_block_metadata(), headers=headers)
    second = await post_block_upload(client, wav, valid_block_metadata(), headers=headers)

    assert first.status_code == second.status_code == 201
    assert len(list(storage.raw_master.glob("*.wav"))) == 1
    assert len(list(storage.raw_master.glob("*.json"))) == 1
