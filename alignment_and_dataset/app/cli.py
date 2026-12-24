from __future__ import annotations

import argparse
import json
import sys
import uuid
from dataclasses import asdict
from pathlib import Path

import numpy as np
import soundfile as sf
from sqlalchemy import text

from app.alignment.catalog import Phase3ReadyCatalog
from app.alignment.mfa_runner import MfaRunner
from app.alignment.service import AlignmentService
from app.core.config import Settings
from app.core.errors import Phase4Error, PromptRegistryNotReadyError
from app.db.models import Base
from app.db.repository import AlignmentRepository
from app.db.session import create_database_engine, create_session_factory
from app.development.fixture_mfa import DevelopmentFixtureMfaRunner
from app.prompts.registry import PromptRegistry
from app.prompts.vocabulary import build_oov_report, load_dictionary_words
from app.services.checksum import sha256_file
from app.storage.factory import build_storage


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CAPT Phase 4 alignment operations")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-local-db")
    commands.add_parser("check-mfa")
    validate = commands.add_parser("validate-registry")
    validate.add_argument("--mode", choices=["development", "production"], default="production")
    preflight = commands.add_parser("vocabulary-preflight")
    preflight.add_argument("--dictionary", type=Path, required=True)
    run = commands.add_parser("run-batch")
    run.add_argument("--mode", choices=["development", "production"], default="production")
    run.add_argument("--limit", type=int, default=1000)
    commands.add_parser("synthetic")
    return parser


def _run_cli() -> None:
    args = _parser().parse_args()
    settings = Settings.from_environment()
    engine = create_database_engine(settings.database_url)
    repository = AlignmentRepository(create_session_factory(engine))
    storage = build_storage(settings)
    if args.command == "init-local-db":
        if not settings.database_url.startswith("sqlite"):
            raise SystemExit("Use `alembic upgrade head` for PostgreSQL")
        Base.metadata.create_all(engine)
        print(json.dumps({"status": "initialized"}))
        return
    if args.command == "check-mfa":
        print(json.dumps({"mfa_version": MfaRunner(settings, storage).check_version()}))
        return
    if args.command == "validate-registry":
        if args.mode == "production" and not settings.prompt_registry_ready:
            raise PromptRegistryNotReadyError()
        registry = PromptRegistry.load(settings.prompt_registry_path)
        registry.require_ready(args.mode, settings.prompt_registry_ready)
        print(json.dumps({"registry_version": registry.version, "status": "VALID"}))
        return
    if args.command == "vocabulary-preflight":
        registry = PromptRegistry.load(settings.prompt_registry_path)
        report = build_oov_report(registry, load_dictionary_words(args.dictionary))
        print(json.dumps(asdict(report), indent=2))
        return
    if args.command == "run-batch":
        if args.mode == "production" and not settings.prompt_registry_ready:
            raise PromptRegistryNotReadyError()
        registry = PromptRegistry.load(settings.prompt_registry_path)
        excluded = repository.previously_ready_ids(settings.phase4_pipeline_version)
        ready = Phase3ReadyCatalog(engine, storage).select_ready(
            limit=args.limit, exclude_ids=excluded
        )
        service = AlignmentService(settings, repository, storage, MfaRunner(settings, storage))
        manifest = service.run(mode=args.mode, registry=registry, ready_records=ready)
        print(json.dumps({"batch_id": manifest.batch_id, "status": "COMPLETE"}))
        return
    _run_synthetic(settings, engine, repository, storage)


def main() -> None:
    try:
        _run_cli()
    except Phase4Error as exc:
        print(json.dumps({"error_code": exc.code}), file=sys.stderr)
        raise SystemExit(1) from None


def _run_synthetic(
    settings: Settings,
    engine: object,
    repository: AlignmentRepository,
    storage: object,
) -> None:
    if settings.storage_backend != "local":
        raise SystemExit("Synthetic mode requires local storage")
    from sqlalchemy import Engine

    from app.storage.local import LocalPhase4Storage

    if not isinstance(engine, Engine) or not isinstance(storage, LocalPhase4Storage):
        raise SystemExit("Synthetic mode could not initialize local dependencies")
    Base.metadata.create_all(engine)
    _create_development_phase3_table(engine)
    recording_id = str(uuid.uuid4())
    speaker_id = "SPK_TEST_ONLY"
    prompt_id = "TEST_001"
    derived_root = settings.dataset_output_root.parent / "synthetic-derived"
    derived_root.mkdir(parents=True, exist_ok=True)
    derived = derived_root / f"{recording_id}_16k.wav"
    axis = np.arange(16_000, dtype=np.float64) / 16_000
    samples = (0.1 * np.sin(2 * np.pi * 440 * axis)).astype(np.float32)
    sf.write(derived, samples, 16_000, subtype="PCM_16", format="WAV")
    source_hash = "0" * 64
    derived_hash = sha256_file(derived)
    settings.phase2_metadata_root.mkdir(parents=True, exist_ok=True)
    metadata = {
        "recording_id": recording_id,
        "speaker_id": speaker_id,
        "prompt_id": prompt_id,
        "audio": {"sha256": source_hash},
        "qc_metrics": {"overall_qc_class": "PASS", "snr_db": 30.0},
    }
    (settings.phase2_metadata_root / f"{recording_id}.json").write_text(
        json.dumps(metadata), encoding="utf-8"
    )
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO audio_processing_records "
                "(recording_id, source_sha256, derived_object_path, derived_sha256, "
                "derived_ready, processing_status, processing_provenance) "
                "VALUES (:id, :source, :path, :derived, true, 'COMPLETED', :provenance)"
            ),
            {
                "id": recording_id,
                "source": source_hash,
                "path": str(derived.resolve()),
                "derived": derived_hash,
                "provenance": json.dumps({"qc": {"quantization_clipping_detected": False}}),
            },
        )
    fixture_registry = Path(__file__).parents[1] / "test_fixtures" / "prompt_registry.json"
    registry = PromptRegistry.load(fixture_registry)
    ready = Phase3ReadyCatalog(engine, storage).select_ready()
    service = AlignmentService(settings, repository, storage, DevelopmentFixtureMfaRunner())
    manifest = service.run(
        mode="development", registry=registry, ready_records=ready, batch_id=None
    )
    batch = repository.batch(manifest.batch_id)
    if batch is None:
        raise RuntimeError("Synthetic batch state was not persisted")
    print(
        json.dumps(
            {
                "batch_id": manifest.batch_id,
                "status": batch.status,
                "warning": "SYNTHETIC_FIXTURE_NOT_RESEARCH_ALIGNMENT",
            }
        )
    )


def _create_development_phase3_table(engine: object) -> None:
    from sqlalchemy import Engine

    if not isinstance(engine, Engine):
        raise TypeError("Expected SQLAlchemy engine")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS audio_processing_records ("
                "recording_id VARCHAR(36) PRIMARY KEY, source_sha256 VARCHAR(64) NOT NULL, "
                "derived_object_path TEXT NOT NULL, derived_sha256 VARCHAR(64) NOT NULL, "
                "derived_ready BOOLEAN NOT NULL, processing_status VARCHAR(32) NOT NULL, "
                "processing_provenance JSON)"
            )
        )


if __name__ == "__main__":
    main()
