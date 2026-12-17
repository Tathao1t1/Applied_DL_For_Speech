"""Step 15: one person labels the training speakers, in batches, with the agreed guideline.

    python annotate_more.py             show where things stand and do the next step
    python annotate_more.py --size 3    speakers per batch, only when the plan is first made (default 4)

Two people agreed well in round 2 (kappa 0.72), so one person per sentence is enough now. The
training speakers are put in a fixed random order once (labels/single_plan.csv) and labeled a batch
at a time. Each batch also hides 20 already-settled test sentences (4 per sound), different in every
batch. They are never used for training: they only show whether one person's answers still match the
settled answers (labels/single_check.md). The page is the same blind page as before: no tool output.

Writes bundles/single_<n>/ (and a zip to hand over), and after each finished batch
labels/single_<n>.csv, labels/single_labels.csv (training sentences only) and labels/single_check.md.
It never prints anyone's labels.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess

import pandas as pd
from sklearn.metrics import cohen_kappa_score

from annotate import collect
from common import LABELS, PRELABELS, VARIANTS_JSON, gold_speakers
from make_review import BUNDLES, SEED, blind_items, write_bundle

ANNOTATOR = "S"
CHECKS_PER_CATEGORY = 4
PLAN = LABELS / "single_plan.csv"
KAPPA_TARGET = 0.6


def make_plan(prelabels: pd.DataFrame, size: int) -> pd.DataFrame:
    """Training speakers in a fixed random order, cut into batches. Made once, never changed."""
    speakers = sorted(set(prelabels["speaker"]) - set(gold_speakers()))
    random.Random(f"{SEED}-single").shuffle(speakers)
    return pd.DataFrame({"speaker": speakers, "batch": [i // size + 1 for i in range(len(speakers))]})


def check_items(settled: pd.DataFrame, batch: int) -> pd.DataFrame:
    """4 settled test sentences per sound for this batch, none repeated from an earlier batch."""
    pool = settled[settled["human_binary"] != "unusable"].sort_values("stem")
    picks = []
    for _, s in pool.groupby("category"):
        order = s.sample(frac=1, random_state=SEED)
        picks.append(order.iloc[(batch - 1) * CHECKS_PER_CATEGORY: batch * CHECKS_PER_CATEGORY])
    return pd.concat(picks)


def batch_sentences(prelabels: pd.DataFrame, plan: pd.DataFrame, settled: pd.DataFrame, batch: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    speakers = set(plan.loc[plan["batch"] == batch, "speaker"])
    train = prelabels[prelabels["speaker"].isin(speakers)]
    checks = prelabels[prelabels["stem"].isin(check_items(settled, batch)["stem"])]
    return train, checks


def build(batch: int, train: pd.DataFrame, checks: pd.DataFrame) -> None:
    name = f"single_{batch}"
    if not (BUNDLES / name / "index.html").exists():
        variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
        items = blind_items(pd.concat([train, checks]), variants, f"{SEED}-{name}")
        write_bundle(name, "single", f"Batch {batch}: one person", ANNOTATOR, f"{name}.csv", items)
    archive = BUNDLES / f"{name}.zip"
    if not archive.exists():
        subprocess.run(["zip", "-qr", str(archive), name], cwd=BUNDLES, check=True)
    print(f"  on this computer: open {BUNDLES / name / 'index.html'} in Chrome")
    print(f"  someone else: give them {archive} (AirDrop or USB, not email); they unzip it and open index.html")


def check_report(settled: pd.DataFrame, batches: list[int]) -> str:
    truth = settled.set_index("stem")["human_binary"]
    rows, pooled = [], []
    for b in batches:
        got = pd.read_csv(LABELS / f"single_{b}.csv", keep_default_na=False)
        got = got[got["stem"].isin(truth.index)]
        got = got[(got["human_binary"] != "unusable") & (truth[got["stem"]].values != "unusable")]
        pooled.append(got)
        rows.append(row(f"batch {b}", got, truth))
    if len(batches) > 1:
        rows.append(row("all batches", pd.concat(pooled), truth))
    return "\n".join([
        "# One-person labeling: hidden check sentences", "",
        f"Each batch hides {CHECKS_PER_CATEGORY * 5} settled test sentences. This compares the answers given there",
        f"with the settled answers. 20 sentences are few, so judge the trend; a kappa under {KAPPA_TARGET}",
        "in the pooled row means: reread the guideline, or listen to the main-round differences again.", "",
        pd.DataFrame(rows).to_markdown(index=False), ""])


def row(name: str, got: pd.DataFrame, truth: pd.Series) -> dict:
    ref = truth[got["stem"]].values
    same = (got["human_binary"].values == ref).mean() if len(got) else float("nan")
    kappa = cohen_kappa_score(got["human_binary"], ref) if len(set(ref)) > 1 else float("nan")
    return {"batches": name, "check_sentences": len(got), "agreement": round(same, 2), "kappa": round(kappa, 2)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=4, help="Speakers per batch, only when the plan is first made")
    args = ap.parse_args()
    prelabels = pd.read_csv(PRELABELS / "prelabels.csv", keep_default_na=False)
    settled = pd.read_csv(LABELS / "human_labels.csv", keep_default_na=False)
    if not PLAN.exists():
        make_plan(prelabels, args.size).to_csv(PLAN, index=False)
        print(f"Made the batch plan: {PLAN}")
    plan = pd.read_csv(PLAN)
    done, train_rows = [], []
    for batch in sorted(plan["batch"].unique()):
        train, checks = batch_sentences(prelabels, plan, settled, batch)
        expected = set(train["stem"]) | set(checks["stem"])
        print(f"\nBatch {batch}: {train['speaker'].nunique()} students, {len(expected)} sentences "
              f"(about {round(len(expected) * 20 / 3600, 1)} h)")
        if not collect(f"single_{batch}", ANNOTATOR, expected):
            build(batch, train, checks)
            break
        done.append(batch)
        got = pd.read_csv(LABELS / f"single_{batch}.csv", keep_default_na=False)
        train_rows.append(got[got["stem"].isin(train["stem"])].assign(batch=batch))
    if not done:
        return
    pd.concat(train_rows).to_csv(LABELS / "single_labels.csv", index=False)
    (LABELS / "single_check.md").write_text(check_report(settled, done), encoding="utf-8")
    labeled = sum(len(t) for t in train_rows)
    print(f"\n{len(done)} of {plan['batch'].nunique()} batches finished: {labeled} training sentences in "
          f"{LABELS / 'single_labels.csv'}")
    print(f"  check sentences: {LABELS / 'single_check.md'}")


if __name__ == "__main__":
    main()
