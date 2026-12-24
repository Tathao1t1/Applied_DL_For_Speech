from __future__ import annotations

import logging
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, status
from pydantic import ValidationError

from app.api.dependencies import get_storage, get_upload_principal
from app.core.config import Settings
from app.core.errors import ConsentValidationError, ForbiddenError, PayloadTooLargeError
from app.schemas.consent import IncomingConsentRecord
from app.schemas.principal import UploadPrincipal
from app.schemas.responses import AcceptedResponse
from app.storage.base import ResearchStorage

router = APIRouter(prefix="/api/v1/consent", tags=["consent"])


@router.post(
    "",
    response_model=AcceptedResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {}, 403: {}, 409: {}, 413: {}, 422: {}, 500: {}},
)
async def submit_consent(
    request: Request,
    principal: Annotated[UploadPrincipal, Depends(get_upload_principal)],
    storage: Annotated[ResearchStorage, Depends(get_storage)],
) -> AcceptedResponse:
    settings = cast(Settings, request.app.state.settings)
    if not request.headers.get("content-type", "").lower().startswith("application/json"):
        raise ConsentValidationError()
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > settings.max_consent_bytes:
            raise PayloadTooLargeError()
    try:
        record = IncomingConsentRecord.model_validate_json(bytes(body))
    except ValidationError as exc:
        raise ConsentValidationError() from exc
    if record.speaker_id != principal.speaker_id:
        raise ForbiddenError()

    await storage.store_consent(
        record.speaker_id,
        record.consent_id,
        record.model_dump_json().encode("utf-8"),
    )
    logging.getLogger("capt.ingestion").info(
        "consent_accepted",
        extra={"correlation_id": request.state.correlation_id, "status": 201},
    )
    return AcceptedResponse()
