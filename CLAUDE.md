# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

This repo is a research pipeline that collects a pronunciation (CAPT) speech corpus. The speakers are Vietnamese high-school and university students (North, Central and South) reading English prompts. The prompts target five L1-to-L2 transfer-error categories: dental fricatives, final voicing, sibilants, consonant clusters and tense/lax vowels. Each speaker reads 60 sentences in 6 blocks of 10, with 2 sentences per category in every block. No sentence repeats across speakers. `docs/research_context.md` has the research constraints and gating rules.

There are four independent sub-projects, and each has its own README and toolchain:

| Dir | Phase | Stack |
|---|---|---|
| `recorder_website/` | 1: browser capture client | React 19 + TypeScript + Vite, Vitest |
| `upload_server/` | 2: ingestion gateway | FastAPI, Python ≥3.10 |
| `audio_processing_worker/` | 3: 16 kHz PCM16 derivation | Celery + Redis, PostgreSQL/SQLite, Alembic, SciPy |
| `alignment_and_dataset/` | 4: MFA alignment and dataset assembly | SQLAlchemy/Alembic, Montreal Forced Aligner, HF `datasets` |

Other top-level dirs (the folders were renamed on 2026-12-24 from `Recording_pipeline`, `backend`, `worker`, `phase4`, `pilot_finetune`, `corpus_script` and `material_update`, so older notes and the GPU server copy may use the old names):
- `reading_script/`: the reading-script data, versioned as v1, v2 and demo.
- `scripts/`: Python tools that generate, validate and build the scripts and consent text. It also holds `sync_onedrive_mac.sh` with its launchd plist, which copies `RAW_MASTER/` blocks (not `CONSENT/`) from the GCS bucket into OneDrive every 2 minutes.
- `deploy/`: single-VM Docker Compose setup (Caddy + backend).
- `docs/`: system design, runbooks, diagrams and the IRB consent text.
- `meeting_notes/`: research meeting notes.
- `error_detection_experiments/`: exploratory pilot (not a production dataset). It goes from recorded blocks to a Wav2Vec2 target-word error detector, bypassing the phase 3/4 DB. Labels come from a majority vote of three local tools (MFA variant choice, espeak, Allosaurus). Two people blind-label the 8 test speakers, which `snapshot.py` picks and writes to `gold_speakers.txt`, following `docs/annotation_guideline.md`. These speakers never appear in training and never change. Never show the annotators tool output. `annotate.py` runs the whole human-labeling process one step at a time; `label_page.html` is the page, and its rules panel is generated from the guideline. The vote is used as a training label only in categories where it reaches `VOTE_GATE` against the human labels, and the model must beat the `vote_BA` baseline. Everything runs locally, because the consent forms rule out commercial cloud AI. Outputs go to `CAPT_WORK`, never into the repo or OneDrive. The current version is `~/CAPT_work/corpus_v1/`, but the code defaults to the old `pilot_v1`, so always set `CAPT_WORK`. `snapshot.py` creates the version (if the folder is missing, it hasn't been run yet) and refuses to overwrite one. It has its own `.venv` from `requirements.txt` (which installs `-e ../alignment_and_dataset`), needs the `mfa` conda env, and is tested with `pytest tests`. The step order is in its README.

## Commands

Frontend (`cd recorder_website`):
```bash
npm install
npm run dev                  # localhost counts as a secure context, so the mic works
npm test                     # vitest run (npm run test:watch for watch mode)
npx vitest run src/audio/qc.test.ts        # single file
npx vitest run -t "test name"              # single test
npm run build                # tsc -b && vite build
npm run lint
```
The upload mode comes from `.env.local` (see `.env.example`). The default `VITE_UPLOAD_MODE=mock` needs no backend. With `backend`, set `VITE_BACKEND_URL=http://localhost:8080` and `VITE_DEBUG_SPEAKER_ID`.

Python sub-projects (`upload_server/`, `audio_processing_worker/`, `alignment_and_dataset/`) each use their own `.venv`:
```bash
python3.12 -m venv .venv && source .venv/bin/activate && pip install -e '.[dev]'   # upload_server: '.[dev,gcs]' for the GCS storage backend
pytest -q                                   # or: pytest tests/test_wav.py::test_name
ruff check .
mypy app tests                              # strict mode
```
Run the backend locally with `ENVIRONMENT=local uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log`. Local auth uses the `X-Debug-Speaker-ID: SPK_TEST_123` header, which is disabled outside `ENVIRONMENT=local`.

The worker and alignment CLIs are `python -m app.cli <cmd>`. Examples: worker `enqueue-pending`; alignment `synthetic`, `check-mfa`, `validate-registry`, `vocabulary-preflight` and `run-batch`. Both use `alembic upgrade head` for DB migrations.

Corpus scripts are run from the repo root. The exact v2 rebuild sequence is in `reading_script/README.md`. The build is deterministic and must reproduce the committed files byte for byte. To regenerate the website's consent module from `docs/irb_consent_forms/*.txt`, run `python scripts/build_consent_text.py`. Never hand-edit `src/consent/consentText.ts`.

## Architecture: the cross-cutting parts

**Timing contract.** The AudioWorklet's captured sample-frame count is the only research clock (`src/audio/worklets/captureProcessor.ts`, `src/block/blockSchedule.ts`). UI timers never define boundaries. A block is one continuous native-rate mono Float32 recording with 10 contiguous prompt windows (`start_ms`, `read_end_ms`, `end_ms`). The current values live in `recorder_website/src/config/audioConfig.ts`: READ 7 s, REST 3 s, 10 s windows and 100 s blocks. Many READMEs and docs still say 8 s / 5 s / 130 s, so trust the config. The client sends its timing in the metadata (`timing.read_ms` and `timing.window_ms`), and `upload_server/app/schemas/block_incoming.py` checks the windows against those values. The upper bounds there (`le=130_000`, `MAX_BLOCK_WAV_DURATION_MS`) are ceilings, not the schedule, and the schema's `Literal`s accept both the current timing and the legacy 8 s / 13 s / 130 s timing (`read_ms` 7_000|8_000, `window_ms` 10_000|13_000, `duration_ms` 100_000|130_000). If you change the timing, keep the client config, the backend schema/limits and `blockSchedule` tests consistent.

**Recording QC process.** QC only measures. It never alters the samples, because the no-DSP invariant below still applies. Thresholds live in `AUDIO_CONFIG`, the classifiers are in `src/audio/qc.ts`, and the flow is in `src/hooks/useBlockRecorder.ts` and `src/App.tsx`.
1. *Room check* (5 s of silence): noise RMS below -40 dBFS is PASS, -40 to -32 is WARNING, and -32 or louder is FAIL. A dead or near-zero signal also fails. On a noise FAIL at or below -26 dBFS the participant can choose to continue, which rewrites the class to `WARNING` but keeps the measured `noise_rms_dbfs`. A stored WARNING can therefore be louder than -32.
2. *Voice check* (5 s, reading `SPEECH_CALIBRATION_PHRASE`): it fails on SNR below 10 dB, speech RMS below -42 dBFS, clipping, or a peak above -6 dBFS (headroom, because students read louder in real blocks). SNR of 10 to 15 dB is WARNING. A FAIL has no override, and retrying repeats both checks.
3. *Block check* (after each block): `classifyBlockClipping` uses the near-full-scale counts from the capture worklet. MILD shows advice for the next block. SEVERE (at least 0.1% of samples) offers a re-record, which the participant may decline. The block is uploaded either way, so a re-record adds a second attempt with a higher `block_attempt_number`. `scripts/prepare_mfa_corpus.py` keeps the highest attempt.

Clipping is the only thing checked after a block. Level, sample rate and dropouts are recorded but never gated, so a block can be much quieter than its voice check, or drop from 48 kHz to 16 kHz after block 1 (seen on iOS), without any warning. The microphone is reopened for every block, and `microphoneIdentityChanged` compares only the device ID or label.

The two calibration results are reused for all 6 blocks and cleared if the microphone changes. They are sent as `calibration_qc`, and the per-block counts as `capture_metrics`. The backend rejects FAIL classes, an inconsistent `overall_qc_class` and unknown fields. The clipping level and the "too loud" flag are not sent, but can be recomputed from the metadata.

The "too loud" voice check (-6 dBFS) and the block check are newer than the first recordings. The live site did not have them as of 2026-12-13, and `recorder_version` was not bumped for them, so metadata can't show which rules a block was recorded under. To compare blocks, recompute from `speech_peak_dbfs` and `capture_metrics`.

When changing QC, watch for these:
- Some values sit outside `AUDIO_CONFIG`: the -26 dBFS override limit in `App.tsx`, and the 0.99 near-clip and 1e-7 near-zero amplitudes, which are duplicated in `captureProcessor.ts`. `error_detection_experiments/snapshot.py` copies the block clipping rule (24 samples, run of 3, 0.1%).
- `algorithm_version` is the literal `basic-calibration-v1` in both `blockMetadata.ts` and `block_incoming.py`. Changing it or adding a QC field needs a matching backend change, deployed first.
- Update `qc.test.ts` and the participant guide (`docs/participant_recording_guide_vi.md`) too.
- Phase 4's `catalog.py` still reads the legacy per-sentence `qc_metrics`, so it raises "metadata is incomplete" on block records.

**Upload protocol.** The client sends `POST /api/v1/recording/block-upload` as multipart with exactly two parts, `audio_file` and `metadata` (JSON), plus an `Idempotency-Key` header. The backend validates the WAV while streaming it (RIFF, format code 3 Float32, mono, rate/duration agreement), computes SHA-256 and sanitizes metadata. Unknown fields are rejected and the full UA, device IDs and IP are dropped. It then atomically commits the immutable pair to `RAW_MASTER/` through a storage abstraction (`app/storage/{local,gcs}.py`) and returns only `{"status":"accepted"}`. A failed upload keeps the block in page memory, and a retry reuses the same idempotency key. The legacy per-sentence `/upload` endpoint still exists.

**Consent.** The consent flow is in `src/components/ConsentScreen.tsx` and `src/consent/`. The education level chosen on the setup screen decides the forms (`consentPathwayFor` in `src/config/speakerSession.ts`). High-school students get parent consent plus student assent (`MINOR`). University students must confirm they are 18+ and sign only the adult form (`ADULT`), with no parental consent. The browser encrypts records with a public key (`VITE_CONSENT_PUBLIC_KEY`) and posts them to `/api/v1/consent`. The backend stores them under `CONSENT/<speaker>/`. `recorder_website/scripts/consent-keys.mjs` generates the keypair and decrypts records offline. Demo speakers cannot skip consent.

**Prompt data flow.** The website reads the per-speaker block layout from `recorder_website/src/data/master_corpus_script.json`, which is currently identical to `reading_script/v2_current/master_corpus_script_v2.json`. `src/data/prompts.ts` also imports `alignment_and_dataset/config/prompt_registry.reference.json`, so the frontend build (and `deploy/web.Dockerfile`, whose build context is the repo root) depends on that phase4 file. The registry is still `DRAFT`, and phase4 production runs fail closed until it is `READY` and `PROMPT_REGISTRY_READY=true`.

**Demo data.** The demo speakers `SPK_DEMO_*` use prompt IDs `DEMO_*`. Pilot speakers are `SPK_PILOT_*`. Exclude both from any dataset and delete `CONSENT/SPK_DEMO_*` records.

**Downstream phases.** Phase 3 gets only a `recording_id` through Celery. PostgreSQL, not Celery, is the authoritative state store (`PENDING → PROCESSING → COMPLETED`, with leases and `FAILED_RETRYABLE`). The resampling and quantization parameters are a scientific contract (see `audio_processing_worker/README.md`). Any change to them requires bumping `PIPELINE_VERSION`. Phase 4 selects only `COMPLETED` + `derived_ready=true` records from the DB. Directory contents never define a batch. MFA output is a boundary hypothesis, not a pronunciation label. The production pipeline doesn't slice blocks into per-prompt segments yet. The only slicer is the exploratory `scripts/prepare_mfa_corpus.py` (whole 10 s windows → 16 kHz PCM16 + `.lab`), which registers nothing.

## Invariants to preserve

- No browser-side DSP of any kind: no gain, filtering, denoising, normalization, trimming, compression or resampling. `getUserMedia` requests echoCancellation, noiseSuppression and autoGainControl all off.
- The participant UI has no skip, pause or per-sentence re-record. The only manual stop is the cough/noise button, which discards the whole block and restarts it. Any interruption invalidates the whole block: track loss, a device change, an audio-context interruption or the page going to the background.
- Native masters are immutable and never overwritten. Derivatives are create-if-absent.
- Permanent metadata stays pseudonymized: only the opaque speaker ID plus coarse platform data.

## Deployment

`deploy/` runs Caddy, which serves the built recorder and proxies `/api/*`, and the backend on one VM via `docker compose up -d --build`. `DOMAIN` is compiled into the recorder, so changing it requires a rebuild. The deployment runs the backend with `ENVIRONMENT=local`, which trusts the client-sent speaker ID. Caddy `basic_auth` is currently commented out so participants can record publicly. Phases 3 and 4 do not run on the VM. Cloud Run notes are in `upload_server/docs-cloud-run.md`.
