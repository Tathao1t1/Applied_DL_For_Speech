from celery import Celery

from app.core.config import Settings
from app.core.logging import configure_logging

settings = Settings.from_environment()
configure_logging()

celery_app = Celery(
    "capt_phase3",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.audio_processing"],
)
celery_app.conf.update(
    task_acks_late=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    broker_transport_options={
        "visibility_timeout": settings.redis_visibility_timeout_seconds,
    },
    result_expires=3600,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
)
