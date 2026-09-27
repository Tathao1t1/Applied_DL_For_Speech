from app.core.config import Settings
from app.storage.base import ResearchStorage
from app.storage.gcs import GCSResearchStorage
from app.storage.local import LocalResearchStorage


def build_storage(settings: Settings) -> ResearchStorage:
    if settings.storage_backend == "gcs":
        if settings.gcs_raw_bucket is None or settings.gcs_derived_bucket is None:
            raise ValueError("GCS buckets are required")
        return GCSResearchStorage(settings.gcs_raw_bucket, settings.gcs_derived_bucket)
    return LocalResearchStorage(settings.local_raw_master_root, settings.local_derived_root)
