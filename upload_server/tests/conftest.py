from __future__ import annotations

import json
import struct
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio

from app.core.config import Settings
from app.main import create_app
from app.storage.local import LocalResearchStorage


def riff_chunk(chunk_id: bytes, payload: bytes) -> bytes:
    padding = b"\x00" if len(payload) & 1 else b""
    return chunk_id + struct.pack("<I", len(payload)) + payload + padding


def make_wav(
    *,
    sample_rate: int = 48_000,
    duration_ms: int = 100,
    channels: int = 1,
    audio_format: int = 3,
    bits_per_sample: int = 32,
    include_fmt: bool = True,
    include_data: bool = True,
    extra_chunk: bool = False,
) -> bytes:
    bytes_per_sample = bits_per_sample // 8
    block_align = channels * bytes_per_sample
    byte_rate = sample_rate * block_align
    frame_count = round(sample_rate * duration_ms / 1_000)
    data = bytes(frame_count * block_align)
    chunks: list[bytes] = []
    if extra_chunk:
        chunks.append(riff_chunk(b"JUNK", b"abc"))
    if include_fmt:
        fmt = struct.pack(
            "<HHIIHH",
            audio_format,
            channels,
            sample_rate,
            byte_rate,
            block_align,
            bits_per_sample,
        )
        chunks.append(riff_chunk(b"fmt ", fmt))
    if include_data:
        chunks.append(riff_chunk(b"data", data))
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def valid_metadata(*, sample_rate: int = 48_000, duration_ms: int = 100) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "recorder_version": "phase1-0.1.0",
        "prompt_registry_version": "irb-reference-script-v1.0",
        "session_id": "SES_20260818T103812Z_550e8400-e29b-41d4-a716-446655440000",
        "prompt_id": "P_DENTAL_001",
        "attempt_number": 1,
        "user_rerecord_count": 0,
        "technical_retry_count": 0,
        "audio": {
            "context_sample_rate": sample_rate,
            "track_sample_rate": sample_rate,
            "channel_count": 1,
            "wav_encoding": "IEEE_FLOAT_32",
            "duration_ms": duration_ms,
        },
        "client_device": {
            "user_agent_string": "Mozilla/5.0 identifying-test-UA",
            "platform_hint": "ios",
            "supported_constraints": {
                "echoCancellation": True,
                "noiseSuppression": True,
                "autoGainControl": True,
                "channelCount": True,
            },
            "requested_constraints": {
                "channelCount": 1,
                "echoCancellation": False,
                "noiseSuppression": False,
                "autoGainControl": False,
            },
            "actual_settings": {
                "channelCount": 1,
                "sampleRate": sample_rate,
                "echoCancellation": False,
                "noiseSuppression": False,
                "autoGainControl": True,
            },
            "track_constraints": {"channelCount": 1},
            "track_capabilities": {"sampleRate": {"min": 8000, "max": 48000}},
            "content_hint_applied": True,
            "dsp_control_status": "partial",
            "suspected_wireless_input": False,
        },
        "qc_metrics": {
            "noise_rms_dbfs": -50.2,
            "noise_peak_dbfs": -38.7,
            "speech_rms_dbfs": -19.8,
            "speech_peak_dbfs": -3.1,
            "snr_db": 22.4,
            "near_clip_ratio": 0.0,
            "max_near_clip_run": 0,
            "clipping_detected": False,
            "speech_too_quiet": False,
            "dropout_blocks": 0,
            "silence_qc_class": "PASS",
            "speech_qc_class": "PASS",
            "overall_qc_class": "PASS",
        },
    }


def valid_block_metadata(
    *, sample_rate: int = 8_000, window_ms: int = 13_000, read_ms: int = 8_000
) -> dict[str, Any]:
    base = valid_metadata(sample_rate=sample_rate, duration_ms=100)
    return {
        "schema_version": "2.1",
        "recorder_version": "phase1-block-0.3.0",
        "recording_type": "PROMPT_BLOCK",
        "prompt_registry_version": base["prompt_registry_version"],
        "session_id": base["session_id"],
        "block_id": "BLK_001",
        "block_index": 1,
        "block_attempt_number": 1,
        "prompt_windows": [
            {
                "prompt_id": f"P_TEST_{index + 1:03d}",
                "start_ms": index * window_ms,
                "read_end_ms": index * window_ms + read_ms,
                "end_ms": (index + 1) * window_ms,
            }
            for index in range(10)
        ],
        "timing": {
            "source": "AUDIO_SAMPLE_FRAMES",
            "window_ms": window_ms,
            "read_ms": read_ms,
            "rest_ms": window_ms - read_ms,
        },
        "calibration_qc": {
            "algorithm_version": "basic-calibration-v1",
            "noise_rms_dbfs": -50.2,
            "noise_peak_dbfs": -38.7,
            "speech_rms_dbfs": -19.8,
            "speech_peak_dbfs": -3.1,
            "snr_db": 22.4,
            "near_clip_ratio": 0.0,
            "max_near_clip_run": 0,
            "clipping_detected": False,
            "speech_too_quiet": False,
            "dropout_blocks": 0,
            "silence_qc_class": "PASS",
            "speech_qc_class": "PASS",
            "overall_qc_class": "PASS",
        },
        "audio": {
            "context_sample_rate": sample_rate,
            "track_sample_rate": sample_rate,
            "channel_count": 1,
            "wav_encoding": "IEEE_FLOAT_32",
            "duration_ms": 10 * window_ms,
        },
        "client_device": base["client_device"],
        "capture_metrics": {
            "rms_dbfs": -24.0,
            "peak_dbfs": -3.5,
            "near_clip_sample_count": 0,
            "max_near_clip_run": 0,
            "zero_or_near_zero_fraction": 0.01,
            "received_audio_blocks": 8_125,
            "dropout_blocks": 0,
        },
    }


@pytest.fixture
def wav_factory() -> Callable[..., bytes]:
    return make_wav


@pytest.fixture
def metadata_factory() -> Callable[..., dict[str, Any]]:
    return valid_metadata


@pytest.fixture
def storage(tmp_path: Path) -> LocalResearchStorage:
    return LocalResearchStorage(tmp_path / "storage")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(environment="test", storage_root=tmp_path / "storage")


@pytest_asyncio.fixture
async def client(
    settings: Settings,
    storage: LocalResearchStorage,
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings=settings, storage=storage)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client


async def post_upload(
    client: httpx.AsyncClient,
    wav: bytes,
    metadata: dict[str, Any],
    *,
    headers: dict[str, str] | None = None,
    extra_form: dict[str, str] | None = None,
) -> httpx.Response:
    request_headers = {"X-Debug-Speaker-ID": "SPK_TEST_123"}
    if headers:
        request_headers.update(headers)
    data = {"metadata": json.dumps(metadata, allow_nan=True)}
    if extra_form:
        data.update(extra_form)
    return await client.post(
        "/api/v1/recording/upload",
        headers=request_headers,
        data=data,
        files={"audio_file": ("participant-name.wav", wav, "audio/wav")},
    )


async def post_block_upload(
    client: httpx.AsyncClient,
    wav: bytes,
    metadata: dict[str, Any],
    *,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    request_headers = {"X-Debug-Speaker-ID": "SPK_TEST_123"}
    if headers:
        request_headers.update(headers)
    return await client.post(
        "/api/v1/recording/block-upload",
        headers=request_headers,
        files={
            "audio_file": ("BLK_001.wav", wav, "audio/wav"),
            "metadata": (
                "BLK_001.json",
                json.dumps(metadata, allow_nan=True).encode("utf-8"),
                "application/json",
            ),
        },
    )
