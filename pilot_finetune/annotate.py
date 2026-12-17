"""Run the human labeling, one command for every stage:

    python annotate.py                     show where things stand and do the next step
    python annotate.py --another-practice  add a practice round with 40 new sentences
    python annotate.py --start-main        open the main round, once the advisor has approved the guideline

It builds each person's folder (plus a zip for person B), picks up finished answers from labels/,
Downloads, the repo folder or the page folders, measures agreement, and builds the pages for comparing answers. Run it again whenever
someone finishes. It never prints anyone's labels.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import pandas as pd

from agreement import for_advisor
from common import LABELS, PRELABELS, REPO, WORK, gold_speakers
from make_review import BUNDLES, practice_name, practice_sample

HERE = Path(__file__).resolve().parent
DOWNLOADS = Path.home() / "Downloads"


def run(script: str, *args: str) -> None:
    subprocess.run([sys.executable, str(HERE / script), *args], check=True, stdout=subprocess.DEVNULL)


def best_export(name: str, annotator: str, expected: set[str], folders: list[Path]) -> tuple[int, Path | None]:
    """The file with the most of the expected sentences; the newest one wins a tie. Browsers rename
    repeated downloads to "human_A (1).csv", so match on the start of the name."""
    best: tuple[int, float, Path | None] = (0, 0.0, None)
    for path in (p for folder in folders for p in folder.glob(f"{name}*.csv")):
        if path.stem != name and not path.stem.startswith(f"{name} ("):
            continue
        try:
            df = pd.read_csv(path, keep_default_na=False)
            ok = set(df["annotator"]) == {annotator} and df["stem"].is_unique and set(df["stem"]) <= expected
        except (KeyError, ValueError, pd.errors.ParserError):
            ok = False
        if not ok:
            print(f"  ignored {path}: not a {name} file from this corpus")
            continue
        best = max(best, (len(df), path.stat().st_mtime, path), key=lambda b: b[:2])
    return best[0], best[2]


def collect(name: str, annotator: str, expected: set[str], folders: list[Path] | None = None) -> bool:
    """Copy a finished file into labels/. A finished file there is never replaced: agreement must be
    measured on the answers people gave before they talked."""
    target = LABELS / f"{name}.csv"
    if target.exists() and best_export(name, annotator, expected, [LABELS])[0] == len(expected):
        return True
    # Chrome sometimes saves next to the page it came from, so look in the page folders too.
    pages = sorted(p for p in BUNDLES.glob("*") if p.is_dir()) if BUNDLES.exists() else []
    n, path = best_export(name, annotator, expected, folders or [LABELS, DOWNLOADS, REPO, *pages])
    if path is None or n < len(expected):
        print(f"  waiting for {name}.csv ({n} of {len(expected)} sentences found)")
        return False
    data = path.read_bytes()
    LABELS.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if path.parent == REPO:  # labels don't belong in the repository
        path.unlink()
    print(f"  got {name}.csv from {path.parent}")
    return True


def build_round(kind: str, *flags: str) -> None:
    for who in ("A", "B"):
        if not (BUNDLES / f"{kind}_{who}" / "index.html").exists():
            run("make_review.py", "--blind", "--annotator", who, *flags)
    archive = BUNDLES / f"{kind}_B.zip"
    if not archive.exists():
        subprocess.run(["zip", "-qr", str(archive), f"{kind}_B"], cwd=BUNDLES, check=True)
    print(f"  person A: open {BUNDLES / f'{kind}_A' / 'index.html'}")
    print(f"  person B: unzip {archive} and open index.html")


def practice_round(df: pd.DataFrame, number: int) -> bool:
    """Build, collect and compare one practice round. True when both people are finished."""
    kind, expected = practice_name(number), set(practice_sample(df, number)["stem"])
    print(f"\n1. Practice round {number} ({len(expected)} sentences, A and B separately)")
    build_round(kind, "--practice", str(number))
    if not all([collect(f"{kind}_{who}", who, expected) for who in "AB"]):
        return False
    print(f"\n2. Compare the answers from practice round {number}")
    if not (LABELS / f"{kind}_agreement.md").exists():
        run("agreement.py", "--practice", str(number))
    print(f"  agreement: {LABELS / f'{kind}_agreement.md'}")
    page = BUNDLES / kind.replace("practice", "discuss") / "index.html"
    if len(pd.read_csv(LABELS / f"{kind}_disagreements.csv")):
        if not page.exists():
            run("make_review.py", "--discuss", str(number))
        print(f"  differences to talk about: {page}")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--another-practice", action="store_true", help="Add a practice round with new sentences")
    ap.add_argument("--start-main", action="store_true", help="The advisor approved the guideline: open the main round")
    args = ap.parse_args()
    print(f"Work folder: {WORK}")
    if not (PRELABELS / "prelabels.csv").exists():
        raise SystemExit("prelabels/prelabels.csv is missing. Run steps 0-4 in README.md first.")
    df = pd.read_csv(PRELABELS / "prelabels.csv", keep_default_na=False)
    test = set(df.loc[df["speaker"].isin(gold_speakers()), "stem"])

    number = 1
    while True:
        if not practice_round(df, number):
            return print("\nNEXT: both label the practice sentences, then run this again.")
        if not (BUNDLES / f"{practice_name(number + 1)}_A").exists():
            if not args.another_practice:
                break
            args.another_practice = False
        number += 1
    if not args.start_main and not (BUNDLES / "human_A").exists():
        return print("\nNEXT: talk through the differences and update docs/annotation_guideline.md. If agreement is "
                     "below target, run: annotate.py --another-practice\nWhen the advisor has approved the guideline, "
                     "run: annotate.py --start-main")

    print(f"\n3. Main round ({len(test)} sentences, A and B separately)")
    build_round("human")
    if not all([collect(f"human_{who}", who, test) for who in "AB"]):
        return print("\nNEXT: both label the test sentences without discussing them, then run this again.")

    print("\n4. Agreement and settling differences")
    if not (LABELS / "human_agreement.md").exists():
        run("agreement.py")
    print(f"  agreement: {LABELS / 'human_agreement.md'}")
    split = set(pd.read_csv(LABELS / "human_disagreements.csv")["stem"])
    if split:
        if not (BUNDLES / "adjudicate").exists():
            run("make_review.py", "--adjudicate")
        print(f"  {len(split)} differences to settle together: {BUNDLES / 'adjudicate' / 'index.html'}")
        if not collect("adjudicated", "adjudicated", split):
            return print("\nNEXT: settle the differences together, save the answers, then run this again.")
        run("agreement.py", "--settled")
        print(f"  how they were settled, and the rules you wrote down: {LABELS / 'settling_summary.md'}")
        flagged = for_advisor(pd.read_csv(LABELS / "adjudicated.csv", keep_default_na=False))
        if flagged:
            print(f"\n4b. The advisor decides {len(flagged)} sentences you could not agree on")
            archive = BUNDLES / "advisor.zip"
            if not (BUNDLES / "advisor").exists():
                run("make_review.py", "--advisor")
                archive.unlink(missing_ok=True)
            if not archive.exists():
                subprocess.run(["zip", "-qr", str(archive), "advisor"], cwd=BUNDLES, check=True)
            print(f"  advisor: unzip {archive} and open index.html")
            if not collect("advisor", "advisor", flagged):
                return print("\nNEXT: send advisor.zip to the advisor (not by email or cloud), then run this again "
                             "when advisor.csv comes back.")

    print("\n5. Final test labels")
    if not (LABELS / "human_labels.csv").exists():
        run("agreement.py", "--merge")
    print(f"  {LABELS / 'human_labels.csv'}\n\nNEXT: labeling is finished. Run extract_features.py, then train_eval.py.")


if __name__ == "__main__":
    main()
