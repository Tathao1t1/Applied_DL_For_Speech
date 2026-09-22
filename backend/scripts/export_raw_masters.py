from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,160}$")


@dataclass(frozen=True, slots=True)
class MasterPair:
    recording_id: str
    block_id: str
    registry_version: str
    wav_path: Path
    json_path: Path
    expected_sha256: str


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_pairs(source: Path) -> list[MasterPair]:
    pairs: list[MasterPair] = []
    for metadata_path in sorted(source.glob("*.json")):
        audio_path = metadata_path.with_suffix(".wav")
        if not audio_path.is_file():
            raise ValueError(f"Missing WAV for {metadata_path.name}")
        metadata: dict[str, Any] = json.loads(metadata_path.read_text(encoding="utf-8"))
        recording_id = str(metadata.get("recording_id", ""))
        block_id = str(metadata.get("block_id", ""))
        registry_version = str(metadata.get("prompt_registry_version", ""))
        expected_sha256 = str(metadata.get("audio", {}).get("sha256", ""))
        if recording_id != metadata_path.stem:
            raise ValueError(f"Recording ID mismatch in {metadata_path.name}")
        safe_values = (recording_id, block_id, registry_version)
        if not all(SAFE_NAME.fullmatch(value) for value in safe_values):
            raise ValueError(f"Unsafe or missing identifier in {metadata_path.name}")
        if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
            raise ValueError(f"Missing SHA-256 in {metadata_path.name}")
        actual_sha256 = sha256_file(audio_path)
        if actual_sha256 != expected_sha256:
            raise ValueError(f"Source checksum mismatch for {audio_path.name}")
        pairs.append(
            MasterPair(
                recording_id=recording_id,
                block_id=block_id,
                registry_version=registry_version,
                wav_path=audio_path,
                json_path=metadata_path,
                expected_sha256=expected_sha256,
            )
        )
    return pairs


def copy_exclusive(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with source.open("rb") as source_handle, destination.open("xb") as destination_handle:
            shutil.copyfileobj(source_handle, destination_handle, length=1024 * 1024)
            destination_handle.flush()
            os.fsync(destination_handle.fileno())
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def export_pair(pair: MasterPair, destination_root: Path, *, dry_run: bool) -> str:
    destination_directory = (
        destination_root / pair.registry_version / pair.recording_id
    )
    destination_wav = destination_directory / f"{pair.block_id}.wav"
    destination_json = destination_directory / f"{pair.block_id}.json"

    if destination_wav.exists() or destination_json.exists():
        if not destination_wav.is_file() or not destination_json.is_file():
            raise FileExistsError(f"Incomplete destination pair for {pair.recording_id}")
        if sha256_file(destination_wav) != pair.expected_sha256:
            raise ValueError(f"Destination checksum conflict for {pair.recording_id}")
        if destination_json.read_bytes() != pair.json_path.read_bytes():
            raise ValueError(f"Destination metadata conflict for {pair.recording_id}")
        return "already_verified"

    if dry_run:
        return "would_export"

    try:
        copy_exclusive(pair.wav_path, destination_wav)
        copy_exclusive(pair.json_path, destination_json)
        if sha256_file(destination_wav) != pair.expected_sha256:
            raise ValueError(f"Copied checksum mismatch for {pair.recording_id}")
        os.chmod(destination_wav, 0o440)
        os.chmod(destination_json, 0o440)
    except Exception:
        destination_wav.unlink(missing_ok=True)
        destination_json.unlink(missing_ok=True)
        raise
    return "exported"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Copy verified immutable master pairs to a mounted restricted Drive folder."
    )
    parser.add_argument("--source", type=Path, default=Path("storage/RAW_MASTER"))
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-restricted-destination", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source = args.source.resolve()
    destination = args.destination.resolve()
    if not source.is_dir():
        raise SystemExit(f"Source directory does not exist: {source}")
    if source == destination or source in destination.parents:
        raise SystemExit("Destination must not be the source directory or one of its children")
    if not args.dry_run and not args.confirm_restricted_destination:
        raise SystemExit("Use --confirm-restricted-destination after checking Drive permissions")

    results = {"exported": 0, "already_verified": 0, "would_export": 0}
    for pair in load_pairs(source):
        result = export_pair(pair, destination, dry_run=args.dry_run)
        results[result] += 1
    print(json.dumps({"source": str(source), "destination": str(destination), **results}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
