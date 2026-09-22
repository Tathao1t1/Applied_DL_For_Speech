# CAPT Phase 4 — Alignment Platform and Internal Dataset Assembly

See the consolidated [recording pipeline system design](../docs/recording-pipeline-system-design.md)
for implemented boundaries and the post-IRB production architecture.

Phase 4 consumes only Phase 3 records explicitly marked `COMPLETED` and `derived_ready=true`.
For each selected recording ID, it resolves `speaker_id` and `prompt_id` from that recording's
exact Phase 2 research metadata object. Directory contents never define a batch.

The 30-sentence reference script is integrated as a hash-linked `DRAFT` registry. It is not yet a
production-approved pronunciation script. Consequently:

```text
PHASE4_PLATFORM_READY=true
PROMPT_REGISTRY_READY=false
PRODUCTION_ALIGNMENT_READY=false
```

The repository contains the `DRAFT` reference registry plus a conspicuously `TEST_ONLY` synthetic
fixture. Neither can pass the production readiness gate until the final script is formally
approved, versioned, reviewed for dictionary coverage, and promoted through configuration.

## Workflow

```text
Phase 3 database selection
  → versioned batch manifest
  → checksum-verified temporary MFA corpus
  → mfa validate
  → OOV/validation gate
  → mfa align
  → preserve raw TextGrids + SHA-256
  → parse word/phone intervals
  → structural/time/accounting QC
  → internal datasets.Dataset.save_to_disk
  → READY_FOR_ANNOTATION
```

MFA output is stored as machine-generated boundary hypotheses. It is not a gold pronunciation
label and Phase 4 never infers correctness, substitutions, deletions, or insertions.

## Prompt registry

The integrated reference file is `config/prompt_registry.reference.json`. It is deliberately
`DRAFT` until a researcher records formal approval of this exact document version. A registry
follows:

```json
{
  "registry_version": "researcher-assigned-immutable-version",
  "status": "READY",
  "prompts": [
    {
      "prompt_id": "ID_FROM_APPROVED_PHASE1_INVENTORY",
      "canonical_text": "RESEARCHER_APPROVED_TEXT",
      "enabled": true
    }
  ]
}
```

Prompt IDs must be unique; text must be nonblank; `enabled` must be a strict boolean. Production
also requires `PROMPT_REGISTRY_READY=true`. Missing and disabled prompts fail individually before
corpus construction. No ASR or automatic production G2P path exists.

For a custom dictionary, run the separate vocabulary report before participant alignment. The
report lists OOV words and prompt IDs; it never edits the dictionary or registry.

## Install

Python 3.10+ and Montreal Forced Aligner are required for real alignment. Install MFA in its own
Conda environment according to the deployment's supported MFA release, then install Phase 4:

```bash
cd /Users/ttt/Applied_DL_For_Speech/phase4
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
mfa version
python -m app.cli check-mfa
```

The dictionary, acoustic model, optional MFA config, and timeouts are environment configuration.
Custom model/dictionary files or directories receive SHA-256 provenance. Managed MFA model names
retain their configured reference and installed MFA version.

## Test and synthetic infrastructure run

The synthetic command uses generated audio, a `TEST_ONLY` prompt, and a fixture TextGrid generator.
It tests platform wiring but does **not** claim to test MFA's scientific alignment quality.

```bash
cd /Users/ttt/Applied_DL_For_Speech/phase4
source .venv/bin/activate
pytest -q
ruff check .
mypy app tests

export DATABASE_URL=sqlite:///phase4-demo.db
export STORAGE_BACKEND=local
export PHASE2_METADATA_ROOT=storage/synthetic-phase2
export ALIGNMENT_STORAGE_ROOT=storage/ALIGNMENT_RUNS
export DATASET_OUTPUT_ROOT=storage/datasets
python -m app.cli synthetic
```

## Future production run

Production remains blocked until the researcher finalizes, approves, and reviews the registry.
Once approved:

```bash
cd /Users/ttt/Applied_DL_For_Speech/phase4
source .venv/bin/activate
set -a; source .env; set +a

alembic upgrade head
python -m app.cli validate-registry --mode production
python -m app.cli vocabulary-preflight --dictionary /approved/custom/dictionary.dict
python -m app.cli check-mfa
python -m app.cli run-batch --mode production --limit 1000
```

The final command fails closed before corpus construction unless both the registry document status
and environment readiness flag are ready. `mfa validate` must then return successfully with zero
reported OOVs before `mfa align` can run.

Exact command arrays are:

```text
[mfa, version]
[mfa, validate, CORPUS, DICTIONARY, ACOUSTIC_MODEL,
 --output_directory, VALIDATION_OUTPUT, --config_path, CONFIG_IF_SET]
[mfa, align, CORPUS, DICTIONARY, ACOUSTIC_MODEL, ALIGNMENT_OUTPUT,
 --clean, --config_path, CONFIG_IF_SET]
```

All use `shell=False`, captured stdout/stderr, return codes, UTC timestamps, duration, and bounded
timeouts.

## Artifacts and privacy

Each batch stores its manifest, MFA logs/summaries, raw TextGrids, parsed JSON, checksums, and full
provenance below `ALIGNMENT_RUNS/<batch_id>`. Dataset builds use `datasets.save_to_disk` and retain
the canonical derivative locator rather than decoding or resampling audio again. Failed records
remain in the database and a failure manifest.

All speaker splits require caller-selected weights and are deterministic by seed. The saved split
manifest refuses silent replacement, and automated checks enforce no speaker overlap.

The result is a pseudonymized restricted research dataset, not an anonymous or public dataset.
There is no Hub publication, public ACL, MFA-to-error-label conversion, GOP, or model-training code.
