# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

This repo is a research pipeline that collects a pronunciation (CAPT) speech corpus. The speakers are Northern Vietnamese high-school students reading English prompts. The prompts target five L1-to-L2 transfer-error categories: dental fricatives, final voicing, sibilants, consonant clusters and tense/lax vowels. Each speaker reads 60 sentences in 6 blocks of 10, with 2 sentences per category in every block. No sentence repeats across speakers. `context.md` has the research constraints and gating rules.

There are four independent sub-projects, and each has its own README and toolchain:

| Dir | Phase | Stack |
|---|---|---|
| `Recording_pipeline/` | 1: browser capture client | React 19 + TypeScript + Vite, Vitest |
| `backend/` | 2: ingestion gateway | FastAPI, Python ≥3.10 |
| `worker/` | 3: 16 kHz PCM16 derivation | Celery + Redis, PostgreSQL/SQLite, Alembic, SciPy |
| `phase4/` | 4: MFA alignment and dataset assembly | SQLAlchemy/Alembic, Montreal Forced Aligner, HF `datasets` |

Other top-level dirs:
- `corpus_script/`: the reading-script data, versioned as v1, v2 and demo.
- `scripts/`: Python tools that generate, validate and build the scripts and consent text.
- `deploy/`: single-VM Docker Compose setup (Caddy + backend).
- `docs/`: system design, runbooks, diagrams and the IRB consent text.
- `storage/`: local dev output for the backend's storage backend.

## Commands

Frontend (`cd Recording_pipeline`):
```bash
npm install
npm run dev                  # localhost counts as a secure context, so the mic works
npm test                     # vitest run
npx vitest run src/audio/qc.test.ts        # single file
npx vitest run -t "test name"              # single test
npm run build                # tsc -b && vite build
npm run lint
```
The upload mode comes from `.env.local` (see `.env.example`). The default `VITE_UPLOAD_MODE=mock` needs no backend. With `backend`, set `VITE_BACKEND_URL=http://localhost:8080` and `VITE_DEBUG_SPEAKER_ID`.

Python sub-projects (`backend/`, `worker/`, `phase4/`) each use their own `.venv`:
```bash
python3.12 -m venv .venv && source .venv/bin/activate && pip install -e '.[dev]'
pytest -q                                   # or: pytest tests/test_wav.py::test_name
ruff check .
mypy app tests                              # strict mode
```
Run the backend locally with `ENVIRONMENT=local uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log`. Local auth uses the `X-Debug-Speaker-ID: SPK_TEST_123` header, which is disabled outside `ENVIRONMENT=local`.

The worker and phase4 CLIs are `python -m app.cli <cmd>`. Examples: worker `enqueue-pending`; phase4 `synthetic`, `check-mfa`, `validate-registry`, `vocabulary-preflight` and `run-batch`. Both use `alembic upgrade head` for DB migrations.

Corpus scripts are run from the repo root. The exact v2 rebuild sequence is in `corpus_script/README.md`. The build is deterministic and must reproduce the committed files byte for byte. To regenerate the website's consent module from `docs/irb_consent_forms/*.txt`, run `python scripts/build_consent_text.py`. Never hand-edit `src/consent/consentText.ts`.

## Architecture: the cross-cutting parts

**Timing contract.** The AudioWorklet's captured sample-frame count is the only research clock (`src/audio/worklets/captureProcessor.ts`, `src/block/blockSchedule.ts`). UI timers never define boundaries. A block is one continuous native-rate mono Float32 recording with 10 contiguous prompt windows (`start_ms`, `read_end_ms`, `end_ms`). The current values live in `Recording_pipeline/src/config/audioConfig.ts`: READ 7 s, REST 3 s, 10 s windows and 100 s blocks. Many READMEs and docs still say 8 s / 5 s / 130 s, so trust the config. The client sends its timing in the metadata (`timing.read_ms` and `timing.window_ms`), and `backend/app/schemas/block_incoming.py` checks the windows against those values. The upper bounds there (`le=130_000`, `MAX_BLOCK_WAV_DURATION_MS`) are ceilings, not the schedule. If you change the timing, keep the client config, the backend schema/limits and `blockSchedule` tests consistent.

