"""Step 16: semi-supervised self-training (the professor's suggestion), tested by rotation.

For each of the 8 human-labeled test speakers in turn (the held-out speaker):
  round 0  a teacher is fine-tuned on the human-labeled sentences of the other 7 speakers
  round r  the latest model scores every sentence of the 28 unlabeled training speakers with GOP; the
           most confident share is kept as pseudo-labels, and a fresh model is fine-tuned on the
           human labels plus those pseudo-labels
After every round, GOP is scored on the held-out speaker, who is never learned from, not even
through pseudo-labels. The 8 held-out results are pooled per round.

A pseudo-label is GOP's decision: wrong when gop_free > 0 (taught as the change GOP found), else
correct (taught as the expected pronunciation). Confidence is the distance of gop_free from 0.

Fixed before any result was seen:
  ROUNDS 3, KEEP 20% of each sound type's unlabeled sentences more per round (20%, 40%, 60%),
  half from the most confident "wrong" and half from the most confident "correct" (the rest from the
  other side if one runs short), every round re-chosen by the newest model, every model fine-tuned
  from the original with the settings of finetune_adapt.py.

    python self_train.py --dry       count sentences, no training
    python self_train.py             run it (resumes: finished folds and rounds are skipped)

Meant for a GPU. Writes gop/self_train/round_<r>/<speaker>.csv, gop/self_train/pseudo_<r>_<speaker>.csv
and results/report_self_train.md.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd
import torch

import gop
from common import RESULTS, VARIANTS_JSON, Clip, gold_speakers, load_clips
from finetune_adapt import EPOCHS, SEED, fine_tune, tagged
from finetune_human import labeled_set

ROUNDS = 3
KEEP = 0.20
OUT = gop.GOP_DIR / tagged("self_train")


def unlabeled(clips: list[Clip]) -> list[Clip]:
    """Every aligned sentence of the training speakers; none shares a prompt with a test speaker."""
    gold = set(gold_speakers())
    test_prompts = {c.prompt_id for c in clips if c.speaker in gold}
    return [c for c in clips if c.speaker not in gold and c.prompt_id not in test_prompts
            and gop.sentence_parts(c) is not None]


def choose(scores: pd.DataFrame, share: float) -> pd.DataFrame:
    """The most confident share of each sound type, balanced between wrong and correct."""
    picks = []
    for _, s in scores.groupby("category"):
        n = round(share * len(s))
        wrong = s[s["gop_free"] > 0].sort_values("gop_free", ascending=False)
        right = s[s["gop_free"] <= 0].sort_values("gop_free")
        half = n // 2
        n_wrong = min(len(wrong), max(half, n - len(right)))
        n_right = min(len(right), n - n_wrong)
        picks += [wrong.head(n_wrong), right.head(n_right)]
    return pd.concat(picks)


def ids(scorer: gop.Scorer, clip: Clip, word: list[str]) -> torch.Tensor:
    before, after = gop.sentence_parts(clip)
    return torch.tensor([scorer.vocab[gop.token(p)] for p in before + word + after])


def score(scorer: gop.Scorer, clips: list[Clip], variants: dict) -> pd.DataFrame:
    rows = [gop.score_clip(scorer, c, variants[c.target_word]) for c in clips]
    df = pd.DataFrame([r for r in rows if r])
    return df.merge(pd.DataFrame({"stem": [c.stem for c in clips], "category": [c.category for c in clips]}), on="stem")


def run_fold(held: str, labeled: list[tuple], pool: list[Clip], variants: dict, base: gop.Scorer) -> None:
    clips = load_clips()
    test = [c for c in clips if c.speaker == held]
    by_stem = {c.stem: c for c in pool}
    human = [d for d in labeled if d[0].speaker != held]
    pseudo: list[tuple] = []
    for r in range(ROUNDS + 1):
        out = OUT / f"round_{r}" / f"{held}.csv"
        if out.exists() and (r == ROUNDS or (OUT / f"pseudo_{r + 1}_{held}.csv").exists()):
            if r < ROUNDS:  # resume: rebuild the next round's pseudo-labels from the saved choice
                chosen = pd.read_csv(OUT / f"pseudo_{r + 1}_{held}.csv").fillna({"best_change": ""})
                pseudo = [(by_stem[s], ids(base, by_stem[s], w.split())) for s, w in zip(chosen["stem"], chosen["taught"])]
            continue
        print(f"{held}, round {r}: fine-tuning on {len(human)} human + {len(pseudo)} pseudo-labeled sentences", flush=True)
        model = fine_tune(base, human + pseudo)
        tuned = gop.Scorer(model)
        out.parent.mkdir(parents=True, exist_ok=True)
        score(tuned, test, variants).to_csv(out, index=False)
        if r < ROUNDS:
            scores = score(tuned, pool, variants).fillna({"best_change": ""})
            chosen = choose(scores, KEEP * (r + 1)).copy()
            chosen["taught"] = [
                b if g > 0 else variants[by_stem[s].target_word]["canonical"][0]
                for s, g, b in zip(chosen["stem"], chosen["gop_free"], chosen["best_change"])]
            chosen.to_csv(OUT / f"pseudo_{r + 1}_{held}.csv", index=False)
            pseudo = [(by_stem[s], ids(base, by_stem[s], w.split())) for s, w in zip(chosen["stem"], chosen["taught"])]
        del model, tuned
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def report(speakers: list[str]) -> str:
    results = {"GOP, original": pd.read_csv(gop.GOP_DIR / "gop_scores.csv")}
    for r in range(ROUNDS + 1):
        name = "round 0 (human labels only)" if r == 0 else f"round {r} (+{round(100 * KEEP * r)}% pseudo)"
        results[name] = pd.concat([pd.read_csv(OUT / f"round_{r}" / f"{s}.csv") for s in speakers])
    rows = []
    for name, scores in results.items():
        df = gop.test_table(scores.drop(columns=["category"], errors="ignore"))
        for cat, s in [("ALL", df), *df.groupby("category")]:
            rows.append({"category": cat, "model": name, "BA": gop.fmt(s, gop.ba("gop_free_pred")),
                         "AUC": gop.fmt(s, gop.auc("gop_free")), "flags": round(s["gop_free_pred"].mean(), 2)})
    df = pd.DataFrame(rows)
    pseudo = pd.concat([pd.read_csv(OUT / f"pseudo_{r}_{s}.csv").assign(round=r)
                        for r in range(1, ROUNDS + 1) for s in speakers])
    kept = pseudo.assign(wrong=pseudo["gop_free"] > 0).groupby("round").agg(
        sentences_per_fold=("stem", lambda x: round(len(x) / len(speakers))), share_wrong=("wrong", "mean")).round(2)
    lines = ["# Self-training: human labels, then confident pseudo-labels (rotating the 8 test speakers)", "",
             "Each held-out speaker is scored by models that never learned from them; the 8 results are pooled.",
             "BA: balanced accuracy (0.50 = chance). AUC: ranking at any cut-off. flags: share marked wrong",
             "(the human rate is 0.28). 95% speaker-bootstrap interval in brackets.", ""]
    for metric in ("BA", "AUC", "flags"):
        t = df.pivot(index="category", columns="model", values=metric)[list(results)]
        lines += [f"## {metric}", "", t.reset_index().to_markdown(index=False), ""]
    lines += ["## Pseudo-labels kept", "", kept.reset_index().to_markdown(index=False), ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry", action="store_true", help="Count sentences, no training")
    args = ap.parse_args()
    base = gop.Scorer()
    labeled, _ = labeled_set(base)
    pool = unlabeled(load_clips())
    speakers = sorted(gold_speakers())
    per_fold = sum(len([d for d in labeled if d[0].speaker != speakers[0]]) + round(KEEP * r * len(pool))
                   for r in range(ROUNDS + 1))
    print(f"{len(labeled)} human-labeled sentences, {len(pool)} unlabeled, on {base.device}; "
          f"about {per_fold * EPOCHS * len(speakers)} sentence passes in all")
    if args.dry:
        return
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    for held in speakers:
        run_fold(held, labeled, pool, variants, base)
    RESULTS.mkdir(parents=True, exist_ok=True)
    text = report(speakers)
    (RESULTS / f"{tagged('report_self_train')}.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    np.random.seed(SEED)
    main()
