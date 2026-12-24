from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tests.conftest import post_upload


@pytest.mark.asyncio
async def test_valid_metadata_is_accepted(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    response = await post_upload(client, wav_factory(), metadata_factory())
    assert response.status_code == 201
    assert response.json() == {"status": "accepted"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mutation", "value"),
    [
        (("prompt_id",), None),
        (("attempt_number",), "1"),
        (("audio", "channel_count"), 2),
        (("user_rerecord_count",), -1),
        (("technical_retry_count",), -1),
        (("schema_version",), "2.0"),
        (("prompt_id",), "../../escape"),
        (("qc_metrics", "noise_rms_dbfs"), float("nan")),
        (("qc_metrics", "snr_db"), float("inf")),
    ],
)
async def test_invalid_metadata_is_rejected(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
    mutation: tuple[str, ...],
    value: object,
) -> None:
    metadata = copy.deepcopy(metadata_factory())
    target: dict[str, Any] = metadata
    for key in mutation[:-1]:
        target = target[key]
    if value is None:
        del target[mutation[-1]]
    else:
        target[mutation[-1]] = value
    response = await post_upload(client, wav_factory(), metadata)
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_metadata"


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["student_name", "email", "phone"])
async def test_unexpected_identifying_fields_are_forbidden(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
    field: str,
) -> None:
    metadata = metadata_factory()
    metadata[field] = "identifying value"
    response = await post_upload(client, wav_factory(), metadata)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_unexpected_multipart_field_is_rejected(
    client: httpx.AsyncClient,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    response = await post_upload(
        client,
        wav_factory(),
        metadata_factory(),
        extra_form={"participant_name": "not allowed"},
    )
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_multipart"
