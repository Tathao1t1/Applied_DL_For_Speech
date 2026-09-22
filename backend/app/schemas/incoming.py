from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

StrictModelConfig = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]
SampleRate = Annotated[int, Field(ge=8_000, le=192_000)]
PromptId = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9_]{3,64}$")]
SessionId = Annotated[str, StringConstraints(pattern=r"^SES_[A-Za-z0-9_-]{8,160}$")]


class AudioMetadata(BaseModel):
    model_config = StrictModelConfig

    context_sample_rate: SampleRate
    track_sample_rate: SampleRate | None
    channel_count: Literal[1]
    wav_encoding: Literal["IEEE_FLOAT_32"]
    duration_ms: Annotated[int, Field(gt=0, le=60_000)]


class SupportedConstraints(BaseModel):
    model_config = StrictModelConfig

    echoCancellation: bool
    noiseSuppression: bool
    autoGainControl: bool
    channelCount: bool


class RequestedConstraints(BaseModel):
    model_config = StrictModelConfig

    channelCount: Literal[1]
    echoCancellation: Literal[False]
    noiseSuppression: Literal[False]
    autoGainControl: Literal[False]


class ActualAudioSettings(BaseModel):
    model_config = StrictModelConfig

    channelCount: Annotated[int, Field(ge=1, le=32)] | None
    sampleRate: SampleRate | None
    echoCancellation: bool | None
    noiseSuppression: bool | None
    autoGainControl: bool | None


class ClientDevice(BaseModel):
    model_config = StrictModelConfig

    user_agent_string: Annotated[str, Field(min_length=1, max_length=2_048)]
    platform_hint: Literal["ios", "android", "windows", "macos", "linux", "unknown"]
    supported_constraints: SupportedConstraints
    requested_constraints: RequestedConstraints
    actual_settings: ActualAudioSettings
    dsp_control_status: Literal["good", "partial", "unknown"]
    suspected_wireless_input: bool

    # Phase 1 diagnostics vary by browser and are accepted only for compatibility.
    # They are discarded at the privacy boundary and never reach Tier 2.
    track_constraints: dict[str, JsonValue] | None = None
    track_capabilities: dict[str, JsonValue] | None = None
    content_hint_applied: bool | None = None


class QCMetrics(BaseModel):
    model_config = StrictModelConfig

    noise_rms_dbfs: FiniteFloat
    noise_peak_dbfs: FiniteFloat
    speech_rms_dbfs: FiniteFloat
    speech_peak_dbfs: FiniteFloat
    snr_db: FiniteFloat
    near_clip_ratio: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    max_near_clip_run: Annotated[int, Field(ge=0)]
    clipping_detected: bool
    speech_too_quiet: bool
    dropout_blocks: Annotated[int, Field(ge=0)]
    silence_qc_class: Literal["PASS", "WARNING", "FAIL"]
    speech_qc_class: Literal["PASS", "WARNING", "FAIL"]
    overall_qc_class: Literal["PASS", "WARNING", "FAIL"]


class IncomingUploadMetadata(BaseModel):
    model_config = StrictModelConfig

    schema_version: Literal["1.0"]
    recorder_version: Annotated[str, Field(min_length=1, max_length=64)]
    prompt_registry_version: Annotated[str, Field(min_length=1, max_length=128)]
    session_id: SessionId
    prompt_id: PromptId
    attempt_number: Annotated[int, Field(ge=1, le=10_000)]
    user_rerecord_count: Annotated[int, Field(ge=0, le=10_000)]
    technical_retry_count: Annotated[int, Field(ge=0, le=10_000)]
    audio: AudioMetadata
    client_device: ClientDevice
    qc_metrics: QCMetrics
