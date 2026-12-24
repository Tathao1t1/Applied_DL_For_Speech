# Corpus script

All reading-script files for the recording study. Tools that build and check them stay in `scripts/`.

| Folder | Contents | Status |
|---|---|---|
| `v2_current/` | `pronunciation_script_v2.csv` (review sheet with `Change_Type`, previous text/target), `master_corpus_script_v2.json` (website schema, includes the demo speakers), `validator_issues_v2.csv` (0 errors) | Candidate final script, pending advisor sign-off. **Not yet deployed** to the website. |
| `v1_generated/` | `master_corpus_script.json` from `generate_corpus.py`, plus review exports from `export_corpus_review.py` | Original generated script. The website (`recorder_website/src/data/master_corpus_script.json`) serves this plus the two demo speakers. |
| `demo/` | `demo_speakers.csv`, `demo_speakers.json` | Two dry-run speakers, `SPK_DEMO_001` (F, grade 10) and `SPK_DEMO_002` (M, grade 11), for testing the website before real participants. |
| `shared_core/` | `shared_core_script.json` and review exports | Shared core sentences read by every speaker. |
| `reviews/2026-10-14/` | FINAL SCRIPT export from the Google Sheet, linguist review (`ANNOTATED`, `FLAGS`), validator report on the old script | Inputs that produced v2. |

## Rebuild v2

```bash
R="reading_script/reviews/2026-10-14"
python scripts/build_script_v2.py \
    "$R/14th_October_pronunciation_script_review - FINAL SCRIPT.csv" \
    "$R/14th_October_script_review_FLAGS.csv" \
    --pilot-json reading_script/v1_generated/master_corpus_script.json
python scripts/validate_script_quality.py reading_script/v2_current/pronunciation_script_v2.csv \
    --out reading_script/v2_current/validator_issues_v2.csv
python scripts/build_demo_speakers.py --merge-into reading_script/v2_current/master_corpus_script_v2.json
```

The build is deterministic: rerunning it reproduces the committed v2 files byte for byte.

Every block has 2 sentences from each of the 5 categories, in shuffled order. The 14 Oct sheet
had grouped one category per block in blocks 1–5; `assign_blocks()` in `build_script_v2.py`
fixes that.

## Demo speakers

```bash
python scripts/build_demo_speakers.py \
    --merge-into recorder_website/src/data/master_corpus_script.json \
    --merge-into reading_script/v2_current/master_corpus_script_v2.json
```

* **Layout:** each demo speaker gets 60 sentences laid out like a real session, drawn from the
  same gated frame bank. No sentence repeats any main-study or pilot sentence.
* **Gaps in the frame bank:** five sibilant targets with no v2 frames (chair, juice, jacket, shoe,
  zoo) get a few demo-only sentences inside the script.
* **Keep demo data out of the dataset:** prompt IDs start with `DEMO_` and speaker IDs with
  `SPK_DEMO_`. Exclude both, and delete any consent records under `CONSENT/SPK_DEMO_*`.

## Deploying v2 to the website

Copy `v2_current/master_corpus_script_v2.json` over `recorder_website/src/data/master_corpus_script.json`. Do this only after sign-off and before the first participant records, because prompt IDs and text change.
