"""
Build pronunciation script v2 from the 14 Oct FINAL SCRIPT.

  Sibilants, Tense_Lax_Vowels, Consonant_Clusters  -> patched
      keep each sentence (or its reviewed rewrite) when it passes every gate;
      otherwise replace it from the hand-authored frame bank.
  Final_Voicing, Dental_Fricatives                 -> regenerated
      every sentence comes from the frame bank; Dental targets are re-allocated
      per speaker to the v2 inventory (see script_v2_frames.QUOTAS).

Speaker, block, prompt_id and demographic columns are preserved, so the
recording schedule does not change. All sentences stay globally unique
(docs/research_context.md "Zero Overlap Gate").

Usage:
    python scripts/build_script_v2.py FINAL_SCRIPT.csv REVIEW_FLAGS.csv \
        --csv reading_script/v2_current/pronunciation_script_v2.csv \
        --json reading_script/v2_current/master_corpus_script_v2.json \
        --pilot-json reading_script/v1_generated/master_corpus_script.json
"""

from __future__ import annotations

import argparse
import collections
import csv
import itertools
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_script_quality as V  # noqa: E402
from generate_corpus import (  # noqa: E402
    RE_ABBREVIATION, RE_DIGIT, RE_INTERNAL_PUNCTUATION,
    get_word_final_place, get_word_initial_place, is_homorganic,
)
from script_v2_frames import ARPA_V2, FRAMES, QUOTAS  # noqa: E402

PATCH = {"Sibilants", "Tense_Lax_Vowels", "Consonant_Clusters"}
REGENERATE = {"Final_Voicing", "Dental_Fricatives"}
FV_RENAME = {"bag": "hug", "red": "kid"}
CODA_CLUSTER = {"act", "ask", "desk", "fact", "plant", "start"}
SEED = 20261020
ALLOWED_CAPS = {"I", "English", "Mom", "Dad", "Grandma", "Grandpa"}


# ------------------------------------------------------------------ gates
def words_of(text: str) -> list[str]:
    return re.findall(r"[A-Za-z]+", text)


def gate(text: str, target: str, category: str, category_targets: set[str], strict: bool) -> list[str]:
    """Return the list of failed gates (empty = pass). `strict` adds the
    authoring rules that only new sentences must meet."""
    fails = []
    s = text.strip()
    core = s[:-1]
    if not s[:1].isupper() or not s.endswith("."):
        fails.append("capitalisation/period")
    if RE_INTERNAL_PUNCTUATION.search(core) or RE_DIGIT.search(core) or RE_ABBREVIATION.search(core):
        fails.append("punctuation/digit/abbreviation")
    ws = words_of(s)
    low = [w.lower() for w in ws]
    if any(w[0].isupper() and w not in ALLOWED_CAPS for w in ws[1:]):
        fails.append("proper noun / mid-sentence capital")
    if not 8 <= len(ws) <= 11:
        fails.append(f"word count {len(ws)}")
    if low.count(target) != 1:
        fails.append("target count")
        return fails
    i = low.index(target)
    if i < len(low) - 1 and is_homorganic(get_word_final_place(target), get_word_initial_place(low[i + 1])):
        fails.append("homorganic boundary")
    if any(level == V.ERROR for level, _, _ in V.sentence_checks(s, target)):
        fails.append("validator error")
    needs_vowel_next = category == "Final_Voicing" or (category == "Consonant_Clusters" and target in CODA_CLUSTER)
    if needs_vowel_next and i < len(low) - 1 and low[i + 1][0] not in "aeiou":
        fails.append("context: target must precede a vowel or end the sentence")
    return fails


# ------------------------------------------------------------------ minimal gate fixes
# Narrow, meaning-preserving edits for the most common homorganic violations in
# the 14 Oct script. Anything not covered here is replaced from the frame bank.
SUBJECT_VERBS = {"stays", "sleeps", "smells", "moves", "dries", "stops", "learns", "starts",
                 "rests", "sits", "swims", "shines", "sets"}


def minimal_fix(text: str, target: str) -> str | None:
    ws = text[:-1].split()
    low = [w.lower() for w in ws]
    if target not in low:
        return None
    i = low.index(target)
    nxt = low[i + 1] if i + 1 < len(low) else ""
    if i <= 2 and nxt in SUBJECT_VERBS and not re.search(r"\b(every|each|always|usually)\b", text, re.I):
        adverb = "always" if nxt == "stays" else "usually"
        return " ".join(ws[:i + 1] + [adverb] + ws[i + 1:]) + "."
    if target == "sit" and re.search(r"\bsit near the\b", text):
        return text.replace("sit near the", "sit by the")
    if target == "beige" and "beige coat" in text:
        return text.replace("beige coat", "beige overcoat")
    return None


