from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.block_incoming import BlockCalibrationQC
from app.schemas.incoming import ActualAudioSettings, PromptId, RequestedConstraints
from app.schemas.research import ResearchAudioMetadata, ResearchModelConfig


class ResearchPromptWindow(BaseModel):
    model_config = ResearchModelConfig

    prompt_id: PromptId
    start_ms: Annotated[int, Field(ge=0)]
    read_end_ms: Annotated[int, Field(gt=0)]
    end_ms: Annotated[int, Field(gt=0)]


class ResearchBlockTiming(BaseModel):
    model_config = ResearchModelConfig

    source: Literal["AUDIO_SAMPLE_FRAMES"]
    window_ms: Literal[10_000, 13_000]
    read_ms: Literal[7_000, 8_000]
    rest_ms: Literal[3_000, 5_000]


class ResearchBlockCaptureMetrics(BaseModel):
    model_config = ResearchModelConfig

    rms_dbfs: float
    peak_dbfs: float
    near_clip_sample_count: Annotated[int, Field(ge=0)]
    max_near_clip_run: Annotated[int, Field(ge=0)]
    zero_or_near_zero_fraction: Annotated[float, Field(ge=0, le=1)]
    received_audio_blocks: Annotated[int, Field(ge=0)]
    dropout_blocks: Annotated[int, Field(ge=0)]


class ResearchBlockClientDevice(BaseModel):
    model_config = ResearchModelConfig

    platform_hint: Literal["ios", "android", "windows", "macos", "linux", "unknown"]
    dsp_control_status: Literal["good", "partial", "unknown"]
    suspected_wireless_input: bool
    requested_constraints: RequestedConstraints
    actual_settings: ActualAudioSettings


class ResearchBlockMetadata(BaseModel):
    model_config = ResearchModelConfig

    schema_version: Literal["2.1"]
    ingestion_schema_version: Literal["2.1"]
    recorder_version: str
    recording_type: Literal["PROMPT_BLOCK"]
    prompt_registry_version: Annotated[str, Field(min_length=1, max_length=128)]
    speaker_id: Annotated[str, Field(pattern=r"^SPK_[A-Za-z0-9_-]{3,64}$")]
    recording_id: Annotated[
        str,
        Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"),
    ]
    block_id: Annotated[str, Field(pattern=r"^BLK_[0-9]{3}$")]
    block_index: Annotated[int, Field(ge=1, le=999)]
    block_attempt_number: Annotated[int, Field(ge=1)]
    prompt_windows: tuple[ResearchPromptWindow, ...]
    timing: ResearchBlockTiming
    calibration_qc: BlockCalibrationQC
    audio: ResearchAudioMetadata
    client_device: ResearchBlockClientDevice
    capture_metrics: ResearchBlockCaptureMetrics
