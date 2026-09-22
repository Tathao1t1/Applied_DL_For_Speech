from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Protocol

from app.alignment.corpus_builder import CorpusWorkspace, build_corpus
from app.alignment.manifest import build_manifest
from app.alignment.mfa_runner import CommandResult, ValidationResult
from app.alignment.provenance import build_batch_provenance
from app.alignment.qc import reconcile_counts, validate_alignment
from app.alignment.schema import AlignmentManifest, ReadyRecording
from app.alignment.textgrid_parser import parse_textgrid
from app.core.config import RunMode, Settings
from app.core.errors import (
    MfaOovFoundError,
    MfaValidationFailedError,
    Phase4Error,
    TextGridMissingError,
)
from app.core.logging import logger
from app.datasets.builder import build_internal_dataset, write_failure_manifest
from app.db.models import AlignmentStatus
from app.db.repository import AlignmentRepository
from app.prompts.registry import PromptRegistry
from app.services.checksum import sha256_file
from app.storage.base import Phase4Storage


class AlignmentRunner(Protocol):
    def check_version(self) -> str: ...

    def validate(
        self,
        *,
        batch_id: str,
        corpus_path: Path,
        validation_output: Path,
        expected_files: int,
        speaker_count: int,
    ) -> ValidationResult: ...

    def align(
        self, *, batch_id: str, corpus_path: Path, alignment_output: Path
    ) -> CommandResult: ...