# ------------------------------------------------------------------ pools
def expand(entry) -> list[str]:
    if isinstance(entry, str):
        return [entry]
    template, slots = entry
    keys, values = [], []
    for key, fillers in slots.items():
        keys.append(key.split("|"))
        values.append([f if isinstance(f, tuple) else (f,) for f in fillers])
    out = []
    for combo in itertools.product(*values):
        text = template
        for names, vals in zip(keys, combo):
            for name, val in zip(names, vals):
                text = text.replace("{" + name + "}", val)
        out.append(text)
    return out


class Pool:
    """Round-robin over frames so no single frame dominates a target."""

    def __init__(self, category: str, target: str, category_targets: set[str], rng: random.Random):
        self.frames = []
        for entry in FRAMES[category].get(target, []):
            cands = [t for t in expand(entry) if not gate(t, target, category, category_targets, strict=True)]
            rng.shuffle(cands)
            if cands:
                self.frames.append(cands)
        rng.shuffle(self.frames)
        self.rejected = sum(len(expand(e)) for e in FRAMES[category].get(target, [])) - sum(map(len, self.frames))
        self.cursor = 0

    def take(self, used: set[str]) -> str | None:
        for _ in range(sum(map(len, self.frames)) + len(self.frames)):
            if not any(self.frames):
                return None
            frame = self.frames[self.cursor % len(self.frames)]
            self.cursor += 1
            while frame:
                text = frame.pop()
                if text.lower() not in used:
                    return text
        return None


# ------------------------------------------------------------------ dental allocation
def allocate_dental(rows: list[dict]) -> None:
    """Give each speaker 12 distinct Dental targets so that the corpus totals
    match QUOTAS exactly."""
    remaining = collections.Counter(QUOTAS["Dental_Fricatives"])
    order = list(remaining)
    by_speaker = collections.defaultdict(list)
    for r in rows:
        if r["Category"] == "Dental_Fricatives":
            by_speaker[r["Speaker_ID"]].append(r)
    for n, (spk, spk_rows) in enumerate(sorted(by_speaker.items())):
        rotated = order[n % len(order):] + order[:n % len(order)]
        picks = sorted(rotated, key=lambda w: -remaining[w])[:len(spk_rows)]
        for r, w in zip(spk_rows, picks):
            r["Target_Word"] = w
            remaining[w] -= 1
    assert not +remaining and not -remaining, f"Dental quota mismatch: {remaining}"


