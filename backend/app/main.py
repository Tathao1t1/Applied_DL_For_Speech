from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.api.routes.consent import router as consent_router
from app.api.routes.recordings import router as recordings_router
from app.core.config import Settings
from app.core.errors import IngestionError, StorageError
from app.core.logging import configure_logging
from app.schemas.responses import ErrorResponse, HealthResponse
from app.services.authorization import RejectingTokenVerifier, TokenVerifier
from app.services.ingestion import IngestionService
from app.storage.base import ResearchStorage
from app.storage.gcs import GCSResearchStorage
from app.storage.local import LocalResearchStorage


def build_storage(settings: Settings) -> ResearchStorage:
    if settings.storage_backend == "gcs":
        if settings.gcs_bucket is None:
            raise ValueError("GCS bucket is required")
        return GCSResearchStorage(
            settings.gcs_bucket, consent_bucket_name=settings.consent_gcs_bucket
        )
    return LocalResearchStorage(settings.storage_root)


def create_app(
    *,
    settings: Settings | None = None,
    storage: ResearchStorage | None = None,
    token_verifier: TokenVerifier | None = None,
) -> FastAPI:
    resolved_settings = settings or Settings.from_environment()
    resolved_storage = storage or build_storage(resolved_settings)
    configure_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield

    application = FastAPI(
        title="CAPT Phase 2 Ingestion Gateway",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.token_verifier = token_verifier or RejectingTokenVerifier()
    application.state.storage = resolved_storage
    application.state.ingestion_service = IngestionService(
        settings=resolved_settings,
        storage=resolved_storage,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.cors_origins),
        allow_credentials=True,
        allow_methods=["POST", "GET"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Debug-Speaker-ID"],
    )

    @application.middleware("http")
    async def request_metrics(
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        correlation_id = str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        started = time.perf_counter()
        response = await call_next(request)
        logging.getLogger("capt.ingestion").info(
            "request_complete",
            extra={
                "correlation_id": correlation_id,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1_000, 2),
            },
        )
        response.headers["X-Request-ID"] = correlation_id
        return response

    @application.exception_handler(IngestionError)
    async def ingestion_error_handler(request: Request, exc: IngestionError) -> JSONResponse:
        logging.getLogger("capt.ingestion").warning(
            "upload_rejected",
            extra={
                "correlation_id": getattr(request.state, "correlation_id", None),
                "status": exc.status_code,
                "error_code": exc.error_code,
            },
        )
        payload = ErrorResponse(error=exc.error_code, message=exc.public_message)
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @application.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("capt.ingestion").exception(
            "request_failed",
            extra={
                "correlation_id": getattr(request.state, "correlation_id", None),
                "status": 500,
                "error_code": "internal_error",
            },
        )
        del exc
        payload = ErrorResponse(error="internal_error", message=StorageError.public_message)
        return JSONResponse(status_code=500, content=payload.model_dump())

    @application.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse()

    application.include_router(recordings_router)
    application.include_router(consent_router)
    return application


app = create_app()
