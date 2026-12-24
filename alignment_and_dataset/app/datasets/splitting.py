from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class SplitManifest:
    split_version: str
    random_seed: int
    speakers: dict[str, str]


def assign_speaker_splits(
    speaker_ids: set[str],
    *,
    split_version: str,
    random_seed: int,
    split_weights: dict[str, float],
) -> SplitManifest:
    if not speaker_ids:
        raise ValueError("At least one speaker is required")
    if not split_version.strip() or not split_weights:
        raise ValueError("Split version and caller-selected weights are required")
    if any(weight < 0 for weight in split_weights.values()) or sum(split_weights.values()) <= 0:
        raise ValueError("Split weights must be non-negative with a positive sum")
    speakers = sorted(speaker_ids)
    random.Random(random_seed).shuffle(speakers)  # noqa: S311 - deterministic ML split, not crypto
    total_weight = sum(split_weights.values())
    raw_counts = {
        name: len(speakers) * weight / total_weight for name, weight in split_weights.items()
    }
    counts = {name: int(value) for name, value in raw_counts.items()}
    remainder = len(speakers) - sum(counts.values())
    priority = sorted(
        split_weights, key=lambda name: (raw_counts[name] - counts[name], name), reverse=True
    )
    for name in priority[:remainder]:
        counts[name] += 1
    assignments: dict[str, str] = {}
    offset = 0
    for name in split_weights:
        for speaker in speakers[offset : offset + counts[name]]:
            assignments[speaker] = name
        offset += counts[name]
    validate_no_speaker_overlap(assignments)
    return SplitManifest(split_version, random_seed, assignments)


def validate_no_speaker_overlap(assignments: dict[str, str]) -> None:
    by_split: dict[str, set[str]] = {}
    for speaker, split in assignments.items():
        if not speaker or not split:
            raise ValueError("Speaker and split names cannot be blank")
        by_split.setdefault(split, set()).add(speaker)
    split_names = sorted(by_split)
    for index, left in enumerate(split_names):
        for right in split_names[index + 1 :]:
            if by_split[left] & by_split[right]:
                raise ValueError("Speaker overlap detected")


def save_split_manifest(manifest: SplitManifest, path: Path) -> None:
    payload = json.dumps(asdict(manifest), indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text(encoding="utf-8") != payload:
            raise FileExistsError("Refusing to silently replace an existing split manifest")
        return
    path.write_text(payload, encoding="utf-8")
