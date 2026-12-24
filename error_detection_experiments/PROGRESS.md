# Progress report: detecting pronunciation errors (18 Dec 2026)

For the professor and the team. Plain language first; file names and settings for teammates are at the end.

## Research question

To what extent can fine-tuning a speech model on a **small, carefully labeled local** set of recordings improve the detection of pronunciation errors by Vietnamese learners of English, compared with using the model as it is, or training it on larger data that is labeled automatically or comes from elsewhere?

## In short

- The best method so far is a ready-made speech model used **as it is, with no training (GOP)**. It is right about **70%** of the time, where 50% is guessing.
- Every training approach we tried on a laptop ended at **67–71%**, so none clearly beat it.
- The human labels are now reliable. The two listeners agree on **89%** of sentences (kappa 0.72, target 0.6).
- **New (18 Dec, university GPU):** training on our human-labeled students gave **69%** (2, 4 or 7 students alike), and the professor's self-training gave **69%** after 3 rounds. Neither beats the 70% baseline. At this data size, careful local labels do not measurably help. Full write-up: `results/report_2026-12-18.html`.
- **Professor's rule (18 Dec):** sentences the two listeners disagree on are dropped, not settled by discussion. The test set is now the **425 agreed sentences**. On them: original model **72%**; human-label training (agreed labels only) **71%** at 2, 4 and 7 students; self-training **71–72%**; L2-ARCTIC 68–71%. Three seeds and whole-model training give the same picture. Paper draft: `results/latex/report.tex`.

## 1. Setup

- **Recordings:** 36 students each read English sentences, 2,010 sentences in all. Each sentence has one **target word** with a sound that is hard for Vietnamese speakers. There are 5 kinds of sound:
  - "th" (think)
  - s / sh / z (shop)
  - consonant groups (desk)
  - long vs short vowels (sheep / ship)
  - final d / t (bad / bat)
- **Test set:** 8 students, 480 sentences. Two listeners marked every target word right or wrong, and their settled answers are the "truth" every method is scored against.
- **Training set:** the other 28 students, about 1,500 sentences. Nobody listened to these, so their answers can only come from the computer.
- **Accuracy:** all accuracies below are measured on the 8 test students. They are *balanced*: right and wrong words count equally, so 50% = guessing.

## 2. Methods compared

| Method | How it works | Learned from | Accuracy |
|---|---|---|---|
| A. Vote of three tools | Three speech tools each guess right/wrong; majority wins | no one | 62% |
| B. Trained model | wav2vec2 learns from the 28 training students, using A's votes as answers | 28 students, computer answers | about 64% |
| **C. GOP** | A model that already recognizes speech sounds checks: does "think" sound more like "think" or "tink"? | **no one** | **70%** |

How C does on each kind of sound:

| Sound | C's accuracy |
|---|---|
| "th" | 82% (good) |
| s / sh / z | 79% (good) |
| Consonant groups | 67% (fair) |
| Long vs short vowels | 63% (weak) |
| Final d / t | 58% (close to guessing) |

## 3. Attempts to beat GOP (all on a laptop)

