# CAPT Recording Pipeline — System Design

**Design status:** Pre-IRB engineering draft  
**Revision:** 0.5  
**Date:** 2026-09-16  
**Prompt registry:** `master-demo-script-60-v1.0` (`DRAFT`)

## 1. Current recording design

The collection unit is now one continuous **130-second prompt block**, not one independently
controlled sentence. The 60-prompt demo registry is presented as six blocks of ten prompts.

![Autonomous ten-prompt block](diagrams/autonomous-block-flow.svg)

For each prompt, the recorder enforces an exact 13-second window:

| Offset in window | Participant UI | Audio behavior |
|---|---|---|
| 0–8 seconds | Current sentence highlighted; green READ bar fills | Continuous capture |
| 8–13 seconds | Sentence dimmed; prominent REST / STAY QUIET indicator | Continuous capture |
| 13 seconds | Immediate transition to the next sentence | No stop, pause, or splice |

There is no Next or Skip control. The AudioWorklet stops automatically after exactly 130 seconds
of captured sample frames. Visual time is derived from those frames, rather than ten accumulated
JavaScript timers. This prevents UI scheduling drift from changing the research timestamps.

## 2. End-to-end boundaries

![Current CAPT recording pipeline](diagrams/pipeline-overview.svg)

| Phase | Responsibility | Status for block recordings |
|---|---|---|
| Phase 1 — browser | Timed room/voice calibration, deterministic teleprompter, continuous Float32 capture, WAV/JSON packaging, retry-safe upload UI | Implemented |
| Phase 2 — ingestion | Authorization, strict block schema, streaming WAV validation, privacy sanitization, SHA-256, immutable atomic commit | Implemented locally |
| Phase 3 — derivation | Verify native master, create deterministic 16 kHz PCM16 audio, then slice by approved windows | Existing sentence derivation must be extended for block slicing |
| Phase 4 — alignment | Resolve prompt text, align, validate and assemble governed internal datasets | Existing platform must consume the Phase 3 block slices |

The Phase 2-to-3 handoff is still operational/manual. The current code does not yet automatically
register a newly committed block with the derivation worker.

## 3. Browser audio path

```text
physical microphone
  → getUserMedia(mono; echo cancellation, noise suppression and AGC requested OFF)
  → MediaStreamAudioSourceNode
  → AnalyserNode (pre-block microphone meter)
  → AudioWorkletNode (continuous Float32 capture and frame clock)
  → native-rate mono IEEE Float32 WAV
```

Requesting browser DSP controls off is not proof that hardware, operating-system, or browser
processing was bypassed. Requested constraints and observable track settings are retained as
technical evidence.

Leaving the page, losing the audio track, changing the input device, or interrupting the audio
context invalidates the active block. The participant must restart that block; a partial master is
not uploaded.

## 4. Timing and metadata contract

Each upload has schema version `2.1`, recording type `PROMPT_BLOCK`, calibration evidence, and ten exact windows:

```json
{
  "block_id": "BLK_001",
  "timing": {
    "source": "AUDIO_SAMPLE_FRAMES",
    "window_ms": 13000,
    "read_ms": 8000,
    "rest_ms": 5000
  },
  "prompt_windows": [
    {"prompt_id": "P_001", "start_ms": 0, "read_end_ms": 8000, "end_ms": 13000},
    {"prompt_id": "P_002", "start_ms": 13000, "read_end_ms": 21000, "end_ms": 26000}
  ]
}
```

The backend rejects a block unless it has exactly ten unique prompt IDs and the windows are
contiguous exact 13-second intervals ending at 130,000 ms. It also checks that the WAV is mono,
IEEE Float32, sample-rate consistent with metadata, sample-aligned, structurally complete, and
130 seconds within the configured tolerance.

## 5. Upload and recovery protocol

After the tenth window:

1. The AudioWorklet returns the complete Float32 sample buffer.
2. The microphone track and audio context are stopped.
3. The UI switches to **Take a Breath**.
4. The client creates a WAV Blob and a JSON Blob.
5. Both are posted as multipart files to `POST /api/v1/recording/block-upload`.
6. The same idempotency key is reused when a failed upload is retried.
7. **Start Next Block** appears only after an HTTP `200`/`201` success with
   `{"status":"accepted"}`. The current server returns `201`.

If upload fails, the completed WAV and metadata stay in page memory and the only forward action is
Retry Upload. Refreshing or closing the page can still lose that in-memory retry copy. Production
resumability therefore requires an approved encrypted local persistence design or, preferably, a
server-authoritative session ledger and resumable upload protocol.

## 6. Storage and privacy

