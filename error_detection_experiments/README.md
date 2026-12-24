# Pilot fine-tuning trial (exploratory)

This is a first end-to-end run, from the recorded blocks to a Wav2Vec2 target-word error detector, using a majority vote of three local labeling tools, checked against a small human gold set. It skips the phase 3/4 database, so nothing here is a production dataset. 

Everything runs on this machine, because the consent forms rule out commercial cloud AI. Audio and labels are written to `CAPT_WORK` (`~/CAPT_work/corpus_v1/`; the code default is still `pilot_v1`), outside the repo and OneDrive. Don't commit them.

## Setup
```bash
cd error_detection_experiments
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```
MFA comes from the `mfa` conda env, with the `english_us_arpa` acoustic model, dictionary and G2P model downloaded.

## Run: corpus_v1 (current)
```bash
export CAPT_WORK=~/CAPT_work/corpus_v1
# 0. Freeze the recordings and pick 8 test speakers. Never overwritten; a new version needs a new CAPT_WORK
.venv/bin/python snapshot.py --recordings ~/"OneDrive - Fulbright University Vietnam/CAPT_Recordings"
# 1. Cut blocks into 16 kHz per-prompt clips (whole 10 s window), from the frozen links
../audio_processing_worker/.venv/bin/python ../scripts/prepare_mfa_corpus.py --recordings $CAPT_WORK/recordings --out $CAPT_WORK/clips
# 2. Build a dictionary with expected L1 error versions of each target word (variants.py)
.venv/bin/python build_dict.py
# 3. Align: MFA picks the pronunciation that best fits each word
(cd $CAPT_WORK && conda run -n mfa mfa align clips custom.dict english_us_arpa mfa_out --clean --overwrite)
# 4. Pre-label each target word with three local tools, then take the majority vote
.venv/bin/python prelabel.py && .venv/bin/python vote.py
# 5-6. Human labeling. Run this now and again whenever someone finishes a round; it does the next step
#      and says who has to do what. Rules: docs/annotation_guideline.md
.venv/bin/python annotate.py
.venv/bin/python annotate.py --another-practice       # 40 new sentences, when agreement is below 0.6
.venv/bin/python annotate.py --start-main             # once, after practice, when the advisor has approved the guideline
# 7. Frozen wav2vec2 features, then train on vote labels and test on the human labels
.venv/bin/python extract_features.py
.venv/bin/python train_eval.py                        # -> results/report_gold.md
#    --labels vote-smoke tests the code before human labels exist
# 8. No training labels: Goodness of Pronunciation from the espeak phoneme model, tested on the human labels
.venv/bin/python gop.py                               # -> gop/gop_scores.csv, results/report_gop.md
# 9-12. Does more training data help? All tested on the human labels
.venv/bin/python learning_curve.py                    # 7/14/21/28 training speakers -> results/report_learning_curve.md
.venv/bin/python finetune_adapt.py                    # fine-tune on our speakers, GOP labels -> results/report_adapt.md
.venv/bin/python confident_labels.py                  # keep only confident labels -> results/report_confident.md
.venv/bin/python l2arctic_finetune.py                 # fine-tune on L2-ARCTIC expert labels -> results/report_l2arctic.md
#       needs `hf auth login` and approved access to KoelLabs/L2Arctic (CC BY-NC 4.0)
# 13. Learn from the human labels by rotating the 8 test speakers (learn from 7, test the 8th)
.venv/bin/python beat_gop.py                          # cut-off per sound, and a judge -> results/report_beat_gop.md
# 14. GPU only: fine-tune on the human-labeled speakers, same rotation (not run yet)
.venv/bin/python finetune_human.py --dry              # counts sentences; drop --dry on the GPU -> results/report_human_ft.md
# 15. More labels: one person labels the training students in batches of 4, same guideline and page
.venv/bin/python annotate_more.py                     # builds the next batch, collects finished ones -> labels/single_labels.csv
```
Fine-tuning scripts accept `--trial` to time a few updates first. Results so far, in plain words: `PROGRESS.md`.
The first trial is in `~/CAPT_work/pilot_v1/` (no human labels; test speakers SPK_001 and SPK_031).

## Human labeling, for both people
| Stage | Who | What happens |
|---|---|---|
| 1. Practice | A and B, separately | Label the same 40 training sentences |
| 2. Compare | A and B together, then the advisor | Listen to the differences, clarify the guideline, approve it |
| 3. Main round | A and B, separately | Label the same 480 test sentences |
| 4. Settle | A and B together | Agree on one label where the answers differ. Agreement is measured before this |
| 4b. Advisor | Advisor | Only if A and B sent sentences on: decides those from `bundles/advisor.zip` |
| 5. Finish | Computer | Writes `labels/human_labels.csv` |

`annotate.py` runs on person A's computer. Person B gets `bundles/practice_B.zip`, later `bundles/human_B.zip`, unzips it, opens `index.html` in Chrome and sends back the CSV it saves. The zip holds participants' voices: hand it over directly (AirDrop or USB), not by email or a public link. B needs nothing installed.

The answer is whether the target sound is right or wrong (or right with another sound wrong); naming the error is optional, and only right/wrong differences have to be settled. The page shows one category at a time with its rules beside it, plays the word and then the sentence, and moves on after each answer. When settling, sit together at one computer. Each sentence hides A's and B's answers until you press V, and similar cases come one after another. Write any rule you agree on in the note, and press Q to send a sentence to the advisor if you still disagree. `labels/settling_summary.md` then counts how the differences were settled and lists the notes, for the next guideline version.

Volume is evened out with one gain per clip; the clips in `clips/` are unchanged. `annotate.py` finds finished files in `labels/` or Downloads, and never replaces a finished file in `labels/`.

## One-person batches (after the main round)
Agreement reached kappa 0.72 in round 2, so one person now labels each training sentence. `annotate_more.py` fixes a random order of the 28 training students once (`labels/single_plan.csv`, 7 batches of 4) and builds one batch at a time: `bundles/single_<n>/index.html`, and `single_<n>.zip` to hand to someone else. A batch is about 260 sentences, roughly 1.5 hours. Each batch hides 20 already-settled test sentences (4 per sound); they never go into training and only check that the answers still match the settled ones (`labels/single_check.md`). Don't tell the labeler which ones they are. Run the script again when `single_<n>.csv` is saved; it collects the file and builds the next batch.

## Notes
- **Annotation design.** Three independent local tools vote on correct vs error. MFA chooses among the pronunciations we listed; the two phone recognizers write down what they hear. A label needs at least 2 votes and a strict majority; "uncertain" and "unmatched" count as abstentions. Error types are kept for information only.
- **The vote gives the training labels; people give the test labels.** Tools trained only on native English can share blind spots that a vote can't fix. The human-checked gold speakers measure each tool's real accuracy and the model's, and they never appear in training.
- **Test speakers** are in `gold_speakers.txt`. They stay the same when new participants are added. None of them shares sentences with another speaker.
- **Vote check:** a category's vote labels are used for training only if the vote reaches 0.75 balanced accuracy against the human labels (`VOTE_GATE`, fixed before labeling). Otherwise people label that category's training sentences.
- Don't use the page without `--blind` for test labels. It shows the tools' answers, which would bias the people checking them.
- Report the model against the `vote_BA` baseline. A model trained on vote labels has to beat the vote to show it learned anything beyond copying it.
- `pytest tests` covers the variant rules, phone matching, vote rules, snapshot rules, agreement and the blind page.
