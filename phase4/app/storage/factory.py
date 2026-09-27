from app.core.config import Settings
from app.storage.base import Phase4Storage
from app.storage.gcs import GCSPhase4Storage
from app.storage.local import LocalPhase4Storage


def build_storage(settings: Settings) -> Phase4Storage:
    if settings.storage_backend == "gcs":
        if settings.gcs_phase2_bucket is None or settings.gcs_alignment_bucket is None:
            raise ValueError("GCS buckets are required")
        return GCSPhase4Storage(settings.gcs_phase2_bucket, settings.gcs_alignment_bucket)
    return LocalPhase4Storage(settings.phase2_metadata_root, settings.alignment_storage_root)
