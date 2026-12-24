"""Step 14: does fine-tuning on a small, carefully labeled local set help? (the research question)

The phoneme model is fine-tuned exactly as in finetune_adapt.py, but on the human-labeled test
sentences, which are the only carefully labeled local data. To never test on a speaker the model
learned from, the 8 test speakers are rotated: for each held-out speaker, the model learns from k
of the other 7 and GOP is scored on the held-out one. The 8 held-out results are pooled.

What each sentence is taught as: MFA's phones for the other words, and for the target word
  correct                          the expected pronunciation
  an error type in variants.json   that error form (for example "think" as "tink")
  any other error                  the change GOP found, if it found one; else the sentence is left out
  unusable                         left out

Fixed before any result was seen: k = 2, 4, 7 speakers (nested, one seeded draw per held-out
speaker), and the training settings of finetune_adapt.py (top 4 layers, 3 epochs, AdamW 3e-5).

    python finetune_human.py --dry      count the training sentences, no training
    python finetune_human.py --trial    time 20 updates and estimate the full run
    python finetune_human.py            run it (resumes: finished folds are skipped)

Meant for a GPU. Writes gop/human_ft_<k>/<speaker>.csv and results/report_human_ft.md.
"""

from __future__ import annotations

import argparse
import json
import random
import time

import numpy as np
import pandas as pd
import torch

import gop
from common import HUMAN_LABELS, RESULTS, VARIANTS_JSON, gold_speakers, load_clips
from finetune_adapt import ACCUMULATE, EPOCHS, SEED, fine_tune, tagged

SIZES = [2, 4, 7]


def target_word(row: pd.Series, entry: dict, change: str) -> list[str] | None:
    if row["human_binary"] == "correct":
        return entry["canonical"][0].split()
    if row["human_binary"] != "error":
        return None
    forms = [pron for pron, tag in entry["errors"] if tag == row["human_label"]]
    if forms:
        return forms[0].split()
    return change.split() if change else None


def labeled_set(scorer: gop.Scorer) -> tuple[list[tuple], dict[str, int]]:
    """(clip, label ids) for every human-labeled test sentence that can be taught."""
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    human = pd.read_csv(HUMAN_LABELS).set_index("stem")
    scores = pd.read_csv(gop.GOP_DIR / "gop_scores.csv").fillna({"best_change": ""}).set_index("stem")
    gold, out = set(gold_speakers()), []
    counts = {"correct": 0, "error form": 0, "GOP change": 0, "left out": 0}
    for clip in load_clips():
        if clip.speaker not in gold or clip.stem not in human.index:
            continue
        row, entry = human.loc[clip.stem], variants[clip.target_word]
        change = scores.loc[clip.stem, "best_change"] if clip.stem in scores.index else ""
        word, parts = target_word(row, entry, change), gop.sentence_parts(clip)
        if word is None or parts is None:
            counts["left out"] += 1
            continue
        kind = "correct" if row["human_binary"] == "correct" else (
            "error form" if any(tag == row["human_label"] for _, tag in entry["errors"]) else "GOP change")
        counts[kind] += 1
        out.append((clip, torch.tensor([scorer.vocab[gop.token(p)] for p in parts[0] + word + parts[1]])))
    return out, counts


def draws(speakers: list[str]) -> dict[str, list[str]]:
    """For each held-out speaker, the other 7 in a seeded order: the first k are used at size k."""
    out = {}
    for held in speakers:
        rest = [s for s in speakers if s != held]
        random.Random(f"{SEED}-{held}").shuffle(rest)
        out[held] = rest
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry", action="store_true", help="Count the training sentences, no training")
    ap.add_argument("--trial", action="store_true", help="Time 20 updates and estimate the full run")
    args = ap.parse_args()
    scorer = gop.Scorer()
    data, counts = labeled_set(scorer)
    speakers = sorted(gold_speakers())
    order = draws(speakers)
    per_fold = sum(sum(sum(c.speaker in order[h][:k] for c, _ in data) for k in SIZES) for h in speakers)
    print(f"{len(data)} labeled sentences on {scorer.device}: {counts}")
    print(f"{len(SIZES) * len(speakers)} fine-tuning runs, {per_fold * EPOCHS} sentence passes in all")
    if args.dry:
        return
    if args.trial:
        start = time.time()
        fine_tune(scorer, data, max_updates=20)
        per_sentence = (time.time() - start) / (20 * ACCUMULATE)
        print(f"{per_sentence:.2f} s per sentence. Full run: about {per_fold * EPOCHS * per_sentence / 3600:.1f} h "
              f"of training, plus about {len(SIZES) * len(speakers)} min of scoring.")
        return
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    clips = load_clips()
    for k in SIZES:
        for held in speakers:
            out = gop.GOP_DIR / tagged(f"human_ft_{k}") / f"{held}.csv"
            if out.exists():
                continue
            subset = [d for d in data if d[0].speaker in order[held][:k]]
            print(f"k={k}, held-out {held}: fine-tuning on {len(subset)} sentences", flush=True)
            model = fine_tune(scorer, subset)
            tuned = gop.Scorer(model)
            rows = [gop.score_clip(tuned, c, variants[c.target_word]) for c in clips if c.speaker == held]
            out.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame([r for r in rows if r]).to_csv(out, index=False)
            del model, tuned
    RESULTS.mkdir(parents=True, exist_ok=True)
    text = report(speakers)
    (RESULTS / f"{tagged('report_human_ft')}.md").write_text(text, encoding="utf-8")
    print(text)


def report(speakers: list[str]) -> str:
    results = {"0 (original)": pd.read_csv(gop.GOP_DIR / "gop_scores.csv")}
    for k in SIZES:
        results[f"{k} labeled speakers"] = pd.concat(
            [pd.read_csv(gop.GOP_DIR / tagged(f"human_ft_{k}") / f"{s}.csv") for s in speakers])
    rows = []
    for name, scores in results.items():
        df = gop.test_table(scores)
        for cat, s in [("ALL", df), *df.groupby("category")]:
            rows.append({"category": cat, "model": name, "BA": gop.fmt(s, gop.ba("gop_free_pred")),
                         "AUC": gop.fmt(s, gop.auc("gop_free")), "flags": round(s["gop_free_pred"].mean(), 2)})
    df = pd.DataFrame(rows)
    lines = ["# Fine-tuning on a small, human-labeled local set (rotating the 8 test speakers)", "",
             "GOP (gop_free, cut-off 0) after fine-tuning on k human-labeled speakers, scored on a held-out",
             "speaker that was never learned from; the 8 held-out results are pooled. 0 = the original model.",
             "BA: balanced accuracy (0.50 = chance). AUC: ranking at any cut-off. flags: share marked wrong.",
             "95% speaker-bootstrap interval in brackets.", ""]
    for metric in ("BA", "AUC", "flags"):
        t = df.pivot(index="category", columns="model", values=metric)[list(results)]
        lines += [f"## {metric}", "", t.reset_index().to_markdown(index=False), ""]
    return "\n".join(lines)


if __name__ == "__main__":
    np.random.seed(SEED)
    main()