class AlignmentService:
    def __init__(
        self,
        settings: Settings,
        repository: AlignmentRepository,
        storage: Phase4Storage,
        runner: AlignmentRunner,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.storage = storage
        self.runner = runner

    def run(
        self,
        *,
        mode: RunMode,
        registry: PromptRegistry,
        ready_records: list[ReadyRecording],
        batch_id: str | None = None,
    ) -> AlignmentManifest:
        registry.require_ready(mode, self.settings.prompt_registry_ready)
        logger.info("REGISTRY_VALIDATED")
        manifest = build_manifest(
            ready_records, registry, self.settings.phase4_pipeline_version, batch_id
        )
        self.repository.create_batch(manifest, mode)
        self.storage.store_json(manifest.batch_id, "manifest.json", manifest.to_dict())
        logger.info("BATCH_CREATED", extra={"batch_id": manifest.batch_id})
        try:
            self._execute(manifest, registry)
        except Phase4Error as exc:
            status = (
                AlignmentStatus.VALIDATION_FAILED
                if isinstance(exc, MfaValidationFailedError | MfaOovFoundError)
                else AlignmentStatus.NEEDS_REVIEW
            )
            self.repository.set_batch_status(manifest.batch_id, status, error_code=exc.code)
            self.repository.set_all_record_status(
                manifest.batch_id, AlignmentStatus.NEEDS_REVIEW, failure_code=exc.code
            )
            raise
        return manifest

    def _execute(self, manifest: AlignmentManifest, registry: PromptRegistry) -> None:
        with tempfile.TemporaryDirectory(
            prefix="capt-phase4-", dir=self.settings.mfa_temp_root
        ) as directory:
            root = Path(directory)
            corpus = build_corpus(
                manifest,
                root,
                self.storage,
                self.settings.checksum_chunk_size,
            )
            self.repository.set_batch_status(manifest.batch_id, AlignmentStatus.CORPUS_READY)
            self.repository.set_all_record_status(manifest.batch_id, AlignmentStatus.CORPUS_READY)
            logger.info("CORPUS_MATERIALIZED", extra={"batch_id": manifest.batch_id})
            mfa_version = self.runner.check_version()
            provenance = build_batch_provenance(
                settings=self.settings,
                batch_id=manifest.batch_id,
                registry_version=registry.version,
                mfa_version=mfa_version,
                recording_count=len(manifest.recordings),
                speaker_count=corpus.speaker_count,
            )
            validation = self._validate(manifest, corpus, root)
            alignment_command = self._align(manifest, corpus, root)
            aligned, failed = self._parse_and_qc(manifest, corpus, root / "aligned")
            accounting = reconcile_counts(len(manifest.recordings), aligned, failed)
            records = self.repository.records(manifest.batch_id)
            successful = [
                record
                for record in records
                if record.status == AlignmentStatus.READY_FOR_ANNOTATION.value
            ]
            dataset_path = self.settings.dataset_output_root / manifest.batch_id
            if successful:
                logger.info("DATASET_BUILD_STARTED", extra={"batch_id": manifest.batch_id})
                build_internal_dataset(
                    successful,
                    registry_version=registry.version,
                    pipeline_version=self.settings.phase4_pipeline_version,
                    output_path=dataset_path,
                )
                logger.info("DATASET_BUILD_COMPLETED", extra={"batch_id": manifest.batch_id})
            write_failure_manifest(
                records, dataset_path.parent / f"{manifest.batch_id}.failures.json"
            )
            provenance["validation"] = validation.summary()
            provenance["alignment"] = {
                **accounting,
                "command": alignment_command.summary(),
            }
            self.storage.store_json(manifest.batch_id, "provenance.json", provenance)
            final_status = (
                AlignmentStatus.READY_FOR_ANNOTATION if successful else AlignmentStatus.NEEDS_REVIEW
            )
            self.repository.set_batch_status(
                manifest.batch_id,
                final_status,
                values={
                    "aligned_recordings": aligned,
                    "needs_review": failed,
                    "validation_summary": validation.summary(),
                    "alignment_summary": provenance["alignment"],
                    "provenance": provenance,
                },
            )

    def _validate(
        self, manifest: AlignmentManifest, corpus: CorpusWorkspace, root: Path
    ) -> ValidationResult:
        self.repository.set_batch_status(manifest.batch_id, AlignmentStatus.VALIDATING)
        logger.info("MFA_VALIDATION_STARTED", extra={"batch_id": manifest.batch_id})
        result = self.runner.validate(
            batch_id=manifest.batch_id,
            corpus_path=corpus.corpus_path,
            validation_output=root / "validation",
            expected_files=len(manifest.recordings),
            speaker_count=corpus.speaker_count,
        )
        self.storage.store_text(manifest.batch_id, "validation/stdout.log", result.command.stdout)
        self.storage.store_text(manifest.batch_id, "validation/stderr.log", result.command.stderr)
        self.storage.store_json(manifest.batch_id, "validation/summary.json", result.summary())
        logger.info("MFA_VALIDATION_COMPLETED", extra={"batch_id": manifest.batch_id})
        return result

    def _align(
        self, manifest: AlignmentManifest, corpus: CorpusWorkspace, root: Path
    ) -> CommandResult:
        self.repository.set_batch_status(manifest.batch_id, AlignmentStatus.ALIGNING)
        self.repository.set_all_record_status(manifest.batch_id, AlignmentStatus.ALIGNING)
        logger.info("MFA_ALIGNMENT_STARTED", extra={"batch_id": manifest.batch_id})
        result = self.runner.align(
            batch_id=manifest.batch_id,
            corpus_path=corpus.corpus_path,
            alignment_output=root / "aligned",
        )
        self.storage.store_text(manifest.batch_id, "alignment/stdout.log", result.stdout)
        self.storage.store_text(manifest.batch_id, "alignment/stderr.log", result.stderr)
        self.storage.store_json(manifest.batch_id, "alignment/summary.json", result.summary())
        self.repository.set_batch_status(manifest.batch_id, AlignmentStatus.ALIGNED)
        self.repository.set_all_record_status(manifest.batch_id, AlignmentStatus.ALIGNED)
        logger.info("MFA_ALIGNMENT_COMPLETED", extra={"batch_id": manifest.batch_id})
        return result

    def _parse_and_qc(
        self, manifest: AlignmentManifest, corpus: CorpusWorkspace, output_root: Path
    ) -> tuple[int, int]:
        aligned = 0
        failed = 0
        for record in manifest.recordings:
            textgrid_path = output_root / record.speaker_id / f"{record.recording_id}.TextGrid"
            try:
                if not textgrid_path.is_file():
                    raise TextGridMissingError()
                textgrid_hash = sha256_file(textgrid_path, self.settings.checksum_chunk_size)
                locator = self.storage.store_file(
                    manifest.batch_id,
                    f"textgrids/{record.recording_id}.TextGrid",
                    textgrid_path,
                )
                parsed = parse_textgrid(
                    textgrid_path,
                    word_tier_aliases=self.settings.word_tier_aliases,
                    phone_tier_aliases=self.settings.phone_tier_aliases,
                )
                validate_alignment(
                    parsed,
                    audio_duration=corpus.audio_durations[record.recording_id],
                    tolerance=self.settings.textgrid_time_tolerance_seconds,
                )
                payload = parsed.to_dict()
                self.storage.store_json(
                    manifest.batch_id, f"parsed/{record.recording_id}.json", payload
                )
                self.repository.complete_record(
                    manifest.batch_id,
                    record.recording_id,
                    textgrid_object_path=locator,
                    textgrid_sha256=textgrid_hash,
                    parsed_alignment=payload,
                )
                aligned += 1
                logger.info(
                    "ALIGNMENT_QC_PASSED",
                    extra={"batch_id": manifest.batch_id, "recording_id": record.recording_id},
                )
            except Phase4Error as exc:
                self.repository.fail_record(manifest.batch_id, record.recording_id, exc.code)
                failed += 1
                logger.warning(
                    "ALIGNMENT_QC_FAILED",
                    extra={
                        "batch_id": manifest.batch_id,
                        "recording_id": record.recording_id,
                        "error_code": exc.code,
                    },
                )
        return aligned, failed
