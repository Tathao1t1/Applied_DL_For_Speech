from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.incoming import (
    ClientDevice,
    FiniteFloat,
    PromptId,
    QCMetrics,
    SampleRate,
    SessionId,
    StrictModelConfig,
)


class BlockCalibrationQC(QCMetrics):
    algorithm_version: Literal["basic-calibration-v1"]
    overall_qc_class: Literal["PASS", "WARNING"]

    @model_validator(mode="after")
    def validate_accepted_calibration(self) -> BlockCalibrationQC:
        if self.silence_qc_class == "FAIL" or self.speech_qc_class == "FAIL":
            raise ValueError("failed calibration cannot be uploaded")
        expected = (
            "WARNING"
            if self.silence_qc_class == "WARNING" or self.speech_qc_class == "WARNING"
            else "PASS"
        )
        if self.overall_qc_class != expected:
            raise ValueError("overall calibration class is inconsistent")
        return self


class PromptWindow(BaseModel):
    model_config = StrictModelConfig

    prompt_id: PromptId
    start_ms: Annotated[int, Field(ge=0, le=130_000)]
    read_end_ms: Annotated[int, Field(ge=0, le=130_000)]
    end_ms: Annotated[int, Field(gt=0, le=130_000)]


class BlockTiming(BaseModel):
    model_config = StrictModelConfig

    source: Literal["AUDIO_SAMPLE_FRAMES"]
    window_ms: Literal[10_000, 13_000]
    read_ms: Literal[7_000, 8_000]
    rest_ms: Literal[3_000, 5_000]


class BlockAudioMetadata(BaseModel):
    model_config = StrictModelConfig

    context_sample_rate: SampleRate
    track_sample_rate: SampleRate | None
    channel_count: Literal[1]
    wav_encoding: Literal["IEEE_FLOAT_32"]
    duration_ms: Literal[100_000, 130_000]


class BlockCaptureMetrics(BaseModel):
    model_config = StrictModelConfig

    rms_dbfs: FiniteFloat
    peak_dbfs: FiniteFloat
    near_clip_sample_count: Annotated[int, Field(ge=0)]
    max_near_clip_run: Annotated[int, Field(ge=0)]
    zero_or_near_zero_fraction: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    received_audio_blocks: Annotated[int, Field(ge=0)]
    dropout_blocks: Annotated[int, Field(ge=0)]


class IncomingBlockUploadMetadata(BaseModel):
    model_config = StrictModelConfig

    schema_version: Literal["2.1"]
    recorder_version: Annotated[str, Field(min_length=1, max_length=64)]
    recording_type: Literal["PROMPT_BLOCK"]
    prompt_registry_version: Annotated[str, Field(min_length=1, max_length=128)]
    session_id: SessionId
    block_id: Annotated[str, Field(pattern=r"^BLK_[0-9]{3}$")]
    block_index: Annotated[int, Field(ge=1, le=999)]
    block_attempt_number: Annotated[int, Field(ge=1, le=10_000)]
    prompt_windows: Annotated[list[PromptWindow], Field(min_length=10, max_length=10)]
    timing: BlockTiming
    calibration_qc: BlockCalibrationQC
    audio: BlockAudioMetadata
    client_device: ClientDevice
    capture_metrics: BlockCaptureMetrics

    @model_validator(mode="after")
    def validate_deterministic_schedule(self) -> IncomingBlockUploadMetadata:
        if self.block_id != f"BLK_{self.block_index:03d}":
            raise ValueError("block_id does not match block_index")
        if len({window.prompt_id for window in self.prompt_windows}) != 10:
            raise ValueError("prompt identifiers must be unique within a block")
        for index, window in enumerate(self.prompt_windows):
            start_ms = index * self.timing.window_ms
            if (
                window.start_ms != start_ms
                or window.read_end_ms != start_ms + self.timing.read_ms
                or window.end_ms != start_ms + self.timing.window_ms
            ):
                raise ValueError("prompt windows must be contiguous intervals of timing.window_ms")
        if self.audio.duration_ms != len(self.prompt_windows) * self.timing.window_ms:
            raise ValueError("audio duration must equal the ten prompt windows")
        if self.timing.read_ms + self.timing.rest_ms != self.timing.window_ms:
            raise ValueError("timing read_ms + rest_ms must equal window_ms")
        return self
