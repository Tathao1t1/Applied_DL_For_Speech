from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ReadyRecording:
    recording_id: str
    speaker_id: str
    prompt_id: str
    derived_audio_path: str
    source_sha256: str
    derived_sha256: str
    derived_ready: bool = True
    prompt_registry_version: str | None = None
    capture_qc_class: str | None = None
    snr_db: float | None = None
    phase3_clipping: bool | None = None


@dataclass(frozen=True, slots=True)
class ManifestRecording:
    recording_id: str
    speaker_id: str
    prompt_id: str
    canonical_text: str
    derived_audio_path: str
    source_sha256: str
    derived_sha256: str
    derived_ready: bool
    capture_qc_class: str | None = None
    snr_db: float | None = None
    phase3_clipping: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class AlignmentManifest:
    batch_id: str
    phase4_pipeline_version: str
    prompt_registry_version: str
    recordings: tuple[ManifestRecording, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "phase4_pipeline_version": self.phase4_pipeline_version,
            "prompt_registry_version": self.prompt_registry_version,
            "recordings": [recording.to_dict() for recording in self.recordings],
        }


@dataclass(frozen=True, slots=True)
class WordInterval:
    word: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float


@dataclass(frozen=True, slots=True)
class PhoneInterval:
    phone_raw: str
    phone_base: str
    stress: int | None
    start_seconds: float
    end_seconds: float
    duration_seconds: float


@dataclass(frozen=True, slots=True)
class ParsedAlignment:
    words: tuple[WordInterval, ...]
    phones: tuple[PhoneInterval, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "words": [asdict(interval) for interval in self.words],
            "phones": [asdict(interval) for interval in self.phones],
        }
