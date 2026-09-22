from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType


def load_export_module() -> ModuleType:
    path = Path(__file__).parents[1] / "scripts" / "export_raw_masters.py"
    spec = importlib.util.spec_from_file_location("export_raw_masters", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_verified_pair_exports_without_overwriting(tmp_path: Path) -> None:
    exporter = load_export_module()
    source = tmp_path / "source"
    destination = tmp_path / "drive"
    source.mkdir()
    recording_id = "550e8400-e29b-41d4-a716-446655440000"
    audio = b"research-master"
    digest = hashlib.sha256(audio).hexdigest()
    (source / f"{recording_id}.wav").write_bytes(audio)
    metadata = {
        "recording_id": recording_id,
        "block_id": "BLK_001",
        "prompt_registry_version": "master-demo-script-60-v1.0",
        "audio": {"sha256": digest},
    }
    (source / f"{recording_id}.json").write_text(json.dumps(metadata), encoding="utf-8")

    pair = exporter.load_pairs(source)[0]
    assert exporter.export_pair(pair, destination, dry_run=False) == "exported"
    assert exporter.export_pair(pair, destination, dry_run=False) == "already_verified"
    exported = destination / "master-demo-script-60-v1.0" / recording_id
    assert (exported / "BLK_001.wav").read_bytes() == audio


def test_source_checksum_conflict_is_rejected(tmp_path: Path) -> None:
    exporter = load_export_module()
    recording_id = "550e8400-e29b-41d4-a716-446655440000"
    (tmp_path / f"{recording_id}.wav").write_bytes(b"wrong")
    (tmp_path / f"{recording_id}.json").write_text(
        json.dumps(
            {
                "recording_id": recording_id,
                "block_id": "BLK_001",
                "prompt_registry_version": "master-demo-script-60-v1.0",
                "audio": {"sha256": "a" * 64},
            }
        ),
        encoding="utf-8",
    )

    try:
        exporter.load_pairs(tmp_path)
    except ValueError as exc:
        assert "checksum mismatch" in str(exc)
    else:
        raise AssertionError("Expected a checksum failure")
