# CAPT corpus of Vietnamese learners of English

This repository holds the code behind a pronunciation corpus of Vietnamese high-school and
university students reading English, and the pilot study that used it to test automatic
pronunciation error detection. The reading script targets five error categories that Vietnamese
speakers are known for: dental fricatives, final voicing, sibilants, consonant clusters and
tense/lax vowels.

![CAPT recording pipeline overview](docs/diagrams/pipeline-overview.svg)

## Folders

| Folder | What it is |
|---|---|
| `reading_script/` | The reading script (v1, the current v2, demo speakers) and its review files |
| `scripts/` | Tools that generate and check the script, build the consent text, slice recordings for alignment, and copy new recordings to OneDrive |
| `recorder_website/` | Browser recorder: consent, room and voice checks, 6 timed blocks of 10 sentences per speaker |
| `upload_server/` | Upload API that validates each block and stores it unchanged |
| `deploy/` | Docker Compose setup that runs the website and upload API on one VM |
| `audio_processing_worker/` | Converts stored recordings to 16 kHz audio for analysis |
| `alignment_and_dataset/` | Forced alignment (Montreal Forced Aligner) and dataset assembly |
| `error_detection_experiments/` | The pilot study: human annotation, GOP baseline and fine-tuning experiments |
| `docs/` | System design, research constraints, annotation guideline, participant guide, IRB consent text |
| `meeting_notes/` | Notes from research meetings |

Each code folder has its own README with setup and test commands. `CLAUDE.md` describes how the
parts fit together.

## Where things stand (December 2026)

- 36 speakers recorded 201 blocks (2,010 sentences); collection paused on 12 December 2026.
- Two annotators labeled the 8 test speakers. The 425 sentences they agreed on form the test set.
- The untrained GOP detector reached a balanced accuracy of 0.72. Fine-tuning on up to 7 labeled
  speakers, self-training and expert labels from L2-ARCTIC did not improve on it. Details are in
  `error_detection_experiments/PROGRESS.md`.

## Data handling

Recordings, labels and results never go into this repository. Analysis outputs live in a separate
working folder (`CAPT_WORK`). The consent forms rule out commercial cloud AI services, so all
processing runs on a local machine or the university GPU cluster.
