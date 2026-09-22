from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import UploadFile
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import AudioValidationError, MetadataValidationError, PayloadTooLargeError
from app.schemas.block_incoming import IncomingBlockUploadMetadata
from app.schemas.block_research import (
    ResearchBlockCaptureMetrics,
    ResearchBlockClientDevice,
    ResearchBlockMetadata,
    ResearchBlockTiming,
    ResearchPromptWindow,
)
from app.schemas.incoming import IncomingUploadMetadata
from app.schemas.principal import UploadPrincipal
from app.schemas.research import (
    ResearchAudioMetadata,
    ResearchClientDevice,
    ResearchMetadata,
)
from app.services.checksum import IncrementalSha256
from app.services.idempotency import IdempotencyCoordinator, idempotency_digest
from app.services.sanitizer import (
    SanitizedBlockMetadata,
    SanitizedIncomingMetadata,
    sanitize_block_metadata,
    sanitize_metadata,
)
from app.services.wav_validator import StreamingWavValidator, WavInfo
from app.storage.base import ResearchStorage


@dataclass(frozen=True, slots=True)
class IngestionOutcome:
    size_bytes: int
    replayed: bool = False


class IngestionService:
    def __init__(
        self,
        *,
        settings: Settings,
        storage: ResearchStorage,
        idempotency: IdempotencyCoordinator | None = None,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.idempotency = idempotency or IdempotencyCoordinator()

    def parse_metadata(self, metadata_json: str) -> IncomingUploadMetadata:
        if len(metadata_json.encode("utf-8")) > self.settings.max_metadata_bytes:
            raise MetadataValidationError("Metadata field exceeds its size limit")
        try:
            return IncomingUploadMetadata.model_validate_json(metadata_json)
        except (ValidationError, ValueError) as exc:
            raise MetadataValidationError() from exc

    def parse_block_metadata(self, metadata_json: str) -> IncomingBlockUploadMetadata:
        if len(metadata_json.encode("utf-8")) > self.settings.max_metadata_bytes:
            raise MetadataValidationError("Metadata file exceeds its size limit")
        try:
            return IncomingBlockUploadMetadata.model_validate_json(metadata_json)
        except (ValidationError, ValueError) as exc:
            raise MetadataValidationError() from exc

    async def ingest(
        self,
        *,
        audio_file: UploadFile,
        metadata_json: str,
        principal: UploadPrincipal,
        idempotency_key: str | None,
    ) -> IngestionOutcome:
        incoming = self.parse_metadata(metadata_json)
        sanitized = sanitize_metadata(incoming)
        digest = idempotency_digest(idempotency_key)

        async with self.idempotency.hold(digest):
            if digest and await self.storage.idempotency_committed(digest):
                return IngestionOutcome(size_bytes=0, replayed=True)
            return await self._ingest_new(
                audio_file=audio_file,
                incoming=incoming,
                sanitized=sanitized,
                principal=principal,
                idempotency_digest_value=digest,
            )

    async def ingest_block(
        self,
        *,
        audio_file: UploadFile,
        metadata_json: str,
        principal: UploadPrincipal,
        idempotency_key: str | None,
    ) -> IngestionOutcome:
        incoming = self.parse_block_metadata(metadata_json)
        sanitized = sanitize_block_metadata(incoming)
        digest = idempotency_digest(f"block~{idempotency_key}" if idempotency_key else None)

        async with self.idempotency.hold(digest):
            if digest and await self.storage.idempotency_committed(digest):
                return IngestionOutcome(size_bytes=0, replayed=True)
            return await self._ingest_new_block(
                audio_file=audio_file,
                incoming=incoming,
                sanitized=sanitized,
                principal=principal,
                idempotency_digest_value=digest,
            )

    async def _ingest_new(
        self,
        *,
        audio_file: UploadFile,
        incoming: IncomingUploadMetadata,
        sanitized: SanitizedIncomingMetadata,
        principal: UploadPrincipal,
        idempotency_digest_value: str | None,
    ) -> IngestionOutcome:
        recording_id = str(uuid.uuid4())
        checksum = IncrementalSha256()
        wav_validator = StreamingWavValidator()
        total_bytes = 0

        async def validated_chunks() -> AsyncIterator[bytes]:
            nonlocal total_bytes
            while True:
                chunk = await audio_file.read(self.settings.chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > self.settings.max_upload_bytes:
                    raise PayloadTooLargeError()
                checksum.update(chunk)
                wav_validator.feed(chunk)
                yield chunk

        staged = None
        try:
            staged = await self.storage.stage_audio(recording_id, validated_chunks())
            wav_info = wav_validator.finalize()
            self._cross_validate(incoming, wav_info)
            research = self._build_research_metadata(
                recording_id=recording_id,
                principal=principal,
                sanitized=sanitized,
                wav_info=wav_info,
                size_bytes=total_bytes,
                sha256=checksum.hexdigest,
            )
            metadata_bytes = json.dumps(
                research.model_dump(mode="json"),
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            await self.storage.commit(staged, metadata_bytes, idempotency_digest_value)
            return IngestionOutcome(size_bytes=total_bytes)
        finally:
            if staged is not None:
                await self.storage.cleanup(recording_id)

    def _cross_validate(self, incoming: IncomingUploadMetadata, wav: WavInfo) -> None:
        if wav.channels != incoming.audio.channel_count:
            raise AudioValidationError("WAV channel count does not match metadata")
        if wav.sample_rate != incoming.audio.context_sample_rate:
            raise AudioValidationError("WAV sample rate does not match metadata")
        if incoming.audio.wav_encoding != "IEEE_FLOAT_32":
            raise AudioValidationError("WAV encoding does not match metadata")
        if abs(wav.duration_ms - incoming.audio.duration_ms) > self.settings.duration_tolerance_ms:
            raise AudioValidationError("WAV duration does not match metadata")
        if wav.duration_ms > self.settings.max_wav_duration_ms:
            raise AudioValidationError("WAV duration exceeds the Phase 1 maximum")

    async def _ingest_new_block(
        self,
        *,
        audio_file: UploadFile,
        incoming: IncomingBlockUploadMetadata,
        sanitized: SanitizedBlockMetadata,
        principal: UploadPrincipal,
        idempotency_digest_value: str | None,
    ) -> IngestionOutcome:
        recording_id = str(uuid.uuid4())
        checksum = IncrementalSha256()
        wav_validator = StreamingWavValidator()
        total_bytes = 0

        async def validated_chunks() -> AsyncIterator[bytes]:
            nonlocal total_bytes
            while True:
                chunk = await audio_file.read(self.settings.chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > self.settings.max_block_upload_bytes:
                    raise PayloadTooLargeError()
                checksum.update(chunk)
                wav_validator.feed(chunk)
                yield chunk

        staged = None
        try:
            staged = await self.storage.stage_audio(recording_id, validated_chunks())
            wav_info = wav_validator.finalize()
            self._cross_validate_block(incoming, wav_info)
            research = self._build_block_research_metadata(
                recording_id=recording_id,
                principal=principal,
                sanitized=sanitized,
                wav_info=wav_info,
                size_bytes=total_bytes,
                sha256=checksum.hexdigest,
            )
            metadata_bytes = json.dumps(
                research.model_dump(mode="json"),
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            await self.storage.commit(staged, metadata_bytes, idempotency_digest_value)
            return IngestionOutcome(size_bytes=total_bytes)
        finally:
            if staged is not None:
                await self.storage.cleanup(recording_id)

    def _cross_validate_block(
        self,
        incoming: IncomingBlockUploadMetadata,
        wav: WavInfo,
    ) -> None:
        if wav.channels != incoming.audio.channel_count:
            raise AudioValidationError("WAV channel count does not match metadata")
        if wav.sample_rate != incoming.audio.context_sample_rate:
            raise AudioValidationError("WAV sample rate does not match metadata")
        if abs(wav.duration_ms - incoming.audio.duration_ms) > self.settings.duration_tolerance_ms:
            raise AudioValidationError("WAV duration does not match metadata")
        if wav.duration_ms > self.settings.max_block_wav_duration_ms:
            raise AudioValidationError("WAV duration exceeds the prompt-block maximum")

    @staticmethod
    def _build_research_metadata(
        *,
        recording_id: str,
        principal: UploadPrincipal,
        sanitized: SanitizedIncomingMetadata,
        wav_info: WavInfo,
        size_bytes: int,
        sha256: str,
    ) -> ResearchMetadata:
        return ResearchMetadata(
            schema_version="1.0",
            ingestion_schema_version="1.0",
            recorder_version=sanitized.recorder_version,
            prompt_registry_version=sanitized.prompt_registry_version,
            speaker_id=principal.speaker_id,
            recording_id=recording_id,
            prompt_id=sanitized.prompt_id,
            attempt_number=sanitized.attempt_number,
            user_rerecord_count=sanitized.user_rerecord_count,
            technical_retry_count=sanitized.technical_retry_count,
            audio=ResearchAudioMetadata(
                sample_rate=wav_info.sample_rate,
                channel_count=1,
                wav_encoding="IEEE_FLOAT_32",
                duration_ms=wav_info.duration_ms,
                size_bytes=size_bytes,
                sha256=sha256,
            ),
            client_device=ResearchClientDevice(
                platform_hint=sanitized.platform_hint,
                dsp_control_status=sanitized.dsp_control_status,
                suspected_wireless_input=sanitized.suspected_wireless_input,
                requested_constraints=sanitized.requested_constraints,
                actual_settings=sanitized.actual_settings,
            ),
            qc_metrics=sanitized.qc_metrics,
        )

    @staticmethod
    def _build_block_research_metadata(
        *,
        recording_id: str,
        principal: UploadPrincipal,
        sanitized: SanitizedBlockMetadata,
        wav_info: WavInfo,
        size_bytes: int,
        sha256: str,
    ) -> ResearchBlockMetadata:
        return ResearchBlockMetadata(
            schema_version="2.1",
            ingestion_schema_version="2.1",
            recorder_version=sanitized.recorder_version,
            recording_type="PROMPT_BLOCK",
            prompt_registry_version=sanitized.prompt_registry_version,
            speaker_id=principal.speaker_id,
            recording_id=recording_id,
            block_id=sanitized.block_id,
            block_index=sanitized.block_index,
            block_attempt_number=sanitized.block_attempt_number,
            prompt_windows=tuple(
                ResearchPromptWindow(**window.model_dump())
                for window in sanitized.prompt_windows
            ),
            timing=ResearchBlockTiming(**sanitized.timing.model_dump()),
            calibration_qc=sanitized.calibration_qc,
            audio=ResearchAudioMetadata(
                sample_rate=wav_info.sample_rate,
                channel_count=1,
                wav_encoding="IEEE_FLOAT_32",
                duration_ms=wav_info.duration_ms,
                size_bytes=size_bytes,
                sha256=sha256,
            ),
            client_device=ResearchBlockClientDevice(
                platform_hint=sanitized.platform_hint,
                dsp_control_status=sanitized.dsp_control_status,
                suspected_wireless_input=sanitized.suspected_wireless_input,
                requested_constraints=sanitized.requested_constraints,
                actual_settings=sanitized.actual_settings,
            ),
            capture_metrics=ResearchBlockCaptureMetrics(
                **sanitized.capture_metrics.model_dump()
            ),
        )
