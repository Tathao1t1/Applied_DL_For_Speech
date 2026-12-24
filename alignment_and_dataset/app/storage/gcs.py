from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from google.api_core.exceptions import GoogleAPIError, NotFound
from google.cloud import storage

from app.core.errors import DerivedAudioMissingError, MfaCorpusBuildError


class GCSPhase4Storage:
    def __init__(
        self,
        phase2_bucket: str,
        alignment_bucket: str,
        client: Any | None = None,
    ) -> None:
        self.client = client or storage.Client()
        self.phase2_bucket = self.client.bucket(phase2_bucket)
        self.alignment_bucket = self.client.bucket(alignment_bucket)

    def resolve_phase2_metadata(self, recording_id: str) -> dict[str, Any]:
        try:
            content = self.phase2_bucket.blob(f"RAW_MASTER/{recording_id}.json").download_as_text()
            payload = json.loads(content)
        except (NotFound, GoogleAPIError, OSError, json.JSONDecodeError) as exc:
            raise MfaCorpusBuildError("Phase 2 metadata unavailable") from exc
        if not isinstance(payload, dict):
            raise MfaCorpusBuildError("Phase 2 metadata is not an object")
        return payload

    def materialize_derived(self, locator: str, destination: Path) -> None:
        if not locator.startswith("gs://"):
            raise DerivedAudioMissingError("Expected a gs:// derivative locator")
        bucket_name, separator, object_name = locator[5:].partition("/")
        if not separator or not object_name:
            raise DerivedAudioMissingError("Malformed derivative locator")
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            self.client.bucket(bucket_name).blob(object_name).download_to_filename(str(destination))
        except NotFound as exc:
            raise DerivedAudioMissingError() from exc
        except (GoogleAPIError, OSError) as exc:
            raise MfaCorpusBuildError("Unable to download derivative") from exc

    def _blob(self, batch_id: str, relative_path: str) -> Any:
        if ".." in Path(relative_path).parts:
            raise ValueError("Artifact path escaped batch root")
        return self.alignment_bucket.blob(f"ALIGNMENT_RUNS/{batch_id}/{relative_path}")

    def store_json(self, batch_id: str, relative_path: str, payload: dict[str, Any]) -> str:
        content = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        return self._upload_text(batch_id, relative_path, content, "application/json")

    def store_text(self, batch_id: str, relative_path: str, content: str) -> str:
        return self._upload_text(batch_id, relative_path, content, "text/plain")

    def _upload_text(
        self, batch_id: str, relative_path: str, content: str, content_type: str
    ) -> str:
        blob = self._blob(batch_id, relative_path)
        try:
            blob.upload_from_string(content, content_type=content_type)
        except GoogleAPIError as exc:
            raise MfaCorpusBuildError("Unable to persist alignment artifact") from exc
        return f"gs://{self.alignment_bucket.name}/{blob.name}"

    def store_file(self, batch_id: str, relative_path: str, source: Path) -> str:
        blob = self._blob(batch_id, relative_path)
        try:
            blob.upload_from_filename(str(source))
        except (GoogleAPIError, OSError) as exc:
            raise MfaCorpusBuildError("Unable to persist alignment artifact") from exc
        return f"gs://{self.alignment_bucket.name}/{blob.name}"
