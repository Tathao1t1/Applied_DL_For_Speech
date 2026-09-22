from __future__ import annotations

import argparse
import json
import uuid
from dataclasses import asdict

import numpy as np
import soundfile as sf

from app.core.config import Settings
from app.db.models import Base
from app.db.repository import ProcessingRepository
from app.db.session import create_database_engine, create_session_factory
from app.services.checksum import sha256_file
from app.services.processing_service import ProcessingService
from app.services.registration import enqueue_after_commit, register_committed_master
from app.storage.factory import build_storage


def _dependencies() -> tuple[Settings, ProcessingRepository, ProcessingService]:
    settings = Settings.from_environment()
    engine = create_database_engine(settings.database_url)
    repository = ProcessingRepository(create_session_factory(engine))
    return settings, repository, ProcessingService(settings, repository, build_storage(settings))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CAPT Phase 3 operations")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-local-db", help="create tables for a local SQLite demo")

    register = commands.add_parser("register", help="register a durably committed master")
    register.add_argument("recording_id")
    register.add_argument("source_object_path")
    register.add_argument("source_sha256")
    register.add_argument("source_sample_rate", type=int)

    process = commands.add_parser("process", help="process one recording synchronously")
    process.add_argument("recording_id")

    enqueue = commands.add_parser("enqueue", help="enqueue one recording")
    enqueue.add_argument("recording_id")
    pending = commands.add_parser("enqueue-pending", help="re-enqueue authoritative pending rows")
    pending.add_argument("--limit", type=int, default=100)

    synthetic = commands.add_parser("synthetic", help="create and process a safe synthetic tone")
    synthetic.add_argument("--sample-rate", type=int, default=48_000)
    synthetic.add_argument("--duration", type=float, default=1.0)
    synthetic.add_argument("--frequency", type=float, default=1_000.0)
    synthetic.add_argument("--enqueue", action="store_true")
    return parser


def main() -> None:
    args = _parser().parse_args()
    settings, repository, service = _dependencies()
    if args.command == "init-local-db":
        if not settings.database_url.startswith("sqlite"):
            raise SystemExit("Use `alembic upgrade head` for PostgreSQL")
        Base.metadata.create_all(create_database_engine(settings.database_url))
        print(json.dumps({"status": "initialized", "database": settings.database_url}))
        return
    if args.command == "register":
        register_committed_master(
            repository,
            recording_id=args.recording_id,
            source_object_path=args.source_object_path,
            source_sha256=args.source_sha256,
            source_sample_rate=args.source_sample_rate,
        )
        print(json.dumps({"recording_id": args.recording_id, "status": "PENDING"}))
        return
    if args.command == "process":
        print(json.dumps(asdict(service.process(args.recording_id)), sort_keys=True))
        return
    if args.command == "enqueue":
        enqueue_after_commit(args.recording_id)
        print(json.dumps({"recording_id": args.recording_id, "status": "ENQUEUED"}))
        return
    if args.command == "enqueue-pending":
        identifiers = (
            repository.pending_ids(args.limit)
            + repository.retryable_ids(args.limit)
            + repository.stale_processing_ids(settings.processing_lease_seconds, args.limit)
        )
        identifiers = list(dict.fromkeys(identifiers))
        for recording_id in identifiers:
            enqueue_after_commit(recording_id)
        print(json.dumps({"enqueued": len(identifiers)}))
        return
    _run_synthetic(args, settings, repository, service)


def _run_synthetic(
    args: argparse.Namespace,
    settings: Settings,
    repository: ProcessingRepository,
    service: ProcessingService,
) -> None:
    if settings.storage_backend != "local":
        raise SystemExit("The synthetic demo requires STORAGE_BACKEND=local")
    recording_id = str(uuid.uuid4())
    frame_count = round(args.sample_rate * args.duration)
    time_axis = np.arange(frame_count, dtype=np.float64) / args.sample_rate
    waveform = (0.25 * np.sin(2.0 * np.pi * args.frequency * time_axis)).astype(np.float32)
    settings.local_raw_master_root.mkdir(parents=True, exist_ok=True)
    source = settings.local_raw_master_root / f"{recording_id}.wav"
    sf.write(source, waveform, args.sample_rate, format="WAV", subtype="FLOAT")
    register_committed_master(
        repository,
        recording_id=recording_id,
        source_object_path=source.name,
        source_sha256=sha256_file(source, settings.checksum_chunk_size),
        source_sample_rate=args.sample_rate,
        source_encoding="IEEE_FLOAT_32",
        source_clipping_detected=False,
    )
    if args.enqueue:
        enqueue_after_commit(recording_id)
        result = {"recording_id": recording_id, "status": "PENDING", "queued": True}
    else:
        result = asdict(service.process(recording_id))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
