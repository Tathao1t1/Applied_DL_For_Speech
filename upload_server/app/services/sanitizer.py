from __future__ import annotations

from dataclasses import dataclass

from app.schemas.block_incoming import (
    BlockCalibrationQC,
    BlockCaptureMetrics,
    BlockTiming,
    IncomingBlockUploadMetadata,
    PromptWindow,
)
from app.schemas.incoming import (
    ActualAudioSettings,
    IncomingUploadMetadata,
    QCMetrics,
    RequestedConstraints,
)


@dataclass(frozen=True, slots=True)
class SanitizedIncomingMetadata:
    schema_version: str
    recorder_version: str
    prompt_registry_version: str
    prompt_id: str
    attempt_number: int
    user_rerecord_count: int
    technical_retry_count: int
    platform_hint: str
    dsp_control_status: str
    suspected_wireless_input: bool
    requested_constraints: RequestedConstraints
    actual_settings: ActualAudioSettings
    qc_metrics: QCMetrics


@dataclass(frozen=True, slots=True)
class SanitizedBlockMetadata:
    recorder_version: str
    prompt_registry_version: str
    block_id: str
    block_index: int
    block_attempt_number: int
    prompt_windows: tuple[PromptWindow, ...]
    timing: BlockTiming
    calibration_qc: BlockCalibrationQC
    platform_hint: str
    dsp_control_status: str
    suspected_wireless_input: bool
    requested_constraints: RequestedConstraints
    actual_settings: ActualAudioSettings
    capture_metrics: BlockCaptureMetrics


def sanitize_metadata(metadata: IncomingUploadMetadata) -> SanitizedIncomingMetadata:
    """Select only Tier-2 fields; session/UA/audit extras have no output path."""
    return SanitizedIncomingMetadata(
        schema_version=metadata.schema_version,
        recorder_version=metadata.recorder_version,
        prompt_registry_version=metadata.prompt_registry_version,
        prompt_id=metadata.prompt_id,
        attempt_number=metadata.attempt_number,
        user_rerecord_count=metadata.user_rerecord_count,
        technical_retry_count=metadata.technical_retry_count,
        platform_hint=metadata.client_device.platform_hint,
        dsp_control_status=metadata.client_device.dsp_control_status,
        suspected_wireless_input=metadata.client_device.suspected_wireless_input,
        requested_constraints=metadata.client_device.requested_constraints,
        actual_settings=metadata.client_device.actual_settings,
        qc_metrics=metadata.qc_metrics,
    )


def sanitize_block_metadata(metadata: IncomingBlockUploadMetadata) -> SanitizedBlockMetadata:
    """Remove session identifiers, user-agent text, and browser audit details."""
    return SanitizedBlockMetadata(
        recorder_version=metadata.recorder_version,
        prompt_registry_version=metadata.prompt_registry_version,
        block_id=metadata.block_id,
        block_index=metadata.block_index,
        block_attempt_number=metadata.block_attempt_number,
        prompt_windows=tuple(metadata.prompt_windows),
        timing=metadata.timing,
        calibration_qc=metadata.calibration_qc,
        platform_hint=metadata.client_device.platform_hint,
        dsp_control_status=metadata.client_device.dsp_control_status,
        suspected_wireless_input=metadata.client_device.suspected_wireless_input,
        requested_constraints=metadata.client_device.requested_constraints,
        actual_settings=metadata.client_device.actual_settings,
        capture_metrics=metadata.capture_metrics,
    )
