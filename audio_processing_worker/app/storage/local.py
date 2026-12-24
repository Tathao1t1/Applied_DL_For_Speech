from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from app.core.exceptions import SourceNotFoundError, TransientStorageError


class LocalResearchStorage:
    def __init__(self, raw_master_root: Path, derived_root: Path) -> None:
        self.raw_master_root = raw_master_root.resolve()
        self.derived_root = derived_root.resolve()
        self.derived_root.mkdir(parents=True, exist_ok=True)

    def _source_path(self, object_path: str) -> Path:
        supplied = Path(object_path)
        if supplied.is_absolute():
            candidate = supplied.resolve()
        elif supplied.parts and supplied.parts[0] == "RAW_MASTER":
            candidate = (self.raw_master_root.parent / supplied).resolve()
        else:
            candidate = (self.raw_master_root / supplied).resolve()
        if not candidate.is_relative_to(self.raw_master_root):
            raise SourceNotFoundError("Source locator is outside RAW_MASTER")
        return candidate

    def _final_path(self, recording_id: str) -> Path:
        return self.derived_root / f"{recording_id}_16k.wav"

    def fetch_raw_master(self, source_object_path: str, destination: Path) -> None:
        source = self._source_path(source_object_path)
        try:
            with source.open("rb") as input_file, destination.open("xb") as output_file:
                shutil.copyfileobj(input_file, output_file, length=1024 * 1024)
        except FileNotFoundError as exc:
            raise SourceNotFoundError() from exc
        except OSError as exc:
            raise TransientStorageError() from exc

    def derived_exists(self, recording_id: str) -> bool:
        return self._final_path(recording_id).is_file()

    def fetch_derived(self, recording_id: str, destination: Path) -> None:
        try:
            with self._final_path(recording_id).open("rb") as input_file:
                with destination.open("xb") as output_file:
                    shutil.copyfileobj(input_file, output_file, length=1024 * 1024)
        except FileNotFoundError as exc:
            raise SourceNotFoundError("Committed derivative was not found") from exc
        except OSError as exc:
            raise TransientStorageError() from exc

    def derived_locator(self, recording_id: str) -> str:
        return str(self._final_path(recording_id))

    def create_derivative_temp(self, recording_id: str) -> Path:
        try:
            descriptor, name = tempfile.mkstemp(
                prefix=f".{recording_id}_16k.", suffix=".tmp.wav", dir=self.derived_root
            )
            os.close(descriptor)
            return Path(name)
        except OSError as exc:
            raise TransientStorageError() from exc

    def publish_derived(self, recording_id: str, temporary_path: Path) -> str:
        final_path = self._final_path(recording_id)
        try:
            os.replace(temporary_path, final_path)
        except OSError as exc:
            raise TransientStorageError() from exc
        return str(final_path)

    def discard_temp(self, temporary_path: Path) -> None:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
