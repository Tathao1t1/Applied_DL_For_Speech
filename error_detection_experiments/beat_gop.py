"""Step 13: try to beat GOP's fixed cut-off with the human labels, by rotating the test speakers.

The 8 test speakers are the only sentences with human answers. Each method below learns from 7 of
them and is scored on the 8th, once for every speaker; the 8 held-out results are then pooled.
So no sentence is ever judged by something that saw its own answer, or its speaker's answers.

  gop             GOP (gop_free) with the fixed cut-off 0: nothing learned, the reference
  cutoff          GOP with one cut-off per sound type, the one with the best BA on the 7 speakers
  judge           a logistic regression on clues fixed before running: both GOP scores, the
                  sound type, the three tools' answers, and the target word's timing (word,
                  last vowel and last consonant length, loudness)
  judge+expert    the judge plus the GOP score of the model fine-tuned on 24 L2-ARCTIC speakers
                  (exploratory: added after seeing that model's results)

Writes results/report_beat_gop.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from app.alignment.textgrid_parser import parse_textgrid
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import RESULTS, load_clips
from gop import GOP_DIR, SKIP, auc, ba, fmt, test_table
from prelabel import target_interval
from train_eval import tool_binary
from variants import VOWELS, base

CLIP = 20.0  # GOP scores are log-likelihood differences; cap the rare huge ones
CATEGORIES = ["Consonant_Clusters", "Dental_Fricatives", "Final_Voicing", "Sibilants", "Tense_Lax_Vowels"]


def timing(stems: set[str]) -> pd.DataFrame:
    """Length of the target word, its last vowel and the consonants after it, from MFA."""
    rows = []
    for clip in load_clips():
        if clip.stem not in stems or (span := target_interval(clip)) is None:
            continue
        start, end, _ = span
        aln = parse_textgrid(clip.textgrid, word_tier_aliases=("words",), phone_tier_aliases=("phones",))
        phones = [p for p in aln.phones if p.phone_raw.lower() not in SKIP
                  and p.start_seconds >= start - 1e-4 and p.end_seconds <= end + 1e-4]
        vowels = [i for i, p in enumerate(phones) if base(p.phone_raw) in VOWELS]
        last = vowels[-1] if vowels else None
        vowel = phones[last].end_seconds - phones[last].start_seconds if last is not None else 0.0
        coda = phones[last].end_seconds if last is not None else start
        rows.append({"stem": clip.stem, "word_s": end - start, "vowel_s": vowel, "coda_s": end - coda})
    return pd.DataFrame(rows)


def table() -> pd.DataFrame:
    scores = pd.read_csv(GOP_DIR / "gop_scores.csv")
    expert = pd.read_csv(GOP_DIR / "l2arctic_24" / "gop_scores.csv")[["stem", "gop_free"]]
    df = test_table(scores).merge(expert.rename(columns={"gop_free": "gop_expert"}), on="stem", how="left")
    df = df.merge(timing(set(df["stem"])), on="stem", how="left")
    for col in ("gop_free", "gop_expected", "gop_expert"):
        df[col + "_none"] = (~np.isfinite(df[col].astype(float))).astype(int)
        df[col + "_c"] = df[col].astype(float).replace([np.inf, -np.inf], np.nan).fillna(-CLIP).clip(-CLIP, CLIP)
    for tool in ("mfa_label", "pm_label", "al_label"):
        df[tool + "_err"] = df[tool].map(tool_binary).fillna(0.5)
    for col in ("word_s", "vowel_s", "coda_s", "span_rms_dbfs"):
        df[col] = df[col].fillna(df[col].median())
    df["vowel_share"] = df["vowel_s"] / df["word_s"].clip(lower=1e-3)
    return df


def columns(df: pd.DataFrame, expert: bool) -> pd.DataFrame:
    X = df[["gop_free_c", "gop_free_none", "gop_expected_c", "gop_expected_none", "mfa_label_err",
            "pm_label_err", "al_label_err", "word_s", "vowel_s", "coda_s", "vowel_share",
            "span_rms_dbfs"]].copy()
    if expert:
        X[["gop_expert_c", "gop_expert_none"]] = df[["gop_expert_c", "gop_expert_none"]]
    for cat in CATEGORIES:  # each sound type gets its own threshold and its own use of each clue
        on = (df["category"] == cat).astype(float)
        X["is_" + cat] = on
        for col in ("gop_free_c", "gop_expected_c", "vowel_s", "coda_s", "vowel_share"):
            X[f"{col}_x_{cat}"] = X[col] * on
    return X


def best_cutoff(s: pd.DataFrame) -> float:
    if s["y"].nunique() < 2:
        return 0.0
    grid = np.unique(s["gop_free_c"])
    return float(max(grid, key=lambda t: balanced_accuracy_score(s["y"], (s["gop_free_c"] > t).astype(int))))


def rotate(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["gop_pred"] = (df["gop_free_c"] > 0).astype(int)
    for held in df["speaker"].unique():
        test, train = df["speaker"] == held, df["speaker"] != held
        for cat, s in df[train].groupby("category"):
            rows = test & (df["category"] == cat)
            df.loc[rows, "cutoff_pred"] = (df.loc[rows, "gop_free_c"] > best_cutoff(s)).astype(int)
        for name, expert in (("judge", False), ("judge+expert", True)):
            X = columns(df, expert)
            clf = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, class_weight="balanced", max_iter=5000))
            clf.fit(X[train], df.loc[train, "y"])
            df.loc[test, name + "_score"] = clf.predict_proba(X[test])[:, 1]
            df.loc[test, name + "_pred"] = (df.loc[test, name + "_score"] > 0.5).astype(int)
    df["gop_score"] = df["gop_free_c"]
    return df


METHODS = [("gop", "GOP, cut-off 0"), ("cutoff", "GOP, cut-off per sound"),
           ("judge", "Judge"), ("judge+expert", "Judge + expert-trained score")]


def report(df: pd.DataFrame) -> str:
    rows = []
    for cat, s in [("ALL", df), *df.groupby("category")]:
        row = {"category": cat, "n": len(s), "human_error_rate": round(s["y"].mean(), 2)}
        for key, _ in METHODS:
            row[key + "_BA"] = fmt(s, ba(key + "_pred"))
            row[key + "_flags"] = round(s[key + "_pred"].mean(), 2)
        for key in ("gop", "judge", "judge+expert"):
            row[key + "_AUC"] = fmt(s, auc(key + "_score"))
        rows.append(row)
    out = pd.DataFrame(rows)
    return "\n".join([
        "# Beating GOP's fixed cut-off with the human labels (rotating the 8 test speakers)", "",
        f"{len(df)} usable test sentences. Each method learns from 7 speakers and is scored on the 8th;",
        "the 8 held-out results are pooled. BA: balanced accuracy (0.50 = chance). flags: share marked",
        "wrong. AUC: ranking at any cut-off. 95% speaker-bootstrap interval in brackets.", "",
        "judge+expert was added after seeing the L2-ARCTIC results, so it is exploratory.", "",
        "## BA and flags", "",
        out[["category", "n", "human_error_rate"] + [c for k, _ in METHODS for c in (k + "_BA", k + "_flags")]]
        .to_markdown(index=False), "",
        "## AUC", "",
        out[["category", "gop_AUC", "judge_AUC", "judge+expert_AUC"]].to_markdown(index=False), ""])


def main() -> None:
    df = rotate(table())
    text = report(df)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "report_beat_gop.md").write_text(text, encoding="utf-8")
    df.to_csv(GOP_DIR / "beat_gop_predictions.csv", index=False)
    print(text)


if __name__ == "__main__":
    main()
