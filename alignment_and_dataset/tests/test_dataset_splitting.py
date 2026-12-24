from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from datasets import load_from_disk

from app.alignment.manifest import build_manifest
from app.alignment.schema import ReadyRecording
from app.datasets.builder import build_example, build_internal_dataset, write_failure_manifest
from app.datasets.splitting import (
    SplitManifest,
    assign_speaker_splits,
    save_split_manifest,
    validate_no_speaker_overlap,
)
from app.db.models import AlignmentStatus
from app.db.repository import AlignmentRepository
from app.prompts.registry import PromptRegistry


def _completed_record(
    repository: AlignmentRepository,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> tuple[str, object]:
    ready = make_ready()
    manifest = build_manifest([ready], registry, "phase4-1.0.0", "ALIGN_DATASET")
    repository.create_batch(manifest, "development")
    repository.complete_record(
        manifest.batch_id,
        ready.recording_id,
        textgrid_object_path="restricted.TextGrid",
        textgrid_sha256="b" * 64,
        parsed_alignment={
            "words": [{"word": "test", "start_seconds": 0.0, "end_seconds": 1.0}],
            "phones": [
                {
                    "phone_raw": "EH1",
                    "phone_base": "EH",
                    "stress": 1,
                    "start_seconds": 0.0,
                    "end_seconds": 1.0,
                }
            ],
        },
    )
    record = repository.records(manifest.batch_id)[0]
    return manifest.batch_id, record


def test_dataset_row_contains_required_research_fields(
    repository: AlignmentRepository,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    _, record = _completed_record(repository, registry, make_ready)
    row = build_example(record, registry.version, "phase4-1.0.0")  # type: ignore[arg-type]
    assert set(row) == {
        "recording_id",
        "speaker_id",
        "prompt_id",
        "prompt_registry_version",
        "text",
        "audio",
        "sample_rate",
        "words",
        "phones",
        "qc",
        "alignment",
        "integrity",
    }
    assert row["alignment"]["label_type"] == "machine_generated_forced_alignment"
    assert row["integrity"]["textgrid_sha256"] == "b" * 64


def test_dataset_saves_to_internal_disk_without_audio_resampling(
    tmp_path: Path,
    repository: AlignmentRepository,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    _, record = _completed_record(repository, registry, make_ready)
    output = tmp_path / "dataset"
    count = build_internal_dataset(
        [record],  # type: ignore[list-item]
        registry_version=registry.version,
        pipeline_version="phase4-1.0.0",
        output_path=output,
    )
    loaded = load_from_disk(str(output))
    assert count == len(loaded) == 1
    assert loaded[0]["audio"] == record.derived_object_path  # type: ignore[attr-defined]
    assert loaded[0]["sample_rate"] == 16_000


def test_speaker_splits_are_deterministic_and_disjoint() -> None:
    speakers = {f"SPK_{index}" for index in range(12)}
    first = assign_speaker_splits(
        speakers,
        split_version="split-v1",
        random_seed=42,
        split_weights={"train": 0.7, "validation": 0.15, "test": 0.15},
    )
    second = assign_speaker_splits(
        speakers,
        split_version="split-v1",
        random_seed=42,
        split_weights={"train": 0.7, "validation": 0.15, "test": 0.15},
    )
    assert first == second
    assert set(first.speakers) == speakers
    validate_no_speaker_overlap(first.speakers)
    groups = {
        split: {speaker for speaker, assigned in first.speakers.items() if assigned == split}
        for split in {"train", "validation", "test"}
    }
    assert not groups["train"] & groups["validation"]
    assert not groups["train"] & groups["test"]
    assert not groups["validation"] & groups["test"]


def test_split_manifest_refuses_silent_replacement(tmp_path: Path) -> None:
    path = tmp_path / "split.json"
    first = SplitManifest("v1", 42, {"SPK_A": "train"})
    save_split_manifest(first, path)
    save_split_manifest(first, path)
    with pytest.raises(FileExistsError):
        save_split_manifest(SplitManifest("v2", 42, {"SPK_A": "test"}), path)


def test_failure_manifest_retains_failed_record(
    tmp_path: Path,
    repository: AlignmentRepository,
    registry: PromptRegistry,
    make_ready: Callable[..., ReadyRecording],
) -> None:
    batch_id, record = _completed_record(repository, registry, make_ready)
    repository.fail_record(batch_id, record.recording_id, "TEXTGRID_MISSING")  # type: ignore[attr-defined]
    path = tmp_path / "failures.json"
    write_failure_manifest(repository.records(batch_id), path)
    assert "TEXTGRID_MISSING" in path.read_text()
    assert AlignmentStatus.NEEDS_REVIEW.value in path.read_text()


def test_application_contains_no_public_hub_upload_call() -> None:
    app_root = Path(__file__).parents[1] / "app"
    source = "\n".join(path.read_text() for path in app_root.rglob("*.py"))
    forbidden = "push" + "_to_hub"
    assert forbidden not in source
