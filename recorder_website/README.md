# CAPT Research Audio Recorder — Autonomous Block Client

Mobile-first React/TypeScript client for remote pronunciation data collection. The 60-prompt
registry is displayed as six blocks of ten sentences. Each block is one continuous 130-second
native-rate mono Float32 recording.

## Run locally

```bash
npm install
npm run dev
```

Open the URL printed by Vite. `localhost` is an accepted secure context for microphone development.
For real backend uploads, copy `.env.example` to `.env.local`, set
`VITE_UPLOAD_MODE=backend`, and run Phase 2 on `http://localhost:8080`.

Useful checks:

```bash
npm test
npm run build
npm run lint
```

## Participant flow

```text
Enable Microphone
  → 5 s quiet-room check with PASS/WARNING/FAIL
  → 5 s natural-voice check for level, SNR and clipping
  → inspect live AnalyserNode meter
  → Start Block
  → repeat ten times automatically:
       READ 0–8 s → REST / STAY QUIET 8–13 s
  → stop exactly after 130 s of captured audio frames
  → Take a Breath
  → create native Float32 WAV Blob + timing JSON Blob
  → POST multipart block upload
  → unlock Start Next Block only after server acceptance
```

There is no Next, Skip, pause, manual stop, playback review, or per-sentence re-record control.
An interruption invalidates the whole active block. A failed upload retains the completed block in
page memory and offers Retry Upload with the same idempotency key.

## Timing contract

The AudioWorklet's captured sample-frame count is the authoritative clock. UI progress is derived
from that value; independent `setTimeout` calls do not define research boundaries. Each JSON file
contains ten exact records:

```json
{"prompt_id":"P_001","start_ms":0,"read_end_ms":8000,"end_ms":13000}
```

The next window begins immediately at the previous `end_ms`. The tenth ends at 130,000 ms.

## Audio path and constraints

```text
getUserMedia({
  channelCount: 1,
  echoCancellation: false,
  noiseSuppression: false,
  autoGainControl: false
})
  → MediaStreamAudioSourceNode
  → AnalyserNode
  → AudioWorkletNode
  → native-rate mono IEEE Float32 WAV
```

Requesting DSP off cannot guarantee that microphone hardware, the operating system, or the browser
performed no upstream processing. Requested constraints and observable settings are recorded for
audit. No browser-side gain, filtering, denoising, normalization, trimming, compression, or
resampling is performed.

## Upload contract

The client sends exactly two file parts to `POST /api/v1/recording/block-upload`:

- `audio_file`: the 130-second native Float32 WAV Blob;
- `metadata`: the version 2.0 JSON Blob with block identity, ten windows, audit and capture metrics.

Mock upload remains the default for safe UI development. Backend mode uses the Phase 2 service.

## Browser lifecycle and mobile cautions

Track loss, input-device change, audio-context interruption, or moving the page to the background
aborts the active block. The participant must keep the page visible and the device awake. Physical
testing is still required on supported iOS, Android and desktop devices, particularly for memory,
screen-lock behavior, Float32 WAV creation, and uploads on weak networks.

The 130-second Float32 buffer is about 25 MiB at 48 kHz before WAV packaging; temporary peak page
memory is higher while both PCM and Blob representations exist. This must be measured on the
minimum supported phone before recruitment.

## Research and deployment status

The integrated 60-sentence registry at `../alignment_and_dataset/config/prompt_registry.reference.json` is still `DRAFT`.
Production authentication, consent/session assignment, durable resume, authoritative three-block
completion, and downstream block slicing remain pre-recruitment work. See the consolidated
[system design](../docs/recording-pipeline-system-design.md).
