"""
Quality gate for generated pronunciation scripts.

Run on any script CSV (same columns as the FINAL SCRIPT export) before
recording. Every rule maps to a defect class found in the 14 Oct review:

  FORMAT     capitalisation, punctuation, word count, target present once
  GRAMMAR    determiner/number agreement, invented -ing verbs, generic "You",
             repeated location phrases, pronoun switches across clauses
  MEANING    implausible object/location pairs, wrong cause-effect frames,
             known non-idiomatic collocations, factual/safety errors
  PHONETIC   category-aware context gates (see PHONETIC_RULES below) and
             reference-pronunciation checks against an approved lexicon
  BALANCE    template saturation, target position, gender-role skew

Usage:
    python scripts/validate_script_quality.py INPUT.csv [--out issues.csv]

Exit code is 1 if any ERROR-level issue is found, so the script can gate a
generation pipeline.
"""

from __future__ import annotations

import argparse
import collections
import csv
import re
import sys

ERROR, WARN = "ERROR", "WARN"

# ==============================================================================
# LEXICAL RESOURCES
# ==============================================================================

# Nouns that are unique, unownable or never take "my/this/that" in this register.
UNIQUE_NOUNS = {"sun", "sea", "sky", "fresh air", "air", "weather", "wind", "rain"}  # no my/this/that
UNOWNABLE_NOUNS = UNIQUE_NOUNS | {"zoo", "zebra", "train", "price"}                  # no "my"
# Body parts that only take a possessive, never a bare demonstrative.
BODY_PARTS = {"head", "nose", "leg", "eyes", "skin"}
# Kinship nouns that sound wrong with this/that.
KINSHIP = {"mother", "father", "aunt", "uncle", "sister", "brother", "friend"}

NOUNS_FOR_ING_CHECK = {
    "class", "lunch", "dinner", "breakfast", "school", "lesson", "kitchen",
    "garden", "table", "room", "house", "farm", "field", "shop",
}

PLURAL_ONLY_HEADS = {"shoes", "socks", "clothes", "cups", "plates", "books", "bags", "apples"}

# Objects (food/tableware) that should never rest on the floor or a desk,
# and furniture that cannot be "above the counter".
FOOD_TABLEWARE = r"(plates?|cups?|bowls?|bread|apples?|fruit|soup|food|mug)"
IMPLAUSIBLE_PATTERNS = [
    (FOOD_TABLEWARE + r"\b[^.]*\bon the (floor|desk)\b", "Food or tableware placed on the floor/desk."),
    (r"\bon the (floor|table|desk) above the\b", "Contradictory location: surface 'above' another surface."),
    (r"\b(beside|near) the (\w+) (near|beside) the \2\b", "Repeated location phrase."),
    (r"\boutside in the (house|room|kitchen)\b", "'outside' contradicts indoor location."),
    (r"\brain begins in the (house|room|kitchen)\b", "Rain cannot begin indoors."),
    (r"\buntil it becomes (warm|ready)\b", "Clothes hang until dry, not warm/ready."),
    (r"\bvegetables become (warm|hot)\b", "Soup is ready when vegetables are soft/tender."),
    (r"\blight turns (red|bright)\b", "Factual/safety error: cross when the light turns green."),
    (r"\bsun rise[s]? [^.]*\b(evening|night)\b", "The sun does not rise in the evening."),
    (r"\beyes (at night)\b", "No sun at night."),
    (r"\bwash my head\b", "Idiom: 'wash my hair'."),
    (r"\bwashes the skin on\b", "Idiom: 'washes her hands'."),
    (r"\b(yard|house|room) pool\b", "Non-existent compound noun."),
    (r"\bsets the (cups|plates|bowls|room)\b", "Idiom: 'sets the table' / 'sets out the X'."),
    (r"\bchange the clean\b", "Idiom: 'put on clean sheets'."),
    (r"\bnoise becomes quiet\b", "Noise stops/fades; it does not 'become quiet'."),
    (r"\bsit for (reading|class|work|dinner)\b", "Non-idiomatic: 'sit and read', 'sit in class'."),
    (r"\bhot heat\b|\blight and sunlight\b|\bheavy rain in the storm\b", "Tautology."),
    (r"\bthe weather becomes dark\b", "Weather does not 'become dark'; use 'it gets dark'."),
    (r"\bsky becomes quiet\b|\bsky is open\b", "Non-idiomatic sky description."),
    (r"\bfits the child when the weather\b", "Garment fit does not depend on weather."),
    (r"\bthank the (aunt|uncle|neighbor|parent|friend)\b", "Use a possessive: 'my aunt', 'our friend'."),
    (r"\bthank the driver for the (meal|gift)\b", "Thanking for something the person did not provide."),
    (r"\bboat stays near the sea\b", "A boat is on the sea; use 'near the shore'."),
    (r"\b(water|milk) begins to warm up\b", "Egg/food is not ready when water merely warms."),
    (r"\bCold soup tastes better after we warm it\b", "Self-contradiction."),
    (r"\bpour milk over cereal before the school day ends\b", "Time contradiction."),
]