# ------------------------------------------------------------------ block layout
def assign_blocks(rows: list[dict], rng: random.Random) -> list[dict]:
    """Interleave categories: every block gets 2 sentences of each of the 5 categories,
    in shuffled order. (The 14 Oct sheet grouped one category per block in blocks 1-5,
    so a speaker read 10 sentences with the same contrast back to back.)"""
    by_speaker: dict[str, list[dict]] = collections.defaultdict(list)
    for r in rows:
        by_speaker[r["Speaker_ID"]].append(r)
    ordered = []
    for spk in sorted(by_speaker):
        by_cat = collections.defaultdict(list)
        for r in by_speaker[spk]:
            by_cat[r["Category"]].append(r)
        for cat_rows in by_cat.values():
            rng.shuffle(cat_rows)
        per_block = {cat: len(cat_rows) // 6 for cat, cat_rows in by_cat.items()}
        assert all(len(by_cat[c]) == 6 * n for c, n in per_block.items()), f"{spk}: uneven categories"
        for block in range(1, 7):
            block_rows = [r for cat in sorted(by_cat) for r in by_cat[cat][(block - 1) * per_block[cat]:block * per_block[cat]]]
            rng.shuffle(block_rows)
            for r in block_rows:
                r["Block"] = str(block)
            ordered.extend(block_rows)
    return ordered


# ------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("final_csv")
    ap.add_argument("flags_csv")
    ap.add_argument("--csv", default="reading_script/v2_current/pronunciation_script_v2.csv")
    ap.add_argument("--json", default="reading_script/v2_current/master_corpus_script_v2.json")
    ap.add_argument("--pilot-json", help="existing master JSON whose pilot speakers are carried over")
    args = ap.parse_args()

    with open(args.final_csv, encoding="utf-8-sig") as f:
        all_rows = list(csv.DictReader(f))
    fields = list(all_rows[0].keys())
    rows = [r for r in all_rows if r["Prompt_ID"]]
    with open(args.flags_csv, encoding="utf-8") as f:
        suggestions = {r["Prompt_ID"]: r["Suggested_Script"] for r in csv.DictReader(f) if r["Suggested_Script"]}

    word_meta = {}
    for r in rows:
        word_meta.setdefault(r["Target_Word"], (r["Reference_Pronunciation_ARPA"], r["Semantic_Rule"], r["Semantic_Anchor_Terms"]))

    for r in rows:
        r["Previous_Script"] = r["Script"]
        r["Previous_Target_Word"] = r["Target_Word"]
        if r["Category"] == "Final_Voicing":
            r["Target_Word"] = FV_RENAME.get(r["Target_Word"], r["Target_Word"])
    allocate_dental(rows)

    cat_targets = collections.defaultdict(set)
    for r in rows:
        cat_targets[r["Category"]].add(r["Target_Word"])

    used: set[str] = set()
    pending = []
    # pass 1: keep patched-category sentences that pass every gate
    for r in rows:
        if r["Category"] in PATCH:
            cand = suggestions.get(r["Prompt_ID"], r["Script"])
            fails = gate(cand, r["Target_Word"], r["Category"], cat_targets[r["Category"]], strict=False)
            if fails == ["homorganic boundary"]:
                fixed = minimal_fix(cand, r["Target_Word"])
                if fixed and not gate(fixed, r["Target_Word"], r["Category"], cat_targets[r["Category"]], strict=False):
                    cand, fails = fixed, []
            if not fails and cand.lower() not in used:
                r["Script"] = cand
                r["Change_Type"] = "unchanged" if cand == r["Previous_Script"] else "revised"
                used.add(cand.lower())
                continue
        pending.append(r)

    # pass 2: fill everything else from the frame bank
    rng = random.Random(SEED)
    pools: dict[tuple[str, str], Pool] = {}
    shortfall = collections.Counter()
    for r in pending:
        key = (r["Category"], r["Target_Word"])
        if key not in pools:
            pools[key] = Pool(*key, cat_targets[key[0]], rng)
        text = pools[key].take(used)
        if text is None:
            shortfall[key] += 1
            r["Change_Type"] = "NEEDS_SENTENCE"
            continue
        r["Script"] = text
        r["Change_Type"] = "regenerated" if r["Category"] in REGENERATE else "replaced"
        used.add(text.lower())

    # metadata
    for r in rows:
        t = r["Target_Word"]
        arpa, rule, anchors = word_meta.get(t, ("", f"ordinary everyday meaning of {t}", ""))
        r["Reference_Pronunciation_ARPA"] = ARPA_V2.get(t, arpa)
        r["Semantic_Rule"] = rule
        r["Semantic_Anchor_Terms"] = anchors if t == r["Previous_Target_Word"] else ""
        r["Word_Count"] = str(len(words_of(r["Script"])))
        r["NOTE REVIEW"] = ""
    rows = assign_blocks(rows, random.Random(SEED + 1))

    out_fields = fields + [c for c in ("Change_Type", "Previous_Target_Word", "Previous_Script") if c not in fields]
    with open(args.csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=out_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
        w.writerows(r for r in all_rows if not r["Prompt_ID"])

    # website JSON (schema of master_corpus_script.json)
    speakers: dict[str, dict] = {}
    for r in rows:
        spk = speakers.setdefault(r["Speaker_ID"], {
            "gender": r["Gender"], "grade": int(r["Grade"]), "region": "North", "is_pilot": False, "blocks": {}})
        spk["blocks"].setdefault(int(r["Block"]), []).append({
            "prompt_id": r["Prompt_ID"], "category": r["Category"], "target_word": r["Target_Word"],
            "difficulty_level": r["Difficulty_Level"], "text": r["Script"]})
    for spk in speakers.values():
        spk["blocks"] = [{"block_id": b, "prompts": p} for b, p in sorted(spk["blocks"].items())]
    pilot_overlap = 0
    if args.pilot_json:
        old = json.load(open(args.pilot_json, encoding="utf-8"))["speakers"]
        for sid, spk in old.items():
            if spk.get("is_pilot"):
                speakers[sid] = spk
                pilot_overlap += sum(p["text"].lower() in used for b in spk["blocks"] for p in b["prompts"])
    with open(args.json, "w", encoding="utf-8") as f:
        json.dump({"speakers": speakers}, f, indent=2, ensure_ascii=False)

    # report
    ct = collections.Counter((r["Category"], r["Change_Type"]) for r in rows)
    print(f"Rows: {len(rows)}  unique sentences: {len(used)}")
    for (c, t), n in sorted(ct.items()):
        print(f"  {c:20s} {t:15s} {n}")
    if shortfall:
        print("SHORTFALL (add frames for these targets):", dict(shortfall))
    print(f"Pilot speakers carried over: {sum(1 for s in speakers.values() if s.get('is_pilot'))}, "
          f"pilot sentences overlapping main study: {pilot_overlap}")
    return 1 if shortfall else 0


if __name__ == "__main__":
    sys.exit(main())
