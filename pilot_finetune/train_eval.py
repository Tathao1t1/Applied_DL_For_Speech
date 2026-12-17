"""Step 7: probe frozen wav2vec2 features per error category.

--protocol gold (default): train on the 3-tool vote labels, test on human-checked gold speakers.
--protocol loso: leave-one-speaker-out over human labels for every speaker.
"""

from __future__ import annotations

import argparse
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, f1_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import FEATURES, LABELS, PRELABELS, RESULTS, gold_speakers

warnings.filterwarnings("ignore")
C_GRID = (0.01, 0.1, 1.0)
RNG = np.random.default_rng(0)


def load_labels(source: str) -> pd.DataFrame:
    pre = pd.read_csv(PRELABELS / "prelabels.csv")
    if source == "human":
        hum = pd.read_csv(LABELS / "human_labels.csv")[["stem", "human_binary"]]
        df = pre.merge(hum, on="stem")
        df = df[df["human_binary"] != "unusable"]
        df["y"] = (df["human_binary"] == "error").astype(int)
    else:  # smoke test only: MFA pre-labels stand in for human labels
        df = pre.copy()
        df["y"] = (df["mfa_label"] != "correct").astype(int)
    df["mfa_pred"] = (df["mfa_label"] != "correct").astype(int)
    df["pm_pred"] = (~df["pm_label"].isin(["correct", "uncertain"])).astype(int)
    df["al_pred"] = (~df["al_label"].isin(["correct", "uncertain"])).astype(int)
    df["vote_pred"] = (df["vote_label"] == "error").astype(int)
    return df


# ---------------------------------------------------------------- gold protocol

VOTE_GATE = 0.75  # fixed on 2026-12-12, before any human label existed
TOOLS = {"MFA": "mfa_label", "espeak": "pm_label", "allosaurus": "al_label", "vote": "vote_label"}


def tool_binary(label: object) -> float:
    """1 = error, 0 = correct, NaN = abstained."""
    if not isinstance(label, str) or label in ("uncertain", "unmatched", "no_majority", ""):
        return np.nan
    return 0.0 if label == "correct" else 1.0


def fmt_ba(y: np.ndarray, pred: np.ndarray, speakers: np.ndarray) -> str:
    """Balanced accuracy with a speaker-bootstrap interval: one person's sentences aren't independent."""
    if len(np.unique(y)) < 2:
        return "n/a (one class)"
    lo, hi = speaker_bootstrap(pd.DataFrame({"speaker": speakers, "y": y, "pred": pred}), "pred")
    return f"{balanced_accuracy_score(y, pred):.2f} [{lo:.2f}, {hi:.2f}]"


def vote_gate(test: pd.DataFrame) -> pd.DataFrame:
    """Is the vote good enough to be the training label? Only voted items count; the rest are never trained on."""
    rows = []
    for cat, s in test.groupby("category"):
        s = s[s["vote_y"].notna()]
        y, pred = s["y"].to_numpy().astype(int), s["vote_y"].to_numpy().astype(int)
        ok = len(np.unique(y)) == 2 and balanced_accuracy_score(y, pred) >= VOTE_GATE
        rows.append({"category": cat, "n_voted": len(s), "vote_BA": fmt_ba(y, pred, s["speaker"].to_numpy()),
                     "train_on_vote": "yes" if ok else "NO: label by hand"})
    return pd.DataFrame(rows)


def gold_protocol(model_key: str, gold: list[str], labels_source: str) -> list[str]:
    pre = pd.read_csv(PRELABELS / "prelabels.csv")
    pre["vote_y"] = pre["vote_label"].map(tool_binary)
    test = pre[pre["speaker"].isin(gold)].copy()
    if labels_source == "human":
        hum = pd.read_csv(LABELS / "human_labels.csv")[["stem", "human_binary"]]
        test = test.merge(hum, on="stem")
        test = test[test["human_binary"] != "unusable"]
        test["y"] = (test["human_binary"] == "error").astype(int)
    else:  # smoke test only: the vote stands in for the human gold labels
        test = test[test["vote_y"].notna()].copy()
        test["y"] = test["vote_y"].astype(int)
    train = pre[~pre["speaker"].isin(gold) & pre["vote_y"].notna()].copy()
    # No test sentence in training: SPK_001_B read the same 60 sentences as gold speaker SPK_001.
    train = train[~train["prompt_id"].isin(test["prompt_id"])]
    train["y"] = train["vote_y"].astype(int)

    feats = np.load(FEATURES / f"{model_key}.npz", allow_pickle=True)
    index = {s: i for i, s in enumerate(feats["stems"])}
    X_all = feats["span"]
    layers = list(range(1, X_all.shape[1], 1 if X_all.shape[1] <= 13 else 2))

    out = [f"## wav2vec2 `{model_key}`: train on vote labels ({len(train)} items, "
           f"{train['speaker'].nunique()} speakers), test on {', '.join(gold)} ({len(test)} items)", ""]
    model_rows = []
    for cat in sorted(pre["category"].unique()):
        tr, te = train[train["category"] == cat], test[test["category"] == cat]
        if te.empty:
            continue
        Xtr = X_all[[index[s] for s in tr["stem"]]]
        Xte = X_all[[index[s] for s in te["stem"]]]
        ytr, yte, g = tr["y"].to_numpy(), te["y"].to_numpy(), tr["speaker"].to_numpy()
        spk = te["speaker"].to_numpy()
        pred = fit_predict(Xtr, ytr, g, Xte, layers)
        shuf = fit_predict(Xtr, RNG.permutation(ytr), g, Xte, layers)
        vote = te["vote_y"].fillna(0).to_numpy().astype(int)  # no_majority counted as 'correct'
        model_rows.append({"category": cat, "n_train": len(tr), "n_test": len(te),
                           "test_error_rate": round(yte.mean(), 2), "model_BA": fmt_ba(yte, pred, spk),
                           "vote_BA": fmt_ba(yte, vote, spk), "shuffled_BA": fmt_ba(yte, shuf, spk)})
    out += [pd.DataFrame(model_rows).to_markdown(index=False), ""]
    return out


