# CAPT Phase 2 — Secure Ingestion Gateway

FastAPI gateway for pseudonymized research masters. It authorizes uploads, validates strict
metadata, sanitizes browser details, validates WAV files while streaming, calculates SHA-256, and
atomically commits the immutable audio/JSON pair.

See the consolidated [system design](../docs/recording-pipeline-system-design.md).

## Run locally

```bash
cd /Users/ttt/Applied_DL_For_Speech/backend
source .venv/bin/activate
ENVIRONMENT=local uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

If the environment has not been created:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

Health check: `curl http://127.0.0.1:8080/health`.

Local authorization uses `X-Debug-Speaker-ID: SPK_TEST_123`. That header is disabled in
production, where an institutional bearer-token verifier must be supplied.

## Block API (current client)

```http
POST /api/v1/recording/block-upload
Content-Type: multipart/form-data
Idempotency-Key: <stable-session-block-attempt-key>
```

Exactly two file parts are required:

- `audio_file`: 130-second native-rate mono IEEE Float32 WAV;
- `metadata`: UTF-8 JSON file using strict schema `2.1` and recording type `PROMPT_BLOCK`.

The metadata must contain ten unique prompt windows. Window `i` must have
`start_ms = i × 13000`, `read_end_ms = start_ms + 8000`, and `end_ms = start_ms + 13000`.
The final window must end at 130,000 ms.

The server checks RIFF boundaries, format code 3, mono/32-bit layout, sample alignment, rate and
duration agreement, and streamed size. Block defaults are `MAX_BLOCK_UPLOAD_BYTES=134217728` and
`MAX_BLOCK_WAV_DURATION_MS=130200`. Proxy/platform request limits must also be configured above the
largest permitted block.

Success is intentionally minimal:

```http
HTTP/1.1 201 Created
{"status":"accepted"}
```

The legacy `POST /api/v1/recording/upload` sentence endpoint remains available with schema `1.0`,
an 8 MiB default size ceiling, and a 15.6-second WAV ceiling. This preserves compatibility while
the new browser uses only the block endpoint.

## Privacy boundary

Permanent metadata retains the opaque speaker ID, server recording UUID, registry and block IDs,
ten prompt windows, native audio facts, checksum/size, coarse platform, observable/requested DSP
settings, and block capture metrics.

It removes the client session ID, full User-Agent, device IDs, detailed capabilities/constraints,
original filenames, headers and token. Unknown fields are rejected. The service never reads the
request IP address in application code.

## Storage and failure behavior

Local development uses:

```text
storage/
├── STAGING/
├── RAW_MASTER/<recording_id>.wav
├── RAW_MASTER/<recording_id>.json
└── IDEMPOTENCY/<sha256-of-client-key>
```

Audio is read in bounded chunks, hashed and validated while it is staged. Audio and sanitized JSON
are committed together; partial finals are rolled back. Files are made read-only and never
overwritten. Repeating a committed idempotency key returns success without creating another master.

Local storage is not a production deployment. The GCS adapter requires a private bucket, uniform
access, public-access prevention, least-privilege IAM, and institutionally approved retention and
deletion controls.

## Verification

```bash
source .venv/bin/activate
pytest -q
ruff check .
mypy app
```

Tests cover both endpoint versions, exact block-window validation, JSON-file multipart handling,
privacy sanitization, WAV integrity, duration/size limits, checksums, authorization, atomic rollback,
idempotency, GCS behavior and concurrent uploads.

For a local researcher-run pilot, `scripts/export_raw_masters.py` verifies each committed WAV
against its stored SHA-256 and copies the WAV/JSON pair without overwriting into a mounted,
restricted Google Drive for Desktop folder. See the
[pilot demo runbook](../docs/pilot-demo-runbook.md). This local exporter is not the public-deployment
Drive API integration.

## Production prerequisites

- approved consent, short-lived authorization and pseudonymous session service;
- server-authoritative block assignment, resume and completion;
- private governed object storage and reviewed platform logging;
- durable Phase 2-to-3 registration/outbox with reconciliation;
- Phase 3 deterministic block resampling/slicing and Phase 4 ingestion;
- physical-device and weak-network pilot testing after IRB approval.

Phase 2 does not resample, trim, normalize, denoise, align, score pronunciation, or expose research
objects publicly.