**Upload protocol.** The client sends `POST /api/v1/recording/block-upload` as multipart with exactly two parts, `audio_file` and `metadata` (JSON), plus an `Idempotency-Key` header. The backend validates the WAV while streaming it (RIFF, format code 3 Float32, mono, rate/duration agreement), computes SHA-256 and sanitizes metadata. Unknown fields are rejected and the full UA, device IDs and IP are dropped. It then atomically commits the immutable pair to `RAW_MASTER/` through a storage abstraction (`app/storage/{local,gcs}.py`) and returns only `{"status":"accepted"}`. A failed upload keeps the block in page memory, and a retry reuses the same idempotency key. The legacy per-sentence `/upload` endpoint still exists.

**Consent.** The consent flow is in `src/components/ConsentScreen.tsx` and `src/consent/`. Grade/age decides the forms: high-school students get parent consent plus student assent, and adults get adult consent. The browser encrypts records with a public key (`VITE_CONSENT_PUBLIC_KEY`) and posts them to `/api/v1/consent`. The backend stores them under `CONSENT/<speaker>/`. `Recording_pipeline/scripts/consent-keys.mjs` generates the keypair and decrypts records offline. Demo speakers cannot skip consent.

**Prompt data flow.** The website reads the per-speaker block layout from `Recording_pipeline/src/data/master_corpus_script.json`, which is currently identical to `corpus_script/v2_current/master_corpus_script_v2.json`. `src/data/prompts.ts` also imports `phase4/config/prompt_registry.reference.json`, so the frontend build (and `deploy/web.Dockerfile`, whose build context is the repo root) depends on that phase4 file. The registry is still `DRAFT`, and phase4 production runs fail closed until it is `READY` and `PROMPT_REGISTRY_READY=true`.

**Demo data.** The demo speakers `SPK_DEMO_*` use prompt IDs `DEMO_*`. Pilot speakers are `SPK_PILOT_*`. Exclude both from any dataset and delete `CONSENT/SPK_DEMO_*` records.

**Downstream phases.** Phase 3 gets only a `recording_id` through Celery. PostgreSQL, not Celery, is the authoritative state store (`PENDING → PROCESSING → COMPLETED`, with leases and `FAILED_RETRYABLE`). The resampling and quantization parameters are a scientific contract (see `worker/README.md`). Any change to them requires bumping `PIPELINE_VERSION`. Phase 4 selects only `COMPLETED` + `derived_ready=true` records from the DB. Directory contents never define a batch. MFA output is a boundary hypothesis, not a pronunciation label. Slicing blocks into per-prompt segments is not implemented yet.

## Invariants to preserve

- No browser-side DSP of any kind: no gain, filtering, denoising, normalization, trimming, compression or resampling. `getUserMedia` requests echoCancellation, noiseSuppression and autoGainControl all off.
- The participant UI has no skip, pause, manual stop or per-sentence re-record. Any interruption invalidates the whole block: track loss, a device change, an audio-context interruption or the page going to the background.
- Native masters are immutable and never overwritten. Derivatives are create-if-absent.
- Permanent metadata stays pseudonymized: only the opaque speaker ID plus coarse platform data.

## Deployment

`deploy/` runs Caddy, which serves the built recorder and proxies `/api/*`, and the backend on one VM via `docker compose up -d --build`. `DOMAIN` is compiled into the recorder, so changing it requires a rebuild. The deployment runs the backend with `ENVIRONMENT=local`, which trusts the client-sent speaker ID. Caddy `basic_auth` is currently commented out so participants can record publicly. Phases 3 and 4 do not run on the VM. Cloud Run notes are in `backend/docs-cloud-run.md`.
