from __future__ import annotations

import argparse
import asyncio
import json
import struct
from typing import Any

import httpx


def make_wav(sample_rate: int = 48_000, duration_ms: int = 100) -> bytes:
    data = bytes(round(sample_rate * duration_ms / 1_000) * 4)
    fmt = struct.pack("<4sIHHIIHH", b"fmt ", 16, 3, 1, sample_rate, sample_rate * 4, 4, 32)
    data_chunk = struct.pack("<4sI", b"data", len(data)) + data
    body = b"WAVE" + fmt + data_chunk
    return b"RIFF" + struct.pack("<I", len(body)) + body


def metadata(index: int) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "recorder_version": "phase1-0.1.0",
        "session_id": f"SES_20260820T000000Z_LOADTEST_{index:04d}",
        "prompt_id": "P_DENTAL_001",
        "attempt_number": 1,
        "user_rerecord_count": 0,
        "technical_retry_count": 0,
        "audio": {
            "context_sample_rate": 48000,
            "track_sample_rate": 48000,
            "channel_count": 1,
            "wav_encoding": "IEEE_FLOAT_32",
            "duration_ms": 100,
        },
        "client_device": {
            "user_agent_string": "synthetic-load-test",
            "platform_hint": "unknown",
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
                "sampleRate": 48000,
                "echoCancellation": False,
                "noiseSuppression": False,
                "autoGainControl": False,
            },
            "dsp_control_status": "good",
            "suspected_wireless_input": False,
        },
        "qc_metrics": {
            "noise_rms_dbfs": -50.0,
            "noise_peak_dbfs": -40.0,
            "speech_rms_dbfs": -20.0,
            "speech_peak_dbfs": -4.0,
            "snr_db": 25.0,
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


async def run(url: str, count: int, speaker_id: str) -> None:
    wav = make_wav()
    async with httpx.AsyncClient(timeout=30) as client:

        async def upload(index: int) -> int:
            response = await client.post(
                f"{url.rstrip('/')}/api/v1/recording/upload",
                headers={
                    "X-Debug-Speaker-ID": speaker_id,
                    "Idempotency-Key": f"synthetic-load-{index:04d}",
                },
                data={"metadata": json.dumps(metadata(index))},
                files={"audio_file": ("synthetic.wav", wav, "audio/wav")},
            )
            return response.status_code

        statuses = await asyncio.gather(*(upload(index) for index in range(count)))
    accepted = statuses.count(201)
    print(json.dumps({"requested": count, "accepted": accepted, "statuses": statuses}))
    if accepted != count:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Send concurrent synthetic CAPT uploads")
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--speaker-id", default="SPK_LOAD_TEST")
    arguments = parser.parse_args()
    asyncio.run(run(arguments.url, arguments.count, arguments.speaker_id))


if __name__ == "__main__":
    main()
