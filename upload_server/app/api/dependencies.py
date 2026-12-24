from __future__ import annotations

from typing import cast

from fastapi import Header, Request

from app.core.config import Settings
from app.schemas.principal import UploadPrincipal
from app.services.authorization import TokenVerifier, authorize_upload
from app.services.ingestion import IngestionService
from app.storage.base import ResearchStorage


async def get_upload_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    x_debug_speaker_id: str | None = Header(default=None),
) -> UploadPrincipal:
    settings = cast(Settings, request.app.state.settings)
    verifier = cast(TokenVerifier, request.app.state.token_verifier)
    return await authorize_upload(
        settings=settings,
        authorization=authorization,
        debug_speaker_id=x_debug_speaker_id,
        token_verifier=verifier,
    )


def get_storage(request: Request) -> ResearchStorage:
    return cast(ResearchStorage, request.app.state.storage)


def get_ingestion_service(request: Request) -> IngestionService:
    return cast(IngestionService, request.app.state.ingestion_service)
