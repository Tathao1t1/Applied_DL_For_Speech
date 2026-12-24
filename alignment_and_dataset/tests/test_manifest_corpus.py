from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from app.alignment.corpus_builder import build_corpus
from app.alignment.manifest import build_manifest
from app.alignment.schema import ReadyRecording
from app.core.config import Settings
from app.core.errors import DerivedHashMismatchError, DerivedNotReadyError, ManifestError
from app.prompts.registry import PromptRegistry
from app.storage.local import LocalPhase4Storage


def test_manifest_is_deterministic_and_registry_owned(
    make_ready: Callable[..., ReadyRecording], registry: PromptRegistry
) -> None:
    second = make_ready(speaker_id="SPK_B")
    first = make_ready(speaker_id="SPK_A")
    manifest = build_manifest([second, first], registry, "phase4-1.0.0", "ALIGN_TEST")
    assert [item.recording_id for item in manifest.recordings] == sorted(
        [first.recording_id, second.recording_id]
    )
    assert {item.canonical_text for item in manifest.recordings} == {"This is a test."}


def test_manifest_rejects_empty_duplicate_and_not_ready(
    make_ready: Callable[..., ReadyRecording], registry: PromptRegistry
) -> None:
    with pytest.raises(ManifestError):
        build_manifest([], registry, "v")
    record = make_ready()
    with pytest.raises(ManifestError):
        build_manifest([record, record], registry, "v")
    not_ready = replace(record, derived_ready=False)
    with pytest.raises(DerivedNotReadyError):
        build_manifest([not_ready], registry, "v")


def test_corpus_pairs_exact_lab_and_verified_wav(
    tmp_path: Path,
    settings: Settings,
    storage: LocalPhase4Storage,
    make_ready: Callable[..., ReadyRecording],
    registry: PromptRegistry,
) -> None:
    record = make_ready()
    manifest = build_manifest([record], registry, "v", "ALIGN_TEST")
    corpus = build_corpus(manifest, tmp_path / "workspace", storage, settings.checksum_chunk_size)
    speaker = corpus.corpus_path / record.speaker_id
    assert (speaker / f"{record.recording_id}.wav").is_file()
    assert (speaker / f"{record.recording_id}.lab").read_text() == "This is a test."
    assert corpus.speaker_count == 1


def test_corpus_rejects_hash_mismatch(
    tmp_path: Path,
    settings: Settings,
    storage: LocalPhase4Storage,
    make_ready: Callable[..., ReadyRecording],
    registry: PromptRegistry,
) -> None:
    record = make_ready()
    invalid = ReadyRecording(
        recording_id=record.recording_id,
        speaker_id=record.speaker_id,
        prompt_id=record.prompt_id,
        derived_audio_path=record.derived_audio_path,
        source_sha256=record.source_sha256,
        derived_sha256="0" * 64,
    )
    manifest = build_manifest([invalid], registry, "v")
    with pytest.raises(DerivedHashMismatchError):
        build_corpus(manifest, tmp_path / "workspace", storage, settings.checksum_chunk_size)