def tool_accuracy(gold: list[str], labels_source: str) -> list[str]:
    """How often each tool agrees with the gold labels, per category and for the vote by strength."""
    pre = pd.read_csv(PRELABELS / "prelabels.csv")
    test = pre[pre["speaker"].isin(gold)].copy()
    if labels_source == "human":
        hum = pd.read_csv(LABELS / "human_labels.csv")[["stem", "human_binary"]]
        test = test.merge(hum, on="stem")
        test = test[test["human_binary"] != "unusable"]
        test["y"] = (test["human_binary"] == "error").astype(float)
    else:
        test["y"] = test["vote_label"].map(tool_binary)
        test = test[test["y"].notna()]
    rows = []
    for cat, s in [("ALL", test)] + list(test.groupby("category")):
        row = {"category": cat, "n": len(s)}
        for name, col in TOOLS.items():
            b = s[col].map(tool_binary)
            voted = b.notna()
            acc = (b[voted] == s["y"][voted]).mean() if voted.any() else np.nan
            row[name] = f"{acc:.2f} ({voted.mean():.0%} voted)"
        rows.append(row)
    by_strength = test.groupby("vote_strength").apply(
        lambda s: pd.Series({"n": len(s), "vote_agrees_with_gold": round(
            (s["vote_label"].map(tool_binary) == s["y"]).mean(), 2) if (s["vote_label"] != "no_majority").any() else np.nan}))
    return ["## Tool accuracy on the gold set", "",
            "Agreement with the gold label on items where the tool voted; the share of items it voted on in brackets.", "",
            pd.DataFrame(rows).to_markdown(index=False), "", "Vote accuracy by vote strength:", "",
            by_strength.to_markdown(), "",
            f"Can the vote be the training label? Needs balanced accuracy of at least {VOTE_GATE}:", "",
            vote_gate(test.assign(vote_y=test["vote_label"].map(tool_binary))).to_markdown(index=False), ""]


def make_clf(c: float):
    return make_pipeline(StandardScaler(), LogisticRegression(C=c, class_weight="balanced", max_iter=3000))