# Approved reference pronunciations (CMUdict-based, POS-aware). The value is a
# list of ALL acceptable variants; MFA/GOP scoring should accept any of them.
APPROVED_ARPA = {
    "live": ["L IH1 V"],                      # verb ("we live near"); L AY1 V is the adjective
    "thirty": ["TH ER1 T IY0", "TH ER1 D IY0"],
    "garage": ["G ER0 AA1 ZH", "G ER0 AA1 JH"],
    "massage": ["M AH0 S AA1 ZH", "M AH0 S AA1 JH"],
    "beige": ["B EY1 ZH"],
    "their": ["DH EH1 R"],
    "there": ["DH EH1 R"],
    "eyes": ["AY1 Z"],
}

# ==============================================================================
# PHONETIC CONTEXT RULES (category-aware)
# ==============================================================================

VOICELESS_ONSET = re.compile(r"^(p|t|k|f|s|sh|ch|c(?!e|i)|h)", re.I)
FINAL_CLUSTER_TARGETS = {"act", "fact", "ask", "desk", "plant", "start", "milk", "cold", "old"}
DH_FUNCTION_WORDS = {"they", "that", "their", "then", "there", "these", "this", "those"}
CATEGORY_PROBE = {
    "Dental_Fricatives": re.compile(r"th"),
    "Sibilants": re.compile(r"s|z|sh|ch|j|ge\b|dg"),
}


def next_word_class(words: list[str], i: int) -> str:
    if i == len(words) - 1:
        return "PAUSE"
    nxt = words[i + 1].lower()
    if nxt[0] in "aeiou":
        return "VOWEL"
    if VOICELESS_ONSET.match(nxt) and not nxt.startswith("th"):
        return "VOICELESS"
    return "VOICED"


def phonetic_checks(cat: str, target: str, words: list[str], idx: int, arpa: str) -> list[tuple[str, str, str]]:
    out = []
    ctx = next_word_class(words, idx)
    if cat == "Final_Voicing" and ctx == "VOICELESS":
        out.append((WARN, "PHONETIC",
                    f"Final voiced obstruent in '{target}' precedes a voiceless onset "
                    f"('{words[idx + 1]}'); regressive devoicing is natural for native speakers. "
                    "Prefer a following vowel or utterance-final position."))
    if cat == "Consonant_Clusters" and target in FINAL_CLUSTER_TARGETS and ctx not in ("VOWEL", "PAUSE"):
        out.append((WARN, "PHONETIC",
                    f"Final cluster in '{target}' precedes a consonant ('{words[idx + 1]}'); "
                    "native /t, k/ deletion makes the reference unreliable. Put a vowel or pause next."))
    if cat == "Dental_Fricatives" and target in DH_FUNCTION_WORDS and idx == 0:
        out.append((WARN, "PHONETIC",
                    f"'{target}' is utterance-initial; /ð/ after silence is often a stop [d̪] even "
                    "for native speakers, and function words are unstressed. Balance positions."))
    if cat in CATEGORY_PROBE:
        probe = CATEGORY_PROBE[cat]
        competitors = [w for j, w in enumerate(words) if j != idx and probe.search(w.lower()) and w.lower() != "the"]
        if len(competitors) > 3:
            out.append((WARN, "PHONETIC",
                        f"{len(competitors)} other words carry the category phoneme "
                        f"({', '.join(competitors[:5])}); target is not acoustically isolated."))
    approved = APPROVED_ARPA.get(target)
    if approved and arpa and arpa not in approved:
        out.append((ERROR, "PHONETIC",
                    f"Reference '{arpa}' for '{target}' not in approved variants {approved}."))
    return out


