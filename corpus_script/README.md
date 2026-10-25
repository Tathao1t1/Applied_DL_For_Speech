# Corpus script

All reading-script files for the recording study. Tools that build and check them stay in `scripts/`.

| Folder | Contents | Status |
|---|---|---|
| `v2_current/` | `pronunciation_script_v2.csv` (review sheet with `Change_Type`, previous text/target), `master_corpus_script_v2.json` (website schema), `validator_issues_v2.csv` (0 errors) | Candidate final script, pending advisor sign-off. **Not yet deployed** to the website. |
| `v1_generated/` | `master_corpus_script.json` from `generate_corpus.py`, plus review exports from `export_corpus_review.py` | Original generated script. Identical to `Recording_pipeline/src/data/master_corpus_script.json`, which is what the website serves today. |
| `shared_core/` | `shared_core_script.json` and review exports | Shared core sentences read by every speaker. |
| `reviews/2026-10-14/` | FINAL SCRIPT export from the Google Sheet, linguist review (`ANNOTATED`, `FLAGS`), validator report on the old script | Inputs that produced v2. |

## Rebuild v2

```bash
R="corpus_script/reviews/2026-10-14"
python scripts/build_script_v2.py \
    "$R/14th_October_pronunciation_script_review - FINAL SCRIPT.csv" \
    "$R/14th_October_script_review_FLAGS.csv" \
    --pilot-json corpus_script/v1_generated/master_corpus_script.json
python scripts/validate_script_quality.py corpus_script/v2_current/pronunciation_script_v2.csv \
    --out corpus_script/v2_current/validator_issues_v2.csv
```

The build is deterministic: rerunning it reproduces the committed v2 files byte for byte.

## Deploying v2 to the website

Copy `v2_current/master_corpus_script_v2.json` over `Recording_pipeline/src/data/master_corpus_script.json`. Do this only after sign-off and before the first participant records, because prompt IDs and text change.
