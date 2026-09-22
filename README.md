# CAPT Research Recording Pipeline

This workspace implements a four-phase pronunciation-research audio pipeline:

1. `Recording_pipeline` — timed calibration plus autonomous 6 × 10 prompt block capture.
2. `backend` — secure streaming block ingestion and immutable native-master storage.
3. `worker` — deterministic 16 kHz PCM16 derivation; block slicing is the next integration step.
4. `phase4` — manifest-driven MFA alignment and restricted internal dataset assembly.

![CAPT recording pipeline overview](docs/diagrams/pipeline-overview.svg)

See the consolidated [recording pipeline system design](docs/recording-pipeline-system-design.md)
for the 8-second READ / 5-second REST timing contract, upload protocol, privacy boundary,
deterministic block-slicing design, and post-IRB deployment gates.

Use the [60-sentence pilot demo runbook](docs/pilot-demo-runbook.md) to exercise calibration,
six-block capture, local ingestion, and verified export to a mounted restricted Google Drive folder.

For a researcher-first public staging pilot, use the
[staging deployment contract](docs/researcher-staging-deployment.md) to track authentication,
durable sessions, resumable upload, private cloud storage, and end-to-end acceptance tests.

The integrated 60-sentence demo registry remains `DRAFT`. This repository is suitable for engineering
and approved pilot preparation, but not yet for public participant recruitment or production data
collection.
