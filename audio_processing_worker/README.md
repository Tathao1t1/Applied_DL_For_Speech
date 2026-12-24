# CAPT Phase 3 — Deterministic Audio Derivation Worker

See the consolidated [recording pipeline system design](../docs/recording-pipeline-system-design.md)
for implemented boundaries and the post-IRB production architecture.

This service verifies each immutable Phase 2 Float32 WAV and creates one canonical 16 kHz,
mono, PCM16 WAV. PostgreSQL—not Celery—is the authoritative processing-state store. It does
not normalize, denoise, trim, overwrite the source, or run any Phase 4 alignment.

## Data flow

```text
Phase 2 durable commit
  ├─ RAW_MASTER/<recording_id>.wav (immutable)
  └─ PostgreSQL row: PENDING + source SHA-256
                 │
                 └─ recording_id → Redis → Celery worker
                                            │
                           atomic PostgreSQL claim
                                            │
                    fetch + verify SHA-256 + WAV contract
                                            │
                   scipy.signal.resample_poly → PCM16
                                            │
                       temporary WAV → QC → SHA-256
                                            │
                  local os.replace / GCS create-if-absent
                                            │
                 PostgreSQL COMPLETED + derived_ready=true
```

Celery receives only `recording_id`. The worker resolves all locators and checksums from the
database. The Phase 2 commit must finish before `register_committed_master()` and
`enqueue_after_commit()` are called. If Redis is unavailable after registration, the row stays
`PENDING`; `enqueue-pending` can recover it later.
The same reconciliation command also queues `FAILED_RETRYABLE` and expired `PROCESSING` leases.

## Scientific contract

- Target: exactly 16,000 Hz, mono, WAV `PCM_16`.
- Ratio: `gcd(input_rate, 16000)`, then `up=16000/gcd`, `down=input_rate/gcd`.
- Resampler: `scipy.signal.resample_poly`, Kaiser window beta 5.0, constant padding.
- A 16 kHz source uses ratio 1/1 and skips resampling, but still passes every other gate.
- Expected frames: `ceil(input_frames * up / down)`, accepted within one frame by default.
- Quantization: clamp to `[-1, 1]`, `numpy.rint(sample * 32767)`, clamp to the Int16 range,
  then cast. Consequently `+1.0 → +32767` and `-1.0 → -32767`.
- Float overshoot is measured before clamping. It is never normalized away. Source clipping
  and derivative quantization clipping remain separate provenance fields.
- 16 kHz has an 8 kHz Nyquist frequency. Above-band content is intentionally filtered; the
  native-rate master remains available for future native-bandwidth analysis.

The deployment pins NumPy, SciPy, soundfile, and the remaining runtime packages. Any scientific
parameter or quantization change requires a new `PIPELINE_VERSION`.

## Status and failures

`PENDING → PROCESSING → COMPLETED` is the normal path. The atomic SQL update permits one owner
for `PENDING` or `FAILED_RETRYABLE`; a 15-minute processing lease permits recovery after worker
loss. `acks_late`, worker-loss rejection, one-message prefetch, and a one-hour Redis visibility
timeout support redelivery.

Transient storage and database connection/commit failures become `FAILED_RETRYABLE` and Celery
retries them with backoff and jitter, at most three times. Corrupt/unsupported/non-mono/nonfinite
sources, checksum mismatches, significant clipping, output QC failures, and conflicting existing
derivatives become `NEEDS_REVIEW` and are not automatically retried.

For a duplicate `COMPLETED` task, the worker rechecks object existence, required metadata, WAV
format, SHA-256, and provenance frame count before returning idempotent success. If an output was
published before a DB failure, retry regenerates the deterministic temporary derivative and only
reconciles when the committed object has the exact expected hash. A conflicting object is retained
for investigation and marked `NEEDS_REVIEW`.

## Install and test

Python 3.10+ and libsndfile are required.

```bash
cd audio_processing_worker
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pytest -q
ruff check .
mypy app tests scripts
```

## Local synthetic demo (no Redis or PostgreSQL)

The demo creates a generated sine wave—not participant audio—in the configured local master
directory, registers it, synchronously derives it, and prints the result.

```bash
cd audio_processing_worker
source .venv/bin/activate
export DATABASE_URL=sqlite:///phase3.db
export STORAGE_BACKEND=local
export LOCAL_RAW_MASTER_ROOT=storage/RAW_MASTER
export LOCAL_DERIVED_ROOT=storage/DERIVED_16K
python -m app.cli init-local-db
python -m app.cli synthetic --sample-rate 48000 --duration 1
python -m app.cli synthetic --sample-rate 44100 --duration 1
```

Outputs appear as `storage/DERIVED_16K/<recording_id>_16k.wav`. The local source copy remains
unchanged.

Run the repeatable 15.5-second local timing harness with:

```bash
python scripts/benchmark.py
```

## PostgreSQL, Redis, and Celery

```bash
cd audio_processing_worker
cp .env.example .env
docker compose up -d postgres redis
source .venv/bin/activate
export DATABASE_URL=postgresql+psycopg://capt:capt@localhost:5432/capt
export CELERY_BROKER_URL=redis://localhost:6379/0
export CELERY_RESULT_BACKEND=redis://localhost:6379/1
export STORAGE_BACKEND=local
export LOCAL_RAW_MASTER_ROOT=../upload_server/storage/RAW_MASTER
export LOCAL_DERIVED_ROOT=storage/DERIVED_16K
alembic upgrade head
celery -A app.celery_app:celery_app worker --loglevel=INFO --concurrency=2
```

In a second shell, register a Phase 2 master and enqueue it:

```bash
cd audio_processing_worker
source .venv/bin/activate
# Export the same settings as the worker shell.
python -m app.cli register RECORDING_UUID RAW_MASTER/RECORDING_UUID.wav SOURCE_SHA256 48000
python -m app.cli enqueue RECORDING_UUID
python -m app.cli enqueue-pending
```

For a complete container worker stack, copy `.env.example` to `.env` and run
`docker compose up --build`.
The compose worker mounts the Phase 2 `RAW_MASTER` read-only. Production should run the migration
as a release job before workers start rather than using `init-local-db`.

## Storage behavior

Local temporary derivatives use unique names in `DERIVED_16K` and are published with same-filesystem
`os.replace`. GCS processing uses a unique local temporary file and uploads
`derived-16k/<recording_id>.wav` with `if_generation_match=0`; a failed precondition triggers exact
hash reconciliation, never an overwrite. Configure Application Default Credentials outside this
repository; no cloud credentials are accepted in task arguments or stored here.

BLAS thread counts are fixed to one in the image to prevent Celery process × native-thread CPU
oversubscription. The initial container concurrency is two for a two-vCPU deployment; the queue
absorbs classroom upload bursts.

## Phase 4 boundary

Success exposes `processing_status=COMPLETED`, `derived_ready=true`, a derivative locator and hash,
and complete provenance. That is the explicit handoff for a future manifest-driven Phase 4. This
service does not invoke MFA or watch directories.