def fit_predict(X: np.ndarray, y: np.ndarray, groups: np.ndarray, X_test: np.ndarray, layers: list[int]) -> np.ndarray:
    """Pick (layer, C) by inner grouped CV on the training speakers only, then predict."""
    if len(np.unique(y)) < 2:
        return np.full(len(X_test), y[0])
    n_inner = min(4, len(np.unique(groups)))
    best, best_score = (layers[len(layers) // 2], 0.1), -1.0
    for layer in layers:
        for c in C_GRID:
            preds = np.empty_like(y)
            for tr, va in GroupKFold(n_inner).split(X, y, groups):
                if len(np.unique(y[tr])) < 2:
                    preds[va] = y[tr][0]
                    continue
                preds[va] = make_clf(c).fit(X[tr, layer], y[tr]).predict(X[va, layer])
            score = balanced_accuracy_score(y, preds)
            if score > best_score:
                best, best_score = (layer, c), score
    layer, c = best
    return make_clf(c).fit(X[:, layer], y).predict(X_test[:, layer])


def speaker_bootstrap(df: pd.DataFrame, col: str, n: int = 1000) -> tuple[float, float]:
    speakers = df["speaker"].unique()
    scores = []
    for _ in range(n):
        pick = RNG.choice(speakers, len(speakers), replace=True)
        s = pd.concat([df[df["speaker"] == sp] for sp in pick])
        if s["y"].nunique() == 2:
            scores.append(balanced_accuracy_score(s["y"], s[col]))
    return (float(np.percentile(scores, 2.5)), float(np.percentile(scores, 97.5))) if scores else (np.nan, np.nan)


def run(model_key: str, df: pd.DataFrame, shuffle: bool) -> pd.DataFrame:
    feats = np.load(FEATURES / f"{model_key}.npz", allow_pickle=True)
    index = {s: i for i, s in enumerate(feats["stems"])}
    df = df[df["stem"].isin(index)].copy()
    X_all = feats["span"][[index[s] for s in df["stem"]]]  # [N, L+1, D]
    layers = list(range(1, X_all.shape[1], 1 if X_all.shape[1] <= 13 else 2))
    df["model_pred"] = -1
    for cat, sub in df.groupby("category"):
        idx = sub.index.to_numpy()
        X, y, g = X_all[df.index.get_indexer(idx)], sub["y"].to_numpy(), sub["speaker"].to_numpy()
        if shuffle:
            y = RNG.permutation(y)
            df.loc[idx, "y"] = y
        for spk in np.unique(g):
            te = g == spk
            df.loc[idx[te], "model_pred"] = fit_predict(X[~te], y[~te], g[~te], X[te], layers)
    return df


def summarize(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    rows = []
    for cat, s in df.groupby("category"):
        row = {"category": cat, "n": len(s), "error_rate": round(s["y"].mean(), 2)}
        for col in cols:
            ba = balanced_accuracy_score(s["y"], s[col]) if s["y"].nunique() == 2 else np.nan
            lo, hi = speaker_bootstrap(s, col)
            row[f"{col}_BA"] = f"{ba:.2f} [{lo:.2f}, {hi:.2f}]"
            row[f"{col}_F1"] = round(f1_score(s["y"], s[col], zero_division=0), 2)
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--protocol", choices=["loso", "gold"], default="gold",
                    help="gold: train on vote labels, test on human-checked gold speakers")
    ap.add_argument("--labels", choices=["human", "mfa-smoke", "vote-smoke"], default="human")
    ap.add_argument("--gold-speakers", nargs="+", default=gold_speakers())
    ap.add_argument("--models", nargs="+", default=["base", "xlsr"])
    args = ap.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    if args.protocol == "gold":
        if args.labels == "mfa-smoke":
            ap.error("use --labels human or vote-smoke with --protocol gold")
        lines = [f"# Pilot results: vote-trained model, tested on gold speakers ({args.labels} labels)", ""]
        if args.labels == "vote-smoke":
            lines += ["**SMOKE TEST: the vote stands in for the human gold labels, so tool and vote accuracy "
                      "are inflated and vote_BA is trivially 1.00. These numbers only show the code runs.**", ""]
        lines += ["BA = balanced accuracy (0.50 = chance), 95% speaker-bootstrap interval in brackets.", ""]
        lines += tool_accuracy(args.gold_speakers, args.labels)
        for key in args.models:
            if (FEATURES / f"{key}.npz").exists():
                lines += gold_protocol(key, args.gold_speakers, args.labels)
        out = RESULTS / "report_gold.md"
        out.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        print(f"\nWrote {out}")
        return
    if args.labels == "vote-smoke":
        ap.error("vote-smoke is for --protocol gold")
    labels = load_labels(args.labels)
    lines = [f"# Pilot probe results ({args.labels} labels)", ""]
    if args.labels == "mfa-smoke":
        lines += ["**SMOKE TEST: labels are MFA pre-labels, not human labels. These numbers only show the "
                  "code runs; the MFA baseline is trivially perfect here.**", ""]
    lines += [f"{len(labels)} items, {labels['speaker'].nunique()} speakers, leave-one-speaker-out. "
              "BA = balanced accuracy (0.50 = chance) with a 95% speaker-bootstrap interval.", ""]
    for key in args.models:
        if not (FEATURES / f"{key}.npz").exists():
            print(f"skip {key}: no features")
            continue
        df = run(key, labels, shuffle=False)
        table = summarize(df, ["model_pred", "mfa_pred", "pm_pred"])
        ctrl = summarize(run(key, labels, shuffle=True), ["model_pred"])[["category", "model_pred_BA"]]
        df.to_csv(RESULTS / f"predictions_{key}.csv", index=False)
        per_spk = df.groupby(["speaker", "category"]).apply(
            lambda s: pd.Series({"n": len(s), "errors": int(s["y"].sum()), "model_correct": int((s["y"] == s["model_pred"]).sum())}))
        per_spk.to_csv(RESULTS / f"per_speaker_{key}.csv")
        lines += [f"## wav2vec2 `{key}` (frozen, target-word pooling, logistic regression)", "",
                  table.to_markdown(index=False), "", "Shuffled-label control (should be about 0.50):", "",
                  ctrl.to_markdown(index=False), ""]
        print(f"\n== {key} ==\n{table.to_string(index=False)}\nshuffled control:\n{ctrl.to_string(index=False)}")
    (RESULTS / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nWrote {RESULTS / 'report.md'}")


if __name__ == "__main__":
    main()
