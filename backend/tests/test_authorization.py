from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.main import create_app
from app.services.authorization import TokenVerifier, VerifiedToken
from app.storage.local import LocalResearchStorage
from tests.conftest import post_upload


class FakeVerifier(TokenVerifier):
    def __init__(self, scopes: frozenset[str]) -> None:
        self.scopes = scopes

    async def verify(self, token: str) -> VerifiedToken:
        assert token.startswith("valid-")
        return VerifiedToken(subject="SPK_OPAQUE_123", scopes=self.scopes)


def production_client(
    tmp_path: Path,
    verifier: TokenVerifier,
) -> httpx.AsyncClient:
    settings = Settings(
        environment="production",
        storage_root=tmp_path / "production-storage",
        cors_origins=("https://recorder.example.edu",),
    )
    storage = LocalResearchStorage(settings.storage_root)
    app = create_app(settings=settings, storage=storage, token_verifier=verifier)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="https://gateway.example.edu",
    )


@pytest.mark.asyncio
async def test_debug_identity_fails_in_production(
    tmp_path: Path,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    async with production_client(tmp_path, FakeVerifier(frozenset())) as client:
        response = await post_upload(client, wav_factory(), metadata_factory())
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_valid_token_without_upload_scope_is_403(
    tmp_path: Path,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    async with production_client(tmp_path, FakeVerifier(frozenset({"profile:read"}))) as client:
        response = await post_upload(
            client,
            wav_factory(),
            metadata_factory(),
            headers={
                "Authorization": "Bearer valid-test-token",
                "X-Debug-Speaker-ID": "",
            },
        )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_bearer_with_upload_scope_is_accepted(
    tmp_path: Path,
    wav_factory: Callable[..., bytes],
    metadata_factory: Callable[..., dict[str, Any]],
) -> None:
    async with production_client(
        tmp_path,
        FakeVerifier(frozenset({"recording:upload"})),
    ) as client:
        response = await post_upload(
            client,
            wav_factory(),
            metadata_factory(),
            headers={
                "Authorization": "Bearer valid-test-token",
                "X-Debug-Speaker-ID": "",
            },
        )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_health_exposes_no_configuration(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
