"""ARPAbet -> IPA mapping and normalization of the multilingual espeak phoneme model output."""

from __future__ import annotations

import re

ARPA_IPA = {
    "AA": "ɑ", "AE": "æ", "AO": "ɔ", "AW": "aʊ", "AY": "aɪ", "EH": "ɛ", "ER": "ɚ", "EY": "eɪ",
    "IH": "ɪ", "IY": "i", "OW": "oʊ", "OY": "ɔɪ", "UH": "ʊ", "UW": "u",
    "B": "b", "CH": "tʃ", "D": "d", "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "dʒ", "K": "k",
    "L": "l", "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "ɹ", "S": "s", "SH": "ʃ", "T": "t",
    "TH": "θ", "V": "v", "W": "w", "Y": "j", "Z": "z", "ZH": "ʒ",
}
VOWELS = {"ɑ", "æ", "ʌ", "ə", "ɔ", "aʊ", "aɪ", "ɛ", "ɚ", "eɪ", "ɪ", "i", "oʊ", "ɔɪ", "ʊ", "u"}

# Whole-token rewrites for symbols the English set doesn't use.
TOKEN_MAP = {
    "ɐ": ["ʌ"], "ɾ": ["t"], "r": ["ɹ"], "ʁ": ["ɹ"], "ɻ": ["ɹ"], "ɫ": ["l"], "əl": ["ə", "l"],
    "ɜ": ["ɚ"], "ɝ": ["ɚ"], "ər": ["ɚ"], "a": ["ɑ"], "ɒ": ["ɑ"], "ᵻ": ["ɪ"], "e": ["eɪ"],
    # Keys are post-normalization (length marks already stripped).
    "o": ["oʊ"], "əʊ": ["oʊ"], "ɑɹ": ["ɑ", "ɹ"], "ɔɹ": ["ɔ", "ɹ"], "oɹ": ["ɔ", "ɹ"],
    "ɛɹ": ["ɛ", "ɹ"], "ɪɹ": ["ɪ", "ɹ"], "ʊɹ": ["ʊ", "ɹ"], "aɪɚ": ["aɪ", "ɚ"], "aɪə": ["aɪ", "ə"],
    "ç": ["h"], "x": ["h"], "ʔ": [], "th": ["t"], "kh": ["k"], "ph": ["p"], "ts": ["t", "s"],
    "y": ["i"], "ɨ": ["ɪ"], "β": ["v"], "ʋ": ["v"], "ɣ": ["ɡ"], "g": ["ɡ"], "S": ["ʃ"],
    "dZ": ["dʒ"], "tS": ["tʃ"], "c": ["k"], "ɟ": ["ɡ"],
    # Allosaurus symbols
    "ɘ": ["ə"], "ɯ": ["u"], "ʉ": ["u"], "ɵ": ["oʊ"], "ø": ["oʊ"], "ʍ": ["w"],
}
# Two-symbol sequences that the English set writes as one phone (Allosaurus splits them).
MERGE = {("t", "ʃ"): "tʃ", ("d", "ʒ"): "dʒ", ("ɑ", "ɪ"): "aɪ", ("ɑ", "ʊ"): "aʊ",
         ("eɪ", "ɪ"): "eɪ", ("oʊ", "ʊ"): "oʊ", ("ɔ", "ɪ"): "ɔɪ"}


def arpa_to_ipa(phones: list[str] | tuple[str, ...]) -> list[str]:
    out = []
    for p in phones:
        b = re.sub(r"[012]$", "", p)
        if b == "AH":
            out.append("ə" if p.endswith("0") else "ʌ")
        else:
            out.append(ARPA_IPA[b])
    return out


def normalize(token: str) -> list[str]:
    # Strip length, tone, stress and diacritic marks (combining chars written as escapes).
    t = re.sub("[\u02d0:.^\\[\"0-9\u02b2\u02b0\u032a\u0329\u031e\u031d\u0320\u032f\u0303\u030a]", "", token)
    if not t:
        return []
    return TOKEN_MAP.get(t, [t])


def merge(phones: list[str]) -> list[str]:
    out: list[str] = []
    for p in phones:
        if out and (out[-1], p) in MERGE:
            out[-1] = MERGE[(out[-1], p)]
        else:
            out.append(p)
    return out


def to_phones(tokens: list[str]) -> list[str]:
    return merge([p for t in tokens for p in normalize(t)])


def distance(candidate: list[str], heard: list[str], free_left: int = 0, free_right: int = 0) -> float:
    """Edit distance of `candidate` to `heard`, with vowel-for-vowel substitutions costing 0.5.

    `heard` is the padded span: its first `free_left` and last `free_right` phones come from the
    padding around the word (edges of neighbouring words) and may be skipped for free. Phones
    inside the word's own span always count, so a deletion variant cannot hide inside them.
    """
    n = len(heard)
    core_end = n - free_right

    def skip_before(j: int) -> float:
        return float(max(0, j - free_left))

    def skip_after(j: int) -> float:
        return float(max(0, core_end - max(j, free_left)) if j < core_end else 0)

    prev = [skip_before(j) for j in range(n + 1)]
    for i, x in enumerate(candidate, 1):
        cur = [prev[0] + 1]
        for j, y in enumerate(heard, 1):
            sub = 0.0 if x == y else (0.5 if x in VOWELS and y in VOWELS else 1.0)
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + sub))
        prev = cur
    return min(prev[j] + skip_after(j) for j in range(n + 1))
