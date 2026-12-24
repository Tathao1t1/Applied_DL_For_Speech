from __future__ import annotations

import json
import tempfile
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from datasets import Dataset, DatasetDict

from app.core.errors import DatasetBuildError
from app.datasets.splitting import SplitManifest, validate_no_speaker_overlap
from app.db.models import AlignmentRecord, AlignmentStatus


def build_example(
    record: AlignmentRecord, registry_version: str, pipeline_version: str
) -> dict[str, Any]:
    if record.status != AlignmentStatus.READY_FOR_ANNOTATION.value:
        raise DatasetBuildError("Record has not passed alignment QC")
    if record.parsed_alignment is None or not record.textgrid_sha256:
        raise DatasetBuildError("Alignment artifacts are incomplete")
    return {
        "recording_id": record.recording_id,
        "speaker_id": record.speaker_id,
        "prompt_id": record.prompt_id,
        "prompt_registry_version": registry_version,
        "text": record.canonical_text,
        "audio": record.derived_object_path,
        "sample_rate": record.sample_rate,
        "words": record.parsed_alignment["words"],
        "phones": record.parsed_alignment["phones"],
        "qc": {
            "capture_qc_class": record.capture_qc_class,
            "snr_db": record.snr_db,
            "phase3_clipping": record.phase3_clipping,
        },
        "alignment": {
            "status": record.status,
            "batch_id": record.batch_id,
            "phase4_pipeline_version": pipeline_version,
            "label_type": "machine_generated_forced_alignment",
        },
        "integrity": {
            "source_sha256": record.source_sha256,
            "derived_sha256": record.derived_sha256,
            "textgrid_sha256": record.textgrid_sha256,
        },
    }


def generate_examples(
    records: Iterable[AlignmentRecord], registry_version: str, pipeline_version: str
) -> Iterator[dict[str, Any]]:
    for record in records:
        yield build_example(record, registry_version, pipeline_version)


def build_internal_dataset(
    records: list[AlignmentRecord],
    *,
    registry_version: str,
    pipeline_version: str,
    output_path: Path,
    split_manifest: SplitManifest | None = None,
) -> int:
    if not records:
        raise DatasetBuildError("No QC-passed records are available")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix=".hf-cache-", dir=output_path.parent) as cache_dir:
            if split_manifest is None:
                dataset = Dataset.from_generator(
                    lambda: generate_examples(records, registry_version, pipeline_version),
                    cache_dir=cache_dir,
                )
                dataset.save_to_disk(str(output_path))
            else:
                validate_no_speaker_overlap(split_manifest.speakers)
                missing = {record.speaker_id for record in records} - set(split_manifest.speakers)
                if missing:
                    raise DatasetBuildError("Split manifest does not cover every speaker")
                split_names = sorted(set(split_manifest.speakers.values()))
                dataset_dict = DatasetDict(
                    {
                        split: Dataset.from_generator(
                            lambda selected=split: generate_examples(
                                [
                                    record
                                    for record in records
                                    if split_manifest.speakers[record.speaker_id] == selected
                                ],
                                registry_version,
                                pipeline_version,
                            ),
                            cache_dir=cache_dir,
                        )
                        for split in split_names
                    }
                )
                dataset_dict.save_to_disk(str(output_path))
    except DatasetBuildError:
        raise
    except Exception as exc:
        raise DatasetBuildError() from exc
    return len(records)


def write_failure_manifest(records: list[AlignmentRecord], path: Path) -> None:
    failures = [
        {
            "recording_id": record.recording_id,
            "batch_id": record.batch_id,
            "status": record.status,
            "failure_code": record.failure_code,
        }
        for record in records
        if record.status != AlignmentStatus.READY_FOR_ANNOTATION.value
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"failures": failures}, indent=2, sort_keys=True) + "\n")
