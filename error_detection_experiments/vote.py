"""Majority vote of the three pre-labelers on correct-vs-error.

'uncertain' (phone recognizers) and 'unmatched' (MFA) are abstentions. A label needs at least
two votes and a strict majority; otherwise the row is 'no_majority' and is left out of training.
"""

from __future__ import annotations

from collections import Counter

import pandas as pd

from common import PRELABELS

ABSTAIN = {"uncertain", "unmatched", "", None}
TOOL_COLUMNS = ("mfa_label", "pm_label", "al_label")


def binary(label: str | None) -> str | None:
    if label in ABSTAIN or (isinstance(label, float)):  # NaN from CSV
        return None
    return "correct" if label == "correct" else "error"


def majority(labels: list[str | None]) -> tuple[str, str, str]:
    """Returns (vote_label, vote_strength, vote_error_type)."""
    votes = [b for b in map(binary, labels) if b is not None]
    counts = Counter(votes)
    if len(votes) < 2:  # too many abstentions: "1 vote" or "0 votes"
        return "no_majority", f"{len(votes)} vote{'' if len(votes) == 1 else 's'}", ""
    if counts["correct"] == counts["error"]:
        return "no_majority", "1-1", ""
    winner = "correct" if counts["correct"] > counts["error"] else "error"
    strength = f"{counts[winner]}-{len(votes) - counts[winner]}"
    error_type = ""
    if winner == "error":
        types = Counter(lab for lab in labels if binary(lab) == "error")
        top = types.most_common()
        # A tie between different error types is reported as 'mixed'.
        error_type = top[0][0] if len(top) == 1 or top[0][1] > top[1][1] else "mixed"
    return winner, strength, error_type


def add_votes(df: pd.DataFrame) -> pd.DataFrame:
    out = df.apply(lambda r: majority([r[c] for c in TOOL_COLUMNS]), axis=1, result_type="expand")
    df[["vote_label", "vote_strength", "vote_error_type"]] = out
    return df


def main() -> None:
    path = PRELABELS / "prelabels.csv"
    df = add_votes(pd.read_csv(path, keep_default_na=False))
    df.to_csv(path, index=False)
    print(df["vote_strength"].value_counts().to_string())
    print()
    print(pd.crosstab(df["category"], df["vote_label"], margins=True).to_string())
    split_rate = (df["vote_label"] == "no_majority").mean()
    print(f"\nno_majority: {split_rate:.0%}" + ("  <-- above 30%, training set shrinks a lot" if split_rate > 0.3 else ""))


if __name__ == "__main__":
    main()
