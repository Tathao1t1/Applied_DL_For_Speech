# CAPT 60-Sentence Pilot Demo Runbook

This runbook exercises the recorder, local ingestion gateway, immutable raw-master storage, and a
verified copy into a Google Drive for Desktop folder. It is a researcher-operated engineering demo,
not a substitute for the authenticated public deployment required for participant recruitment.

## 1. What the demo covers

- 60 DRAFT prompts in six blocks of ten;
- five-second quiet-room calibration;
- five-second normal-voice calibration;
- visible PASS, WARNING, or FAIL guidance;
- one continuous 130-second Float32 WAV and one JSON file per block;
- backend WAV/schema/checksum validation;
- six immutable WAV/JSON pairs in `upload_server/storage/RAW_MASTER`;
- checksum-verified copying into a mounted restricted Google Drive folder.

The calibration is a technical collection gate. It does not denoise, filter, normalize, resample,
or judge pronunciation.

## 2. Prepare a restricted Drive destination

Use an institution-approved Google Workspace Shared Drive. Install Google Drive for Desktop on the
research computer and confirm that the restricted destination appears under a path similar to:

```text
/Users/YOUR_ACCOUNT/Library/CloudStorage/GoogleDrive-YOUR_ACCOUNT/Shared drives/
  CAPT Restricted Research Data/incoming
```

Do not use a link-public folder. Do not put participant names in the destination path or filenames.

## 3. Start the local ingestion gateway

In terminal 1:

```bash
cd /Users/ttt/Applied_DL_For_Speech/backend
source .venv/bin/activate
ENVIRONMENT=local STORAGE_BACKEND=local \
  uvicorn app.main:app --host 127.0.0.1 --port 8080 --no-access-log
```

Check `http://127.0.0.1:8080/health`; it should return `{"status":"ok"}`.

## 4. Start the recorder in backend mode

Create `recorder_website/.env.local` with:

```env
VITE_UPLOAD_MODE=backend
VITE_BACKEND_URL=http://localhost:8080
VITE_DEBUG_SPEAKER_ID=SPK_PILOT_DEMO
```

In terminal 2:

```bash
cd /Users/ttt/Applied_DL_For_Speech/recorder_website
npm run dev
```

Open the Vite URL in a current browser. `localhost` is permitted for microphone development.

## 5. Student-facing pilot procedure

Read these instructions before beginning:

> Read each highlighted sentence once, as naturally as possible, using your normal voice and
> speaking pace. If you finish early, wait quietly. Do not speak during REST / STAY QUIET. The
> recorder advances automatically; do not refresh or leave the page.

Then complete this sequence:

1. Enable the microphone.
2. Start the room check and remain silent for five seconds.
3. Resolve any FAIL result; a WARNING may continue for pilot observation.
4. Start the voice check and read the displayed phrase once in a normal voice.
5. Resolve any quiet-speech, clipping, SNR, signal, or interruption failure.
6. Start Block 1 and allow all ten forced windows to complete.
7. Wait for Upload confirmed before starting the next block.
8. Repeat through Block 6.

Expected recording time is 13 minutes of captured block audio, plus calibration, uploads and
participant-controlled breaks.

## 6. Confirm the local raw masters

After completion, terminal 3 should report six of each file type:

```bash
cd /Users/ttt/Applied_DL_For_Speech/backend
find storage/RAW_MASTER -maxdepth 1 -name '*.wav' | wc -l
find storage/RAW_MASTER -maxdepth 1 -name '*.json' | wc -l
```

The filenames are server UUIDs. The JSON files contain block IDs, prompt windows, calibration
evidence, native audio facts, and the server-computed WAV SHA-256.

## 7. Preview and perform the Drive export

First run a non-writing verification:

```bash
cd /Users/ttt/Applied_DL_For_Speech/backend
source .venv/bin/activate
python scripts/export_raw_masters.py \
  --source storage/RAW_MASTER \
  --destination "/ABSOLUTE/PATH/TO/Shared drives/CAPT Restricted Research Data/incoming" \
  --dry-run
```

After checking the destination permissions, perform the copy:

```bash
python scripts/export_raw_masters.py \
  --source storage/RAW_MASTER \
  --destination "/ABSOLUTE/PATH/TO/Shared drives/CAPT Restricted Research Data/incoming" \
  --confirm-restricted-destination
```

The exporter:

- verifies every source WAV against its stored SHA-256;
- copies WAV and JSON as a pair;
- never overwrites a conflicting destination;
- verifies an already-exported pair on a repeated run;
- never deletes or modifies the local raw master.

Wait for Google Drive for Desktop to report that syncing is complete, then verify the files in the
Drive web interface. Local export completion alone does not prove that Google Drive finished its
network synchronization.

## 8. What changes for public participants

The mounted-folder exporter works only for a local researcher-run demo. A public deployment needs:

- HTTPS static hosting for the Vite application;
- the production FastAPI service on Cloud Run or an approved equivalent;
- unique, short-lived participant authorization rather than `X-Debug-Speaker-ID`;
- private durable landing storage;
- a server-side Drive API exporter with retry and monitoring;
- server-authoritative six-block assignment, resume, and completion.

Never put Google credentials, Drive folder permissions, service-account keys, or a reusable study
secret in the frontend. Public recruitment remains blocked until IRB and institutional approval.
