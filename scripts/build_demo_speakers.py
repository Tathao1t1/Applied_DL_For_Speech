"""Build demo speakers for dry runs of the recording website before real participants.

Each demo speaker gets a full 60-sentence session laid out exactly like a real one
(6 blocks x 10, 2 sentences per category per block). Sentences come from the same
gated frame bank as the v2 script but never repeat any main-study or pilot sentence,
and prompt IDs use the DEMO_ prefix, so demo recordings can be filtered out of the
dataset by speaker (SPK_DEMO_*) or by prompt ID.

Usage:
    python scripts/build_demo_speakers.py \
        --merge-into recorder_website/src/data/master_corpus_script.json \
        --merge-into reading_script/v2_current/master_corpus_script_v2.json
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_script_v2 import Pool, assign_blocks, words_of  # noqa: E402
from script_v2_frames import FRAMES  # noqa: E402

# Sibilant targets the v2 frame bank has no frames for. Demo-only: added in memory, so the
# v2 build is unaffected. They still pass the same gates as every other candidate.
DEMO_FRAMES = {
    "chair": ["Please do not stand on the old wooden chair.",
              "My grandfather always sits in his favorite chair.",
              "We need one more chair for our English class.",
              "The cat is sleeping on the soft blue chair."],
    "juice": ["I drink a glass of orange juice every morning.",
              "My little sister spilled apple juice on the floor.",
              "Mom makes fresh mango juice when the weather is hot.",
              "We bought cold juice and bread for the picnic."],
    "jacket": ["Wear your warm jacket because it is cold outside.",
               "My brother lost his new jacket at the park.",
               "She hung her wet jacket on the hook by the door.",
               "This jacket has two big pockets for my phone."],
    "shoe": ["I found my missing shoe under the bed.",
             "The puppy chewed my left shoe in the garden.",
             "There is a small hole in my running shoe.",
             "He tied the lace of his shoe before the race."],
    "zoo": ["Our class visited the zoo on a sunny morning.",
            "The children saw a baby elephant at the zoo.",
            "We took many photos of the animals at the zoo.",
            "My family goes to the zoo every summer."],
}
for _target, _sentences in DEMO_FRAMES.items():
    FRAMES["Sibilants"].setdefault(_target, []).extend(_sentences)

ROOT = Path(__file__).resolve().parent.parent
V2_CSV = ROOT / "reading_script" / "v2_current" / "pronunciation_script_v2.csv"
EXISTING_JSON = [
    ROOT / "reading_script" / "v1_generated" / "master_corpus_script.json",
    ROOT / "reading_script" / "v2_current" / "master_corpus_script_v2.json",
]
OUT_DIR = ROOT / "reading_script" / "demo"
DEMO_SPEAKERS = [("SPK_DEMO_001", "F", 10), ("SPK_DEMO_002", "M", 11)]
PER_CATEGORY = 12
SEED = 20261025


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--merge-into", action="append", default=[], type=Path,
                    help="website-schema JSON to add/replace the demo speakers in (repeatable)")
    args = ap.parse_args()

    with open(V2_CSV, encoding="utf-8") as f:
        main_rows = [r for r in csv.DictReader(f) if r["Prompt_ID"]]
    fields = list(main_rows[0].keys())
    meta = {r["Target_Word"]: r for r in main_rows}
    targets = collections.defaultdict(list)
    for r in main_rows:
        if r["Target_Word"] not in targets[r["Category"]]:
            targets[r["Category"]].append(r["Target_Word"])

    used = {r["Script"].lower() for r in main_rows}
    for path in EXISTING_JSON:
        speakers = json.load(open(path, encoding="utf-8"))["speakers"]
        used |= {p["text"].lower() for sid, s in speakers.items() if not sid.startswith("SPK_DEMO_")
                 for b in s["blocks"] for p in b["prompts"]}

    rng = random.Random(SEED)
    pools: dict[tuple[str, str], Pool] = {}
    rows: list[dict] = []
    counter = 0
    for spk_index, (speaker, gender, grade) in enumerate(DEMO_SPEAKERS):
        for category in sorted(targets):
            inventory = targets[category]
            start = spk_index * PER_CATEGORY
            candidates = [inventory[(start + i) % len(inventory)] for i in range(len(inventory))]
            picked = 0
            for target in candidates * 2:
                if picked == PER_CATEGORY:
                    break
                key = (category, target)
                if key not in pools:
                    pools[key] = Pool(category, target, set(inventory), rng)
                text = pools[key].take(used)
                if text is None:
                    continue
                used.add(text.lower())
                counter += 1
                picked += 1
                src = meta[target]
                rows.append({
                    **{k: "" for k in fields},
                    "Prompt_ID": f"DEMO_{counter:04d}",
                    "Category": category,
                    "Target_Word": target,
                    "Difficulty_Level": "A1-B1",
                    "Speaker_ID": speaker,
                    "Cohort": "Demo",
                    "Gender": gender,
                    "Grade": str(grade),
                    "Word_Count": str(len(words_of(text))),
                    "Script": text,
                    "Reference_Pronunciation_ARPA": src["Reference_Pronunciation_ARPA"],
                    "Semantic_Rule": src["Semantic_Rule"],
                })
            if picked < PER_CATEGORY:
                raise SystemExit(f"{speaker}: only {picked} {category} sentences available")

    rows = assign_blocks(rows, random.Random(SEED + 1))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_DIR / "demo_speakers.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    speakers: dict[str, dict] = {}
    for r in rows:
        spk = speakers.setdefault(r["Speaker_ID"], {
            "gender": r["Gender"], "grade": int(r["Grade"]), "region": "North",
            "is_pilot": False, "is_demo": True, "blocks": {}})
        spk["blocks"].setdefault(int(r["Block"]), []).append({
            "prompt_id": r["Prompt_ID"], "category": r["Category"], "target_word": r["Target_Word"],
            "difficulty_level": r["Difficulty_Level"], "text": r["Script"]})
    for spk in speakers.values():
        spk["blocks"] = [{"block_id": b, "prompts": p} for b, p in sorted(spk["blocks"].items())]
    with open(OUT_DIR / "demo_speakers.json", "w", encoding="utf-8") as f:
        json.dump({"speakers": speakers}, f, indent=2, ensure_ascii=False)

    for path in args.merge_into:
        corpus = json.load(open(path, encoding="utf-8"))
        corpus["speakers"] = {k: v for k, v in corpus["speakers"].items() if not k.startswith("SPK_DEMO_")}
        corpus["speakers"].update(speakers)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(corpus, f, indent=2, ensure_ascii=False)
        print(f"Merged {len(speakers)} demo speakers into {path}")

    print(f"Wrote {len(rows)} demo sentences for {', '.join(speakers)} to {OUT_DIR.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