Phase 2 permanently stores two pseudonymized Tier-2 objects under a server-generated recording ID:

```text
RAW_MASTER/<recording_id>.wav   immutable native-rate 130-second master
RAW_MASTER/<recording_id>.json  sanitized block schedule, audio facts and SHA-256
```

The privacy sanitizer removes the client session ID, full User-Agent, original filenames, request
headers, token, device IDs, capabilities and verbose browser diagnostics. It retains the opaque
authorization-derived speaker ID, block/prompt schedule, registry version, coarse platform,
observable DSP settings, capture metrics and server-computed audio facts.

Local filesystem storage is for development only. Production requires private object storage with
public-access prevention, least-privilege service identities, approved region/retention/deletion
rules, audit logging and an immutable/retention control selected with institutional governance.

## 7. Deterministic derivation design for blocks

The native master must never be edited or overwritten. Phase 3 should perform this versioned,
reproducible transformation:

```text
130 s native Float32 master + exact prompt windows
  → verify source SHA-256 and WAV contract
  → pinned resampler: mono 16,000 Hz PCM16 block derivative
  → validate derivative duration/frame count/checksum
  → slice ten 13 s prompt derivatives at exact 16 kHz frame boundaries
  → retain read_end_ms=8000 so speech and expected-rest regions remain distinguishable
  → store each slice with source hash, block ID, prompt ID, window and pipeline provenance
```

At 16 kHz, each 13-second slice is exactly 208,000 frames; its READ boundary is exactly 128,000
frames. Keeping the full 13-second slice preserves the enforced rest interval for technical QC.
Alignment can use the prompt identity and the recorded READ boundary without changing the master.

This block slicer is the next required Phase 3 change. Until it is implemented and tested, block
masters can be safely collected by Phase 2 in approved testing, but they are not yet consumable by
the existing per-sentence Phase 3/Phase 4 path.

## 8. Technical gates

The implemented gates are transport and file-integrity gates, not pronunciation judgments:

- microphone permission and live pre-block level indication;
- five-second room-noise and five-second natural-voice calibration with explicit outcomes;
- exact AudioWorklet frame count for a complete block;
- no upload of an interrupted or partial block;
- strict metadata structure and exact window continuity;
- streamed request-size limit (128 MiB default for blocks);
- RIFF/WAV, Float32, mono, sample-rate, alignment and duration validation;
- checksum generation, privacy sanitization, atomic commit and idempotent retry.

Capture metrics for clipping, near-zero signal and worklet dropouts are retained, but a scientifically
validated automatic pass/fail rule is not yet applied to each READ region. Such thresholds must be
designed from approved pilot evidence and versioned before recruitment; pronunciation quality,
accent, ASR confidence or model scores must never be used as collection-technical gates.

## 9. Production architecture after IRB approval

The public surface should contain only HTTPS static hosting and an authenticated API edge. The
edge issues or validates short-lived, least-privilege tokens after the approved consent flow.
Identity/consent records remain in Tier 1; audio receives only an opaque speaker ID in Tier 2.

Private services and storage contain Phase 2 masters, Phase 3 derivatives and Phase 4 alignment
artifacts. No bucket, worker, database, MFA service or dataset is exposed as a browser route.

The session service must authoritatively assign one frozen registry version and blocks 1–6, record
accepted block IDs, support resume, reject duplicates/mismatched membership, and issue an opaque
completion receipt only after all six blocks are committed.

## 10. Readiness gates

Before an approved pilot:

- replace/finalize the DRAFT prompt registry and freeze its source hash;
- implement short-lived participant access, consent evidence, assignment, resume and completion;
- extend Phase 3 with deterministic block resampling/slicing and extend Phase 4 catalog ingestion;
- automate and reconcile the durable Phase 2-to-3 handoff;
- provision private production storage and approved retention/deletion controls;
- test real iOS, Android and desktop devices, including screen lock/background interruption;
- test weak-network retry, duplicate submission, server crash and storage rollback;
- measure block memory use and upload duration on minimum supported phones;
- use pilot evidence to define versioned signal-quality gates.

Public recruitment remains blocked until IRB and institutional deployment/governance approval.

## 11. Source locations

- Phase 1 recorder: `recorder_website/src/`
- Prompt registry: `alignment_and_dataset/config/prompt_registry.reference.json`
- Phase 2 ingestion gateway: `upload_server/app/`
- Phase 3 deterministic worker: `audio_processing_worker/app/`
- Phase 4 alignment platform: `alignment_and_dataset/app/`
- Cloud deployment notes: `upload_server/docs-cloud-run.md`

This engineering document does not authorize participant recruitment, data collection, a storage
region, retention period, or secondary research use.