| Attempt | What the model learned from | Accuracy |
|---|---|---|
| GOP as it is (baseline) | nothing | **70%** |
| Small model on more of our students: 7 / 14 / 21 / 28 students | computer answers (GOP's) | 62% / 67% / 67% / 70% |
| Retrain GOP's speech model on our students: 7 / 14 / 28 students | computer answers | 69% / 69% / 68% |
| Keep only the answers the computer is sure about | computer answers, filtered | 64% |
| Retrain on a public expert-labeled dataset (L2-ARCTIC): 4 / 14 / 24 speakers | expert answers, non-local | 67% / 67% / 68% |
| Separate pass/fail line per sound | human answers (learn from 7 test students, test the 8th) | 67% |
| Small "judge" combining GOP with other clues | human answers (same rotation) | 71% |

What we learned:

1. **More data helps only if its answers are good.** With computer answers, a model copies their mistakes and stops at GOP's level.
2. **Filtering computer answers made things worse.** The confident cases are the easy ones, so the model never learns the hard cases.
3. **Expert-labeled public data was improving.** "th" rose from 65% to 76% between 4 and 24 speakers, but it did not overtake the original. Only 4 of its 24 speakers are Vietnamese, and they read different sentences.
4. **Adjusting how GOP's score is read** (a different line per sound, or the judge) didn't clearly help either.

## 4. Human labels

| Sound | Agreement, round 1 (kappa) | Round 2 (kappa) |
|---|---|---|
| All | 0.33 | **0.72** |
| "th" | 0.26 | 0.76 |
| Final d / t | 0.30 | 0.75 |
| s / sh / z | 0.41 | 0.70 |
| Long vs short vowels | 0.21 | 0.67 |
| Consonant groups | 0.52 | 0.65 |

After settling round 1, listener B relabeled all 480 sentences. The professor approved counting round 2 as the agreement result. Scored against either set of labels, GOP stays at about 70%.

## 5. What our recordings show

Our recordings didn't make the detector more accurate when used as automatically labeled training data. They were essential in two other ways: they are the only reliable test of the detector, and they show the errors students actually make.

| Sound | Most common error the listeners heard | Times |
|---|---|---|
| Final d / t | **final sound dropped** ("bad" → "ba") | 30 |
| | "d" said as "t" (the error the sentences were designed for) | 2 |
| "th" | Vietnamese-style "t"; "this" → "dis" | 18; 6 |
| Consonant groups | one consonant dropped ("desk" → "des") | 15 |
| Long vs short vowels | swapped ("sheep" ↔ "ship") | 15 |
| s / sh | "sh" → "s" | 6 |

- **The final d / t sentences test the wrong error.** Students drop the final sound or don't release it, as in Vietnamese. This likely explains why every method stays near 58% on this sound.
- **Students differ a lot.** Among the 8 test students, 20% to 48% of target words were wrong. With only 8 test students, scores can move a few points depending on who is in the test set.

## 6. Semi-supervised learning (professor's suggestion): done

The professor suggested this approach. A model learns from the human-labeled students, labels the 28 unlabeled students, keeps its most confident predictions, and retrains on them, for a few rounds.

**Test design: rotation.** Only the 8 labeled students have human answers, so they are the only possible test. Each round, one is set aside as the test. The model learns from the other 7 plus its confident predictions on the 28, and is scored on the one set aside. This repeats 8 times, so all 480 sentences are tested and none is ever learned from.

| Step | Learns from | Tested on | Status |
|---|---|---|---|
| 0. GOP as it is | nothing | 8 labeled students, rotating | done: 70% |
| 1. Fine-tune on human labels only (2, 4, 7 students) | the other 7 labeled students | the student set aside | done: 69%, 69%, 69% |
| 2. Self-training, rounds 1–3 | step 1 + confident predictions on the 28 | the student set aside | done: 69%, 69%, 69% (305, 609, 915 sentences added) |

Step 1 answers "does a small, carefully labeled local set help?" Step 2 answers "does labeling the rest with that model help further?"

These settings will be fixed before running, and never changed after seeing test scores. The values below are proposals:
- 3 rounds.
- Keep the most confident 20% of predictions for each sound type, split evenly between "right" and "wrong", so the model doesn't drift toward easy cases.
- Stop early if a round adds nothing new.

Settings used: 3 rounds, keeping 20%, 40% and 60% of each sound type's unlabeled sentences, balanced between right and wrong. Each model was retrained from the original.

**Compute:** both steps took 2 h 14 min on the university GPU (FUV SLURM cluster).

**Still queued on the GPU:** step 1 training all 24 layers, L2-ARCTIC training all 24 layers, and step 1 repeated with two more random seeds.

## 7. Other next steps

- Redesign the final d / t sentences around dropped final sounds.
- If more labeling is ever done, **one listener per student is enough** now that agreement is good. That is half the work.
- **Before writing up:** confirm that no student asked to withdraw (the window closed on 15 Dec), especially the 8 test students.

## 8. Open questions

1. GPU: resolved. The professor approved the FUV SLURM cluster. Delete the recordings from it at the end of the project.
2. Research question wording:
   - We judge one target sound per sentence, so "target-phoneme level" is more accurate than "phoneme level".
   - "Underserved, low-proficiency" needs support (school, region, a proficiency score) or softer wording, because proficiency wasn't measured.
3. Is "no measurable gain at this size" an acceptable answer to write up, or should we label more students first?

## Limits to report

- The test set is 8 students, so differences of 1–2 points are within noise. Every table above comes from one run.
- Method C was chosen after seeing method B's results. C is a standard method and was not tuned on the test set.
- The laptop runs trained only the top 4 of 24 layers, for 3 epochs. A full GPU run may differ.
- L2-ARCTIC is licensed for non-commercial research only (CC BY-NC 4.0) and must be cited.

---

## For teammates: where things are

Code is in `error_detection_experiments/`; the steps and commands are in `README.md`. Data and results are in `~/CAPT_work/corpus_v1/` and never in the repo. Always `export CAPT_WORK=~/CAPT_work/corpus_v1` first.

| Result | File (under `CAPT_work/corpus_v1/`) | Script |
|---|---|---|
| Final human labels (truth) | `labels/human_labels.csv` | `annotate.py`, `agreement.py` |
| Agreement, round 1 / round 2 | `labels/human_agreement.md`, `labels/human_agreement_round2.md` | `agreement.py` |
| Methods A and B | `results/report_gold.md` | `train_eval.py` |
| GOP (method C) | `results/report_gop.md`, `gop/gop_scores.csv` | `gop.py` |
| More students | `results/report_learning_curve.md` | `learning_curve.py` |
| Retrain on our students | `results/report_adapt.md` | `finetune_adapt.py` |
| Confident answers only | `results/report_confident.md` | `confident_labels.py` |
| L2-ARCTIC | `results/report_l2arctic.md` | `l2arctic_finetune.py` |
| Cut-off per sound, judge | `results/report_beat_gop.md` | `beat_gop.py` |
| Fine-tune on human labels (GPU) | `results/report_human_ft.md` | `finetune_human.py` |
| Self-training (GPU) | `results/report_self_train.md` | `self_train.py` |
| GPU results write-up | `results/report_2026-12-18.html` | — |
| Meeting slides-style report | `results/meeting_report_2026-12-16.html` | — |

Settings shared by every fine-tuning run so far:
- Model: `facebook/wav2vec2-xlsr-53-espeak-cv-ft`
- Training: top 4 of 24 layers, 3 epochs, AdamW, learning rate 3e-5, 4 sentences per update, seed 20261215
- GOP cut-off: 0, fixed in advance

**Running on the GPU:** the data and code are in `~/capt` on the FUV cluster, with a conda env at `~/capt/env`. Jobs go through SLURM (`sbatch`), never on the login node. Variations are set with environment variables: `CAPT_TOP_LAYERS` (default 4), `CAPT_SEED`, and `CAPT_TAG` (added to output names so runs don't overwrite each other).
