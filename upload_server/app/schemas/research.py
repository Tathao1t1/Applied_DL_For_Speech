from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.incoming import ActualAudioSettings, PromptId, QCMetrics, RequestedConstraints

ResearchModelConfig = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class ResearchAudioMetadata(BaseModel):
    model_config = ResearchModelConfig

    sample_rate: Annotated[int, Field(ge=8_000, le=192_000)]
    channel_count: Literal[1]
    wav_encoding: Literal["IEEE_FLOAT_32"]
    duration_ms: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    size_bytes: Annotated[int, Field(gt=0)]
    sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class ResearchClientDevice(BaseModel):
    model_config = ResearchModelConfig

    platform_hint: Literal["ios", "android", "windows", "macos", "linux", "unknown"]
    dsp_control_status: Literal["good", "partial", "unknown"]
    suspected_wireless_input: bool
    requested_constraints: RequestedConstraints
    actual_settings: ActualAudioSettings


class ResearchMetadata(BaseModel):
    model_config = ResearchModelConfig

    schema_version: Literal["1.0"]
    ingestion_schema_version: Literal["1.0"]
    recorder_version: str
    prompt_registry_version: Annotated[str, Field(min_length=1, max_length=128)]
    speaker_id: Annotated[str, Field(pattern=r"^SPK_[A-Za-z0-9_-]{3,64}$")]
    recording_id: Annotated[
        str,
        Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"),
    ]
    prompt_id: PromptId
    attempt_number: Annotated[int, Field(ge=1)]
    user_rerecord_count: Annotated[int, Field(ge=0)]
    technical_retry_count: Annotated[int, Field(ge=0)]
    audio: ResearchAudioMetadata
    client_device: ResearchClientDevice
    qc_metrics: QCMetrics