# ==============================================================================
# SENTENCE-LEVEL CHECKS
# ==============================================================================

SUBJ_PRONOUNS = {"i", "we", "they", "you", "he", "she"}
SUBORDINATORS = {"after", "before", "when", "while", "until", "so", "because"}
PLURAL_NOUNS = {"children", "people", "sheep", "fish", "men", "women"}


def sentence_checks(script: str, target: str) -> list[tuple[str, str, str]]:
    out = []
    s = script.strip()
    words = re.findall(r"[A-Za-z']+", s)
    low = [w.lower() for w in words]

    # FORMAT
    if not s or not s[0].isupper():
        out.append((ERROR, "FORMAT", "Sentence must start with a capital letter."))
    if not s.endswith("."):
        out.append((ERROR, "FORMAT", "Sentence must end with a period."))
    if not 8 <= len(words) <= 11:
        out.append((WARN, "FORMAT", f"Word count {len(words)} outside 8-11."))
    n_target = low.count(target.lower())
    if n_target == 0:
        out.append((ERROR, "FORMAT", f"Target '{target}' missing."))
    elif n_target > 1:
        out.append((WARN, "FORMAT", f"Target '{target}' appears {n_target} times; alignment becomes ambiguous."))

    # GRAMMAR
    m = re.match(r"^(My|This|That|These|Those)\s+((?:\w+\s)?\w+)", s)
    if m:
        det, np_ = m.group(1), m.group(2).lower()
        first = np_.split()[0]
        # head is the second word only when the first is a modifier ("fresh air", "cheap shoes")
        head = np_.split()[-1] if np_ in UNOWNABLE_NOUNS or first in {"fresh", "cheap", "young", "large", "small", "clean", "old"} else first
        noun = np_ if np_ in UNOWNABLE_NOUNS else head
        if noun in UNIQUE_NOUNS or (det == "My" and noun in UNOWNABLE_NOUNS):
            out.append((ERROR, "GRAMMAR", f"'{det} {noun}': unique/unownable noun takes 'The'."))
        if det in ("This", "That") and (head in BODY_PARTS or head in KINSHIP):
            out.append((ERROR, "GRAMMAR", f"'{det} {head}' is unnatural; use a possessive."))
        if det in ("This", "That") and head in PLURAL_ONLY_HEADS:
            out.append((ERROR, "GRAMMAR", f"Number disagreement: '{det} {np_}'."))
    if re.match(r"^My \w+ on my\b", s):
        out.append((ERROR, "GRAMMAR", "Double possessive ('My zipper on my jacket')."))
    for w in low:
        if w.endswith("ing") and w[:-3] in NOUNS_FOR_ING_CHECK:
            out.append((ERROR, "GRAMMAR", f"Invented verb '{w}'."))
    if low and low[0] == "you":
        out.append((WARN, "GRAMMAR", "Generic 'You' subject is unnatural in a read-aloud narrative."))
    if low and low[0] in SUBJ_PRONOUNS:
        for j in range(1, len(low) - 1):
            if low[j] in SUBORDINATORS and low[j + 1] in SUBJ_PRONOUNS:
                p1, p2 = low[0], low[j + 1]
                # 'they' needs a plural antecedent before the subordinator;
                # 'They ... before we' switches agents mid-sentence.
                plural_np = any(w.endswith("s") or w in PLURAL_NOUNS for w in low[1:j])
                if (p2 == "they" and p1 != "they" and not plural_np) or (p1 == "they" and p2 in {"we", "i"}):
                    out.append((WARN, "GRAMMAR",
                                f"Subject switches '{words[0]}' -> '{words[j + 1]}' with no clear antecedent."))
                break
    if re.match(r"^(After|Before|On|Beside)\b[^,]+\b(there|these)\b", s):
        out.append((WARN, "GRAMMAR", "Fronted adverbial without comma; reads unnaturally aloud."))
    for a, b in zip(low, low[1:]):
        if a == b and a not in {"that", "had"}:
            out.append((ERROR, "GRAMMAR", f"Repeated word '{a} {b}'."))

    # MEANING
    for pat, msg in IMPLAUSIBLE_PATTERNS:
        if re.search(pat, s, flags=re.I):
            out.append((ERROR, "MEANING", msg))
    return out


