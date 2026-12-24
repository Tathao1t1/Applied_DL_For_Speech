from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.storage.local import LocalResearchStorage
from tests.conftest import post_upload


def all_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for child in value.values() for key in all_keys(child)}
    if isinstance(value, list):
        return {key for child in value for key in all_keys(child)}
    return set()


@pytest.mark.asyncio
async def test_persisted_json_crosses_the_privacy_boundary(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    incoming = metadata_factory()
    response = await post_upload(client, wav_factory(), incoming)
    assert response.status_code == 201
    json_files = list(storage.raw_master.glob("*.json"))
    assert len(json_files) == 1
    raw_text = json_files[0].read_text()
    saved = json.loads(raw_text)
    forbidden_keys = {
        "session_id",
        "user_agent_string",
        "student_name",
        "participant_name",
        "email",
        "phone",
        "ip",
        "authorization",
        "original_filename",
        "track_constraints",
        "track_capabilities",
    }
    assert all_keys(saved).isdisjoint(forbidden_keys)
    assert incoming["session_id"] not in raw_text
    assert incoming["client_device"]["user_agent_string"] not in raw_text
    assert "participant-name.wav" not in raw_text
    assert saved["speaker_id"] == "SPK_TEST_123"
    assert saved["client_device"]["platform_hint"] == "ios"


@pytest.mark.asyncio
async def test_server_ids_and_filenames_are_opaque(
    client: httpx.AsyncClient,
    storage: LocalResearchStorage,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    await post_upload(client, wav_factory(), metadata_factory())
    files = list(storage.raw_master.iterdir())
    assert len(files) == 2
    stems = {path.stem for path in files}
    assert len(stems) == 1
    stem = stems.pop()
    assert "SPK" not in stem
    assert "SES" not in stem
    assert len(stem) == 36
    assert {path.suffix for path in files} == {".wav", ".json"}
