"""Step 9: does the extra (unlabeled) training data help?

Trains the frozen-wav2vec2 classifier from train_eval.py on 7, 14, 21 and all 28 training
speakers, with two kinds of automatic label, and tests every model on the human labels of the
test speakers:

  gop   the word is wrong when gop_free > 0 (gop.py). Uses no human label at all.
  vote  the three-tool majority vote (vote.py), as in the first pilot.

If the scores rise with more speakers, more data helps. If the classifier ends above GOP on its
own, training on the extra data adds something GOP doesn't already give. The design (speaker
counts, five random draws per count, base model, cut-off 0) was fixed before any result was seen.
Writes results/report_learning_curve.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score

from common import FEATURES, LABELS, PRELABELS, RESULTS, WORK, gold_speakers
from train_eval import fit_predict, tool_binary

SIZES = [7, 14, 21, 28]
DRAWS = 5
MODEL = "base"
RNG = np.random.default_rng(20261215)


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    gold = gold_speakers()
    pre = pd.read_csv(PRELABELS / "prelabels.csv")
    gop = pd.read_csv(WORK / "gop" / "gop_scores.csv")[["stem", "gop_free"]]
    pre = pre.merge(gop, on="stem")  # the few clips MFA could not align have neither score nor features
    pre["vote"] = pre["vote_label"].map(tool_binary)
    pre["gop"] = (pre["gop_free"] > 0).astype(float)
    test = pre[pre["speaker"].isin(gold)].merge(pd.read_csv(LABELS / "human_labels.csv")[["stem", "human_binary"]], on="stem")
    test = test[test["human_binary"] != "unusable"].copy()
    test["y"] = (test["human_binary"] == "error").astype(int)
    train = pre[~pre["speaker"].isin(gold) & ~pre["prompt_id"].isin(test["prompt_id"])].copy()
    return train, test


def main() -> None:
    train, test = load()
    feats = np.load(FEATURES / f"{MODEL}.npz", allow_pickle=True)
    index = {s: i for i, s in enumerate(feats["stems"])}
    X_all = feats["span"]
    layers = list(range(1, X_all.shape[1]))
    speakers = sorted(train["speaker"].unique())
    cats = sorted(test["category"].unique())
    rows = []
    for size in SIZES:
        for draw in range(1 if size >= len(speakers) else DRAWS):
            pick = set(RNG.choice(speakers, min(size, len(speakers)), replace=False))
            for source in ("gop", "vote"):
                pred = pd.Series(0, index=test.index)
                n_train = 0
                for cat in cats:
                    tr = train[(train["category"] == cat) & train["speaker"].isin(pick) & train[source].notna()]
                    te = test[test["category"] == cat]
                    n_train += len(tr)
                    pred[te.index] = fit_predict(X_all[[index[s] for s in tr["stem"]]], tr[source].to_numpy().astype(int),
                                                 tr["speaker"].to_numpy(), X_all[[index[s] for s in te["stem"]]], layers)
                for cat, s in [("ALL", test), *test.groupby("category")]:
                    rows.append({"labels": source, "speakers": size, "draw": draw, "n_train": n_train, "category": cat,
                                 "BA": balanced_accuracy_score(s["y"], pred[s.index])})
            print(f"{size} speakers, draw {draw + 1} done", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "learning_curve.csv", index=False)

    test["gop_pred"] = (test["gop_free"] > 0).astype(int)
    gop_alone = {cat: balanced_accuracy_score(s["y"], s["gop_pred"]) for cat, s in [("ALL", test), *test.groupby("category")]}
    lines = ["# Does more training data help? (test: human labels of the 8 test speakers)", "",
             f"Balanced accuracy (0.50 = chance), mean over {DRAWS} random draws of training speakers "
             "(one draw at 28: that is all of them). Spread over draws in brackets.", ""]
    for source in ("gop", "vote"):
        s = df[df["labels"] == source]
        mean = s.pivot_table(index="category", columns="speakers", values="BA", aggfunc="mean")
        spread = s.pivot_table(index="category", columns="speakers", values="BA", aggfunc=lambda v: v.max() - v.min())
        table = mean.round(2).astype(str) + spread.map(lambda v: f" (±{v / 2:.2f})" if v > 0 else "")
        table.columns = [f"{c} speakers" for c in table.columns]
        table["GOP alone"] = pd.Series(gop_alone).round(2)
        lines += [f"## Classifier trained on {source} labels", "", table.reset_index().to_markdown(index=False), ""]
    text = "\n".join(lines)
    (RESULTS / "report_learning_curve.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
