from __future__ import annotations

import base64
import json
from typing import Any

import httpx
import pytest

from app.storage.local import LocalResearchStorage


def b64(size: int) -> str:
    return base64.b64encode(bytes(range(256)) * (size // 256) + bytes(size % 256)).decode()


def consent_record(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "schema_version": "1.0",
        "consent_id": "CNS_0f8fad5b-d9cb-469f-a165-70867728950e",
        "speaker_id": "SPK_TEST_123",
        "pathway": "MINOR",
        "language": "vi",
        "form_version": "irb-2026-08-13-bd77854e68ff",
        "signed_at": "2026-10-25T08:03:00.000Z",
        "envelope": {
            "alg": "RSA-OAEP-256+A256GCM",
            "key_id": "0123456789abcdef",
            "wrapped_key": b64(256),
            "iv": b64(12),
            "ciphertext": b64(4_096),
        },
    }
    record.update(overrides)
    return record


async def post_consent(
    client: httpx.AsyncClient,
    record: dict[str, Any],
    *,
    speaker_id: str = "SPK_TEST_123",
) -> httpx.Response:
    return await client.post(
        "/api/v1/consent",
        headers={"X-Debug-Speaker-ID": speaker_id, "Content-Type": "application/json"},
        content=json.dumps(record),
    )


@pytest.mark.asyncio
async def test_consent_is_stored_outside_raw_master(
    client: httpx.AsyncClient, storage: LocalResearchStorage
) -> None:
    response = await post_consent(client, consent_record())
    assert response.status_code == 201
    assert response.json() == {"status": "accepted"}
    saved = list(storage.consent.glob("SPK_TEST_123/*.json"))
    assert [path.name for path in saved] == ["CNS_0f8fad5b-d9cb-469f-a165-70867728950e.json"]
    assert json.loads(saved[0].read_text())["envelope"]["key_id"] == "0123456789abcdef"
    assert not list(storage.raw_master.iterdir())


@pytest.mark.asyncio
async def test_consent_is_write_once(client: httpx.AsyncClient) -> None:
    assert (await post_consent(client, consent_record())).status_code == 201
    second = await post_consent(client, consent_record())
    assert second.status_code == 409
    assert second.json()["error"] == "consent_exists"


@pytest.mark.asyncio
async def test_consent_for_another_speaker_is_forbidden(client: httpx.AsyncClient) -> None:
    response = await post_consent(client, consent_record(speaker_id="SPK_OTHER_1"))
    assert response.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "overrides",
    [
        {"participant_name": "Nguyễn Thị B"},
        {"pathway": "CHILD"},
        {"signed_at": "2026-10-25T08:03:00"},
        {"envelope": {**consent_record()["envelope"], "alg": "none"}},
        {"envelope": {**consent_record()["envelope"], "ciphertext": "not base64!"}},
    ],
)
async def test_consent_rejects_plaintext_identifiers_and_bad_envelopes(
    client: httpx.AsyncClient, storage: LocalResearchStorage, overrides: dict[str, Any]
) -> None:
    response = await post_consent(client, consent_record(**overrides))
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_consent"
    assert not list(storage.consent.rglob("*.json"))


@pytest.mark.asyncio
async def test_consent_requires_authorization(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/consent",
        headers={"Content-Type": "application/json"},
        content=json.dumps(consent_record()),
    )
    assert response.status_code == 401
