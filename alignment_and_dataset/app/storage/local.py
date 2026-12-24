from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from app.core.errors import DerivedAudioMissingError, MfaCorpusBuildError


class LocalPhase4Storage:
    def __init__(self, metadata_root: Path, alignment_root: Path) -> None:
        self.metadata_root = metadata_root.resolve()
        self.alignment_root = alignment_root.resolve()
        self.alignment_root.mkdir(parents=True, exist_ok=True)

    def resolve_phase2_metadata(self, recording_id: str) -> dict[str, Any]:
        path = (self.metadata_root / f"{recording_id}.json").resolve()
        if not path.is_relative_to(self.metadata_root):
            raise MfaCorpusBuildError("Invalid metadata locator")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MfaCorpusBuildError("Phase 2 metadata unavailable") from exc
        if not isinstance(payload, dict):
            raise MfaCorpusBuildError("Phase 2 metadata is not an object")
        return payload

    def materialize_derived(self, locator: str, destination: Path) -> None:
        source = Path(locator)
        if not source.is_absolute():
            source = source.resolve()
        if not source.is_file():
            raise DerivedAudioMissingError()
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(source, destination)
        except OSError:
            try:
                with source.open("rb") as input_file, destination.open("xb") as output_file:
                    shutil.copyfileobj(input_file, output_file, length=1024 * 1024)
            except OSError as exc:
                raise MfaCorpusBuildError("Unable to materialize derivative") from exc

    def _target(self, batch_id: str, relative_path: str) -> Path:
        batch_root = (self.alignment_root / batch_id).resolve()
        target = (batch_root / relative_path).resolve()
        if not target.is_relative_to(batch_root):
            raise ValueError("Artifact path escaped batch root")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    @staticmethod
    def _atomic_bytes(target: Path, payload: bytes) -> None:
        descriptor, name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as file_handle:
                file_handle.write(payload)
                file_handle.flush()
                os.fsync(file_handle.fileno())
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def store_json(self, batch_id: str, relative_path: str, payload: dict[str, Any]) -> str:
        target = self._target(batch_id, relative_path)
        encoded = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        self._atomic_bytes(target, encoded)
        return str(target)

    def store_text(self, batch_id: str, relative_path: str, content: str) -> str:
        target = self._target(batch_id, relative_path)
        self._atomic_bytes(target, content.encode("utf-8"))
        return str(target)

    def store_file(self, batch_id: str, relative_path: str, source: Path) -> str:
        target = self._target(batch_id, relative_path)
        descriptor, name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
        os.close(descriptor)
        temporary = Path(name)
        try:
            shutil.copyfile(source, temporary)
            os.replace(temporary, target)
        except OSError as exc:
            raise MfaCorpusBuildError("Unable to persist alignment artifact") from exc
        finally:
            temporary.unlink(missing_ok=True)
        return str(target)
