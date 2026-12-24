from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import soundfile as sf

from app.alignment.schema import AlignmentManifest
from app.core.errors import DerivedHashMismatchError, MfaCorpusBuildError
from app.services.checksum import sha256_file
from app.storage.base import Phase4Storage


@dataclass(frozen=True, slots=True)
class CorpusWorkspace:
    corpus_path: Path
    audio_paths: dict[str, Path]
    audio_durations: dict[str, float]
    speaker_count: int


def build_corpus(
    manifest: AlignmentManifest,
    workspace_root: Path,
    storage: Phase4Storage,
    checksum_chunk_size: int,
) -> CorpusWorkspace:
    corpus = workspace_root / "corpus"
    audio_paths: dict[str, Path] = {}
    durations: dict[str, float] = {}
    speakers: set[str] = set()
    for record in manifest.recordings:
        speaker_dir = corpus / record.speaker_id
        wav_path = speaker_dir / f"{record.recording_id}.wav"
        lab_path = speaker_dir / f"{record.recording_id}.lab"
        storage.materialize_derived(record.derived_audio_path, wav_path)
        if sha256_file(wav_path, checksum_chunk_size) != record.derived_sha256:
            raise DerivedHashMismatchError(record.recording_id)
        try:
            info = sf.info(wav_path)
        except Exception as exc:
            raise MfaCorpusBuildError("Derived WAV is unreadable") from exc
        if info.samplerate != 16_000 or info.channels != 1 or info.subtype != "PCM_16":
            raise MfaCorpusBuildError("Derived WAV violates Phase 3 contract")
        lab_path.write_text(record.canonical_text, encoding="utf-8")
        audio_paths[record.recording_id] = wav_path
        durations[record.recording_id] = float(info.duration)
        speakers.add(record.speaker_id)
    return CorpusWorkspace(corpus, audio_paths, durations, len(speakers))
