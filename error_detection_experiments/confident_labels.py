"""Step 11: train only on the automatic labels the computer is sure about.

Same classifier and features as learning_curve.py (frozen wav2vec2-base, all 28 training
speakers), tested on the human labels of the test speakers. What changes is which training
sentences are kept:

  all        every GOP decision (gop_free > 0 = wrong), the earlier result
  confident  per category, the half of the sentences whose GOP score is furthest from the cut-off
  agree      only sentences where GOP and the three-tool vote give the same answer
  both       agree, and among those the confident half

Fixed before any result was seen. Writes results/report_confident.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score

from common import FEATURES, RESULTS
from learning_curve import MODEL, load
from train_eval import fit_predict


def confident_half(df: pd.DataFrame) -> pd.DataFrame:
    margin = df["gop_free"].abs()
    return df[margin >= margin.groupby(df["category"]).transform("median")]


def main() -> None:
    train, test = load()
    train = train[train["gop_free"].notna()].copy()
    agree = train[train["vote"].notna() & (train["vote"] == train["gop"])]
    sets = {"all": train, "confident": confident_half(train), "agree": agree, "both": confident_half(agree)}
    feats = np.load(FEATURES / f"{MODEL}.npz", allow_pickle=True)
    index = {s: i for i, s in enumerate(feats["stems"])}
    X_all = feats["span"]
    layers = list(range(1, X_all.shape[1]))
    rows = []
    for name, tr_all in sets.items():
        pred = pd.Series(0, index=test.index)
        for cat, te in test.groupby("category"):
            tr = tr_all[tr_all["category"] == cat]
            pred[te.index] = fit_predict(X_all[[index[s] for s in tr["stem"]]], tr["gop"].to_numpy().astype(int),
                                         tr["speaker"].to_numpy(), X_all[[index[s] for s in te["stem"]]], layers)
        for cat, s in [("ALL", test), *test.groupby("category")]:
            rows.append({"category": cat, "training set": name, "n_train": int((tr_all["category"] == cat).sum()) if cat != "ALL" else len(tr_all),
                         "BA": round(balanced_accuracy_score(s["y"], pred[s.index]), 2)})
        print(f"{name} done", flush=True)
    df = pd.DataFrame(rows)
    # How often the kept labels match the vote / are wrong can't be checked: training speakers have no human labels.
    test["gop_pred"] = (test["gop_free"] > 0).astype(int)
    gop_alone = {cat: round(balanced_accuracy_score(s["y"], s["gop_pred"]), 2) for cat, s in [("ALL", test), *test.groupby("category")]}
    ba = df.pivot(index="category", columns="training set", values="BA")[list(sets)]
    ba["GOP alone"] = pd.Series(gop_alone)
    n = df.pivot(index="category", columns="training set", values="n_train")[list(sets)]
    text = "\n".join([
        "# Training only on confident automatic labels (test: human labels, 8 speakers)", "",
        "Balanced accuracy (0.50 = chance) of the classifier trained on all 28 training speakers.", "",
        ba.reset_index().to_markdown(index=False), "", "Training sentences kept:", "",
        n.reset_index().to_markdown(index=False), ""])
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "report_confident.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
