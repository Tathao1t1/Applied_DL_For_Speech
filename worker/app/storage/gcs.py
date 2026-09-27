from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from google.api_core.exceptions import GoogleAPIError, NotFound, PreconditionFailed
from google.cloud import storage

from app.core.exceptions import (
    PublicationPreconditionError,
    SourceNotFoundError,
    TransientStorageError,
)


class GCSResearchStorage:
    def __init__(
        self,
        raw_bucket: str,
        derived_bucket: str,
        client: Any | None = None,
    ) -> None:
        resolved_client = client or storage.Client()
        self.raw_bucket = resolved_client.bucket(raw_bucket)
        self.derived_bucket = resolved_client.bucket(derived_bucket)

    @staticmethod
    def _derived_name(recording_id: str) -> str:
        return f"derived-16k/{recording_id}.wav"

    def fetch_raw_master(self, source_object_path: str, destination: Path) -> None:
        try:
            self.raw_bucket.blob(source_object_path).download_to_filename(str(destination))
        except NotFound as exc:
            raise SourceNotFoundError() from exc
        except (GoogleAPIError, OSError) as exc:
            raise TransientStorageError() from exc

    def derived_exists(self, recording_id: str) -> bool:
        try:
            return bool(self.derived_bucket.blob(self._derived_name(recording_id)).exists())
        except (GoogleAPIError, OSError) as exc:
            raise TransientStorageError() from exc

    def fetch_derived(self, recording_id: str, destination: Path) -> None:
        try:
            self.derived_bucket.blob(self._derived_name(recording_id)).download_to_filename(
                str(destination)
            )
        except NotFound as exc:
            raise SourceNotFoundError("Committed derivative was not found") from exc
        except (GoogleAPIError, OSError) as exc:
            raise TransientStorageError() from exc

    def derived_locator(self, recording_id: str) -> str:
        return f"gs://{self.derived_bucket.name}/{self._derived_name(recording_id)}"

    def create_derivative_temp(self, recording_id: str) -> Path:
        try:
            descriptor, name = tempfile.mkstemp(prefix=f".{recording_id}_16k.", suffix=".tmp.wav")
            os.close(descriptor)
            return Path(name)
        except OSError as exc:
            raise TransientStorageError() from exc

    def publish_derived(self, recording_id: str, temporary_path: Path) -> str:
        object_name = self._derived_name(recording_id)
        try:
            self.derived_bucket.blob(object_name).upload_from_filename(
                str(temporary_path), if_generation_match=0, content_type="audio/wav"
            )
        except PreconditionFailed as exc:
            raise PublicationPreconditionError() from exc
        except (GoogleAPIError, OSError) as exc:
            raise TransientStorageError() from exc
        return f"gs://{self.derived_bucket.name}/{object_name}"

    def discard_temp(self, temporary_path: Path) -> None:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
