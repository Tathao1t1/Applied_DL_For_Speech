from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.core.exceptions import (
    ExistingDerivativeMismatchError,
    OutputQcError,
    ProcessingError,
    PublicationPreconditionError,
    ScientificProcessingError,
    SourceHashMismatchError,
    TransientProcessingError,
    TransientStorageError,
)
from app.core.logging import logger
from app.db.models import ProcessingRecord, ProcessingStatus
from app.db.repository import ProcessingRepository
from app.dsp.qc import validate_serialized_output
from app.dsp.quantization import quantize_pcm16
from app.dsp.resampling import (
    calculate_expected_frames,
    calculate_resample_ratio,
    resample_waveform,
)
from app.dsp.wav_io import inspect_output, read_and_validate_source, write_pcm16_wav
from app.services.checksum import sha256_file
from app.services.provenance import build_provenance
from app.storage.base import ResearchStorage


@dataclass(frozen=True, slots=True)
class ProcessingOutcome:
    recording_id: str
    status: str
    idempotent: bool = False
    error_code: str | None = None


class ProcessingService:
    def __init__(
        self,
        settings: Settings,
        repository: ProcessingRepository,
        storage: ResearchStorage,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.storage = storage

    def process(self, recording_id: str) -> ProcessingOutcome:
        logger.info("TASK_RECEIVED", extra={"recording_id": recording_id})
        claim = self.repository.claim(recording_id, self.settings.processing_lease_seconds)
        record = claim.record
        if record is None:
            return ProcessingOutcome(recording_id, "NOT_FOUND", error_code="RECORD_NOT_FOUND")
        if not claim.claimed:
            return self._handle_unclaimed(record)

        logger.info("TASK_CLAIMED", extra={"recording_id": recording_id})
        try:
            outcome = self._process_claimed(record)
        except ScientificProcessingError as exc:
            self.repository.mark_needs_review(recording_id, exc.code)
            logger.warning(
                "TASK_NEEDS_REVIEW",
                extra={"recording_id": recording_id, "error_code": exc.code},
            )
            return ProcessingOutcome(
                recording_id, ProcessingStatus.NEEDS_REVIEW.value, error_code=exc.code
            )
        except (TransientProcessingError, OperationalError) as exc:
            code = exc.code if isinstance(exc, ProcessingError) else "DATABASE_TRANSIENT_FAILURE"
            try:
                self.repository.mark_retryable(recording_id, code)
            except OperationalError:
                logger.exception(
                    "RETRY_STATE_COMMIT_FAILED",
                    extra={"recording_id": recording_id, "error_code": code},
                )
            logger.warning(
                "TASK_RETRY",
                extra={"recording_id": recording_id, "error_code": code},
            )
            raise
        logger.info("TASK_COMPLETED", extra={"recording_id": recording_id})
        return outcome

    def _handle_unclaimed(self, record: ProcessingRecord) -> ProcessingOutcome:
        if record.processing_status == ProcessingStatus.COMPLETED.value:
            try:
                self._validate_completed(record)
            except ScientificProcessingError as exc:
                self.repository.mark_needs_review(record.recording_id, exc.code)
                return ProcessingOutcome(
                    record.recording_id,
                    ProcessingStatus.NEEDS_REVIEW.value,
                    error_code=exc.code,
                )
            return ProcessingOutcome(
                record.recording_id, ProcessingStatus.COMPLETED.value, idempotent=True
            )
        return ProcessingOutcome(record.recording_id, record.processing_status, idempotent=True)

    def _validate_completed(self, record: ProcessingRecord) -> None:
        if not record.derived_sha256 or not record.derived_object_path:
            raise OutputQcError("COMPLETED_DERIVATIVE_METADATA_MISSING")
        if not self.storage.derived_exists(record.recording_id):
            raise OutputQcError("COMPLETED_DERIVATIVE_MISSING")
        with tempfile.TemporaryDirectory(prefix="capt-phase3-verify-") as directory:
            downloaded = Path(directory) / "derived.wav"
            self.storage.fetch_derived(record.recording_id, downloaded)
            info = inspect_output(downloaded)
            if info.sample_rate != self.settings.target_sample_rate:
                raise OutputQcError("OUTPUT_SAMPLE_RATE_INVALID")
            if info.channels != 1:
                raise OutputQcError("OUTPUT_CHANNEL_INVALID")
            if info.subtype != "PCM_16" or info.file_size <= 44:
                raise OutputQcError("OUTPUT_ENCODING_INVALID")
            if self._checksum(downloaded) != record.derived_sha256:
                raise OutputQcError("COMPLETED_DERIVATIVE_HASH_MISMATCH")
            provenance = record.processing_provenance or {}
            output = provenance.get("output")
            if not isinstance(output, dict) or output.get("frame_count") != info.frame_count:
                raise OutputQcError("COMPLETED_DERIVATIVE_PROVENANCE_MISMATCH")

    def _process_claimed(self, record: ProcessingRecord) -> ProcessingOutcome:
        output_temp: Path | None = None
        with tempfile.TemporaryDirectory(prefix="capt-phase3-source-") as directory:
            source_path = Path(directory) / "source.wav"
            self.storage.fetch_raw_master(record.source_object_path, source_path)
            logger.info("SOURCE_FETCHED", extra={"recording_id": record.recording_id})
            actual_source_hash = self._checksum(source_path)
            if actual_source_hash != record.source_sha256:
                raise SourceHashMismatchError()
            logger.info("SOURCE_HASH_VERIFIED", extra={"recording_id": record.recording_id})

            source = read_and_validate_source(source_path, self.settings.max_duration_seconds)
            if source.sample_rate != record.source_sample_rate:
                raise OutputQcError("SOURCE_SAMPLE_RATE_MISMATCH")
            if record.source_encoding not in {"IEEE_FLOAT_32", "FLOAT", "FLOAT32"}:
                raise OutputQcError("SOURCE_ENCODING_METADATA_MISMATCH")

            ratio = calculate_resample_ratio(source.sample_rate, self.settings.target_sample_rate)
            expected_frames = calculate_expected_frames(source.frame_count, ratio)
            logger.info("RESAMPLE_STARTED", extra={"recording_id": record.recording_id})
            try:
                resampled = resample_waveform(
                    source.waveform,
                    ratio,
                    window=self.settings.resample_window,
                    kaiser_beta=self.settings.resample_kaiser_beta,
                    padtype=self.settings.resample_padtype,
                )
            except (TypeError, ValueError) as exc:
                raise OutputQcError("RESAMPLE_FAILURE") from exc
            logger.info("RESAMPLE_COMPLETED", extra={"recording_id": record.recording_id})
            quantization = quantize_pcm16(resampled)
            if (
                self.settings.significant_clip_count > 0
                and quantization.clip_count >= self.settings.significant_clip_count
            ):
                raise OutputQcError("QUANTIZATION_CLIPPING_SIGNIFICANT")

            output_temp = self.storage.create_derivative_temp(record.recording_id)
            try:
                write_pcm16_wav(output_temp, quantization.pcm16, self.settings.target_sample_rate)
            except (OSError, RuntimeError) as exc:
                raise TransientStorageError("OUTPUT_WRITE_FAILURE") from exc
            logger.info("TEMP_OUTPUT_WRITTEN", extra={"recording_id": record.recording_id})
            try:
                output = inspect_output(output_temp)
                validate_serialized_output(
                    source=source,
                    output=output,
                    expected_frames=expected_frames,
                    target_sample_rate=self.settings.target_sample_rate,
                    frame_tolerance=self.settings.output_frame_tolerance,
                    duration_tolerance_seconds=self.settings.duration_tolerance_seconds,
                )
                derived_hash = self._checksum(output_temp)
                logger.info("QC_PASSED", extra={"recording_id": record.recording_id})
                provenance = build_provenance(
                    recording_id=record.recording_id,
                    settings=self.settings,
                    source=source,
                    source_sha256=actual_source_hash,
                    source_clipping_detected=record.source_clipping_detected,
                    ratio=ratio,
                    quantization=quantization,
                    output=output,
                    derived_sha256=derived_hash,
                )
                locator = self._reconcile_or_publish(record.recording_id, output_temp, derived_hash)
                self.repository.mark_completed(
                    record.recording_id,
                    derived_object_path=locator,
                    derived_sha256=derived_hash,
                    pipeline_version=self.settings.pipeline_version,
                    provenance=provenance,
                )
                logger.info("DB_COMMITTED", extra={"recording_id": record.recording_id})
            finally:
                if output_temp is not None:
                    self.storage.discard_temp(output_temp)
        return ProcessingOutcome(record.recording_id, ProcessingStatus.COMPLETED.value)

    def _reconcile_or_publish(
        self, recording_id: str, temporary_path: Path, expected_hash: str
    ) -> str:
        if self.storage.derived_exists(recording_id):
            self._verify_existing_matches(recording_id, expected_hash)
            return self.storage.derived_locator(recording_id)
        try:
            locator = self.storage.publish_derived(recording_id, temporary_path)
        except PublicationPreconditionError:
            self._verify_existing_matches(recording_id, expected_hash)
            return self.storage.derived_locator(recording_id)
        logger.info("DERIVED_PUBLISHED", extra={"recording_id": recording_id})
        return locator

    def _verify_existing_matches(self, recording_id: str, expected_hash: str) -> None:
        with tempfile.TemporaryDirectory(prefix="capt-phase3-reconcile-") as directory:
            path = Path(directory) / "existing.wav"
            self.storage.fetch_derived(recording_id, path)
            info = inspect_output(path)
            if (
                info.sample_rate != self.settings.target_sample_rate
                or info.channels != 1
                or info.subtype != "PCM_16"
                or info.file_size <= 44
                or self._checksum(path) != expected_hash
            ):
                raise ExistingDerivativeMismatchError()

    def _checksum(self, path: Path) -> str:
        try:
            return sha256_file(path, self.settings.checksum_chunk_size)
        except OSError as exc:
            raise TransientStorageError("CHECKSUM_IO_FAILURE") from exc
