from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, UploadFile, status
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.dependencies import get_ingestion_service, get_upload_principal
from app.core.errors import MultipartValidationError
from app.schemas.principal import UploadPrincipal
from app.schemas.responses import AcceptedResponse
from app.services.ingestion import IngestionService

router = APIRouter(prefix="/api/v1/recording", tags=["recordings"])


def _require_multipart(request: Request) -> None:
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data"):
        raise MultipartValidationError()


@router.post(
    "/upload",
    response_model=AcceptedResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {}, 403: {}, 413: {}, 422: {}, 500: {}},
)
async def upload_recording(
    request: Request,
    principal: Annotated[UploadPrincipal, Depends(get_upload_principal)],
    service: Annotated[IngestionService, Depends(get_ingestion_service)],
    idempotency_key: Annotated[str | None, Header()] = None,
) -> AcceptedResponse:
    _require_multipart(request)
    try:
        form = await request.form(
            max_files=2, max_fields=2, max_part_size=service.settings.max_metadata_bytes
        )
    except Exception as exc:
        raise MultipartValidationError() from exc

    items = list(form.multi_items())
    if len(items) != 2 or {name for name, _ in items} != {"audio_file", "metadata"}:
        raise MultipartValidationError()
    audio_value = form.get("audio_file")
    metadata_value = form.get("metadata")
    if not isinstance(audio_value, StarletteUploadFile) or not isinstance(metadata_value, str):
        raise MultipartValidationError()
    audio_file = UploadFile(
        file=audio_value.file,
        filename=audio_value.filename,
        size=audio_value.size,
        headers=audio_value.headers,
    )
    try:
        outcome = await service.ingest(
            audio_file=audio_file,
            metadata_json=metadata_value,
            principal=principal,
            idempotency_key=idempotency_key,
        )
    finally:
        await audio_file.close()

    logging.getLogger("capt.ingestion").info(
        "upload_accepted",
        extra={
            "correlation_id": request.state.correlation_id,
            "status": 201,
            "size_bytes": outcome.size_bytes,
        },
    )
    return AcceptedResponse()


@router.post(
    "/block-upload",
    response_model=AcceptedResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {}, 403: {}, 413: {}, 422: {}, 500: {}},
)
async def upload_prompt_block(
    request: Request,
    principal: Annotated[UploadPrincipal, Depends(get_upload_principal)],
    service: Annotated[IngestionService, Depends(get_ingestion_service)],
    idempotency_key: Annotated[str | None, Header()] = None,
) -> AcceptedResponse:
    _require_multipart(request)
    try:
        form = await request.form(max_files=2, max_fields=0)
    except Exception as exc:
        raise MultipartValidationError() from exc

    items = list(form.multi_items())
    if len(items) != 2 or {name for name, _ in items} != {"audio_file", "metadata"}:
        raise MultipartValidationError()
    audio_value = form.get("audio_file")
    metadata_value = form.get("metadata")
    if not isinstance(audio_value, StarletteUploadFile) or not isinstance(
        metadata_value, StarletteUploadFile
    ):
        raise MultipartValidationError()

    metadata_bytes = await metadata_value.read(service.settings.max_metadata_bytes + 1)
    if len(metadata_bytes) > service.settings.max_metadata_bytes:
        raise MultipartValidationError()
    try:
        metadata_json = metadata_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise MultipartValidationError() from exc

    audio_file = UploadFile(
        file=audio_value.file,
        filename=audio_value.filename,
        size=audio_value.size,
        headers=audio_value.headers,
    )
    try:
        outcome = await service.ingest_block(
            audio_file=audio_file,
            metadata_json=metadata_json,
            principal=principal,
            idempotency_key=idempotency_key,
        )
    finally:
        await metadata_value.close()
        await audio_file.close()

    logging.getLogger("capt.ingestion").info(
        "block_upload_accepted",
        extra={
            "correlation_id": request.state.correlation_id,
            "status": 201,
            "size_bytes": outcome.size_bytes,
        },
    )
    return AcceptedResponse()