# ==============================================================================
# CORPUS-LEVEL CHECKS
# ==============================================================================

FUNCTION_WORDS = {"the", "a", "an", "my", "this", "that", "these", "those", "our", "your", "his", "her", "their"}


def frame_of(script: str, target: str) -> str:
    """Template signature: drop determiners and the last content word so that
    'A red cup rests on the desk beside the kitchen sink' and '... window'
    collapse into one frame."""
    ws = [w for w in re.findall(r"[a-z']+", script.lower()) if w not in FUNCTION_WORDS]
    ws = ["<T>" if w == target.lower() else w for w in ws]
    return " ".join(ws[:-1])


def corpus_checks(rows: list[dict]) -> list[str]:
    report = []
    frames = collections.Counter(frame_of(r["Script"], r["Target_Word"]) for r in rows)
    saturated = [(f, n) for f, n in frames.items() if n >= 8]
    report.append(f"Template saturation: {len(saturated)} frames reused >= 8 times "
                  f"(covering {sum(n for _, n in saturated)} prompts).")
    for f, n in sorted(saturated, key=lambda x: -x[1])[:10]:
        report.append(f"    {n:3d}x  {f}")

    pos = collections.Counter()
    for r in rows:
        ws = re.findall(r"[a-z']+", r["Script"].lower())
        t = r["Target_Word"].lower()
        if t in ws:
            i = ws.index(t)
            pos[(r["Category"], "initial" if i == 0 else "final" if i == len(ws) - 1 else "medial")] += 1
    report.append("Target position by category: " + ", ".join(f"{c}/{p}={n}" for (c, p), n in sorted(pos.items())))

    fem = sum(bool(re.search(r"\b(mother|aunt|she|her|sister)\b.*\b(tea|cook|cooks|bread|meal|soup|prepares|pours|packs)\b",
                             r["Script"], re.I)) for r in rows)
    male = sum(bool(re.search(r"\b(father|dad|uncle|he|his|brother)\b.*\b(tea|cook|cooks|bread|meal|soup|prepares|pours|packs)\b",
                              r["Script"], re.I)) for r in rows)
    report.append(f"Domestic-role sentences: female={fem}, male={male} (aim for parity).")

    cats_by_word = collections.defaultdict(set)
    for r in rows:
        cats_by_word[r["Target_Word"]].add(r["Category"])
    shared = {w: sorted(c) for w, c in cats_by_word.items() if len(c) > 1}
    if shared:
        report.append(f"Target words shared across categories (confounds per-category scores): {shared}")
    return report


# ==============================================================================
# MAIN
# ==============================================================================

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--out", default="script_quality_issues.csv")
    args = ap.parse_args()

    with open(args.input, encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r.get("Prompt_ID")]

    issues = []
    for r in rows:
        script, target, cat = r["Script"], r["Target_Word"], r["Category"]
        found = sentence_checks(script, target)
        words = re.findall(r"[A-Za-z']+", script)
        low = [w.lower() for w in words]
        if target.lower() in low:
            found += phonetic_checks(cat, target.lower(), words, low.index(target.lower()),
                                     r.get("Reference_Pronunciation_ARPA", "").strip())
        for level, kind, msg in found:
            issues.append({"Prompt_ID": r["Prompt_ID"], "Category": cat, "Target_Word": target,
                           "Level": level, "Type": kind, "Script": script, "Issue": msg})

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Prompt_ID", "Category", "Target_Word", "Level", "Type", "Script", "Issue"])
        w.writeheader()
        w.writerows(issues)

    by = collections.Counter((i["Level"], i["Type"]) for i in issues)
    prompts_with_error = len({i["Prompt_ID"] for i in issues if i["Level"] == ERROR})
    print(f"Checked {len(rows)} prompts -> {len(issues)} issues, "
          f"{prompts_with_error} prompts with at least one ERROR.")
    for (lvl, typ), n in sorted(by.items()):
        print(f"  {lvl:5s} {typ:9s} {n}")
    print()
    for line in corpus_checks(rows):
        print(line)
    print(f"\nDetails written to {args.out}")
    return 1 if prompts_with_error else 0


if __name__ == "__main__":
    sys.exit(main())
