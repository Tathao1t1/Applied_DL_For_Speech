from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from typing import Any

from sqlalchemy.exc import OperationalError

from app.celery_app import celery_app
from app.core.config import Settings
from app.core.exceptions import TransientProcessingError
from app.db.repository import ProcessingRepository
from app.db.session import create_database_engine, create_session_factory
from app.services.processing_service import ProcessingService
from app.storage.factory import build_storage


@lru_cache(maxsize=1)
def build_processing_service() -> ProcessingService:
    settings = Settings.from_environment()
    engine = create_database_engine(settings.database_url)
    repository = ProcessingRepository(create_session_factory(engine))
    return ProcessingService(settings, repository, build_storage(settings))


@celery_app.task(  # type: ignore[misc]
    name="phase3.process_recording",
    autoretry_for=(TransientProcessingError, OperationalError),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={"max_retries": 3},
    acks_late=True,
)
def process_recording(recording_id: str) -> dict[str, Any]:
    return asdict(build_processing_service().process(recording_id))
