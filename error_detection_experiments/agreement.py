"""Compare the two annotators, list disagreements, and merge the settled labels.

1. After both exports are in labels/:   agreement.py            -> labels/agreement.md, disagreements.csv
2. Settle them in the page made by:     make_review.py --adjudicate
   With labels/adjudicated.csv back:    agreement.py --settled  -> labels/settling_summary.md (rules agreed on)
3. Any sent to the advisor:             make_review.py --advisor -> labels/advisor.csv
4. Then:                                agreement.py --merge    -> labels/human_labels.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score

from common import LABELS, PRELABELS, gold_speakers
from make_review import ASK_ADVISOR, practice_name

KAPPA_TARGET = 0.6


def read_labels(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, keep_default_na=False)
    if df["stem"].duplicated().any():
        raise SystemExit(f"{path} has the same sentence twice")
    return df


def pair(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    cols = ["stem", "human_label", "human_binary", "note"]
    return a.merge(b[cols], on="stem", suffixes=("_a", "_b"), validate="one_to_one")


def kappa(a: pd.Series, b: pd.Series) -> float:
    """NaN when both people gave every item the same single label: kappa is undefined there."""
    return float(cohen_kappa_score(a, b)) if len(set(a) | set(b)) > 1 else float("nan")


def table(both: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cat, s in [("ALL", both), *both.groupby("category")]:
        usable = s[(s["human_binary_a"] != "unusable") & (s["human_binary_b"] != "unusable")]
        err = usable[(usable["human_binary_a"] == "error") & (usable["human_binary_b"] == "error")]
        k = kappa(usable["human_binary_a"], usable["human_binary_b"])
        rows.append({
            "category": cat, "n": len(s), "both_usable": len(usable),
            "agree_correct_vs_error": round((usable["human_binary_a"] == usable["human_binary_b"]).mean(), 2),
            "kappa": round(k, 2),
            "same_error_type": round((err["human_label_a"] == err["human_label_b"]).mean(), 2) if len(err) else np.nan,
            "only_one_said_unusable": int(((s["human_binary_a"] == "unusable") != (s["human_binary_b"] == "unusable")).sum()),
            "meets_target": "n/a" if np.isnan(k) else "yes" if k >= KAPPA_TARGET else "NO",
        })
    return pd.DataFrame(rows)


def disagreements(both: pd.DataFrame) -> pd.DataFrame:
    """Only correct/error/unusable has to be settled. The error type is for information."""
    return both[both["human_binary_a"] != both["human_binary_b"]]


def for_advisor(adjudicated: pd.DataFrame) -> set[str]:
    return set(adjudicated.loc[adjudicated["note"].str.contains(ASK_ADVISOR, regex=False), "stem"])


def merge(both: pd.DataFrame, adjudicated: pd.DataFrame, advisor: pd.DataFrame | None = None) -> pd.DataFrame:
    """Agreed labels plus the settled ones, with the advisor's answer where A and B could not agree.
    Refuses to guess when a disagreement is still open."""
    split = set(disagreements(both)["stem"])
    open_items = split - set(adjudicated["stem"])
    if open_items:
        raise SystemExit(f"{len(open_items)} disagreements not settled yet, e.g. {sorted(open_items)[:3]}")
    advisor = advisor if advisor is not None else adjudicated.iloc[:0]
    waiting = (for_advisor(adjudicated) & split) - set(advisor["stem"])
    if waiting:
        raise SystemExit(f"{len(waiting)} sentences are waiting for the advisor, e.g. {sorted(waiting)[:3]}")
    keep = ["stem", "speaker", "prompt_id", "category", "target_word"]
    agreed = both[~both["stem"].isin(split)].copy()
    differs = agreed["human_label_a"] != agreed["human_label_b"]
    agreed.loc[differs, "human_label_a"] = "wrong_types_differ"
    agreed = agreed.rename(
        columns={"human_label_a": "human_label", "human_binary_a": "human_binary"})
    agreed = agreed[[*keep, "human_label", "human_binary"]].assign(source="both")
    decided = advisor[advisor["stem"].isin(split)]
    decided = decided[[*keep, "human_label", "human_binary"]].assign(source="advisor")
    settled = adjudicated[adjudicated["stem"].isin(split - set(decided["stem"]))]
    settled = settled[[*keep, "human_label", "human_binary"]].assign(source="adjudicated")
    return pd.concat([agreed, settled, decided]).sort_values("stem").reset_index(drop=True)


def settling_summary(both: pd.DataFrame, adjudicated: pd.DataFrame) -> str:
    """How the differences were settled, per category, and the notes written while settling: the
    material for the next version of the guideline. Labels are counted, never listed."""
    split = disagreements(both).merge(adjudicated[["stem", "human_binary", "note"]], on="stem")
    rows = []
    for cat, s in [("ALL", split), *split.groupby("category")]:
        rows.append({"category": cat, "settled": len(s),
                     "same_as_A": int((s["human_binary"] == s["human_binary_a"]).sum()),
                     "same_as_B": int((s["human_binary"] == s["human_binary_b"]).sum()),
                     "neither": int(((s["human_binary"] != s["human_binary_a"]) & (s["human_binary"] != s["human_binary_b"])).sum()),
                     "sent_to_advisor": int(s["note"].str.contains(ASK_ADVISOR, regex=False).sum())})
    lines = ["# Settling the differences (main round)", "",
             f"{len(split)} sentences where A and B differed on correct vs error, listened to together.", "",
             pd.DataFrame(rows).to_markdown(index=False), "", "## Notes written while settling", "",
             "Rules that apply to more than one word go into the next version of docs/annotation_guideline.md.", ""]
    marks = f"{ASK_ADVISOR}|[another sound wrong]".replace("[", r"\[").replace("]", r"\]")
    notes = split.assign(note=split["note"].str.replace(marks, "", regex=True).str.strip())
    if (notes["note"] == "").all():
        lines.append("No notes were written.")
    for cat, s in notes[notes["note"] != ""].groupby("category"):
        lines += [f"### {cat.replace('_', ' ')}", ""] + [f"- {w}: {n}" for w, n in zip(s["target_word"], s["note"])] + [""]
    return "\n".join(lines)


def check_complete(both: pd.DataFrame, expected: set[str]) -> None:
    missing, extra = expected - set(both["stem"]), set(both["stem"]) - expected
    if missing:
        raise SystemExit(f"{len(missing)} test sentences lack a label from one or both people, e.g. {sorted(missing)[:3]}")
    if extra:
        raise SystemExit(f"{len(extra)} labels are not test sentences, e.g. {sorted(extra)[:3]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--practice", type=int, nargs="?", const=1, default=0, metavar="N",
                    help="Compare practice round N; nothing to merge")
    ap.add_argument("--settled", action="store_true", help="Summarize adjudicated.csv in settling_summary.md")
    ap.add_argument("--merge", action="store_true", help="Write human_labels.csv using adjudicated.csv (and advisor.csv)")
    args = ap.parse_args()
    prefix = practice_name(args.practice) if args.practice else "human"
    both = pair(read_labels(LABELS / f"{prefix}_A.csv"), read_labels(LABELS / f"{prefix}_B.csv"))
    if not args.practice:
        pre = pd.read_csv(PRELABELS / "prelabels.csv", usecols=["stem", "speaker"])
        check_complete(both, set(pre.loc[pre["speaker"].isin(gold_speakers()), "stem"]))

    if args.settled:
        text = settling_summary(both, read_labels(LABELS / "adjudicated.csv"))
        (LABELS / "settling_summary.md").write_text(text, encoding="utf-8")
        print(text)
        return
    if args.merge:
        if args.practice:
            ap.error("the practice round is not merged")
        path, advisor_path = LABELS / "adjudicated.csv", LABELS / "advisor.csv"
        adjudicated = read_labels(path) if path.exists() else both.iloc[:0][["stem", "note"]]
        out = merge(both, adjudicated, read_labels(advisor_path) if advisor_path.exists() else None)
        out.to_csv(LABELS / "human_labels.csv", index=False)
        print(f"Wrote {LABELS / 'human_labels.csv'}: {len(out)} labels, {(out['source'] == 'adjudicated').sum()} settled together, "
              f"{(out['source'] == 'advisor').sum()} by the advisor")
        return

    split = disagreements(both)
    split.to_csv(LABELS / f"{prefix}_disagreements.csv", index=False)
    text = "\n".join([
        f"# Annotator agreement ({prefix} round)", "",
        f"{len(both)} sentences labeled by both people, before adjudication. Target: kappa of at least "
        f"{KAPPA_TARGET} in every category. Kappa covers correct vs error on sentences both found usable.", "",
        table(both).to_markdown(index=False), "", f"{len(split)} sentences to settle.", ""])
    (LABELS / f"{prefix}_agreement.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
