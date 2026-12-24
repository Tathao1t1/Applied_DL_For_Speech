"""Expected Vietnamese L1 error pronunciations for a target word, by category.

Each variant is an ARPAbet phone list plus an error tag. The rules follow the L1 error
patterns described in docs/research_context.md section 3. They are hypotheses for MFA to choose between,
not labels.
"""

from __future__ import annotations

import re

VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW"}
DEVOICE = {"B": "P", "D": "T", "G": "K", "V": "F", "Z": "S", "DH": "TH", "JH": "CH", "ZH": "SH"}
TENSE_LAX = {"IY": "IH", "IH": "IY", "UW": "UH", "UH": "UW", "AE": "EH", "EH": "AE"}
MAX_VARIANTS = 5

Variant = tuple[tuple[str, ...], str]


def base(phone: str) -> str:
    return re.sub(r"[012]$", "", phone)


def stress(phone: str) -> str:
    match = re.search(r"[012]$", phone)
    return match.group(0) if match else ""


def is_vowel(phone: str) -> bool:
    return base(phone) in VOWELS


def _replace(phones: list[str], index: int, new_base: str | None) -> tuple[str, ...]:
    out = list(phones)
    if new_base is None:
        del out[index]
    else:
        out[index] = new_base + stress(phones[index])
    return tuple(out)


def _dental(phones: list[str]) -> list[Variant]:
    out: list[Variant] = []
    for i, p in enumerate(phones):
        if base(p) == "TH":
            out += [(_replace(phones, i, "T"), "th_to_t"), (_replace(phones, i, "S"), "th_to_s")]
        elif base(p) == "DH":
            out += [(_replace(phones, i, "D"), "dh_to_d"), (_replace(phones, i, "Z"), "dh_to_z")]
    return out


def _final_voicing(phones: list[str]) -> list[Variant]:
    last_vowel = max((i for i, p in enumerate(phones) if is_vowel(p)), default=-1)
    coda = [i for i in range(last_vowel + 1, len(phones)) if base(phones[i]) in DEVOICE]
    candidates = coda or [i for i, p in enumerate(phones) if base(p) in DEVOICE]
    if not candidates:
        return []
    i = candidates[-1]
    return [
        (_replace(phones, i, DEVOICE[base(phones[i])]), "final_devoicing"),
        (_replace(phones, i, None), "final_deletion"),
    ]


def _sibilants(phones: list[str]) -> list[Variant]:
    out: list[Variant] = []
    swaps = {"S": [("SH", "s_to_sh")], "SH": [("S", "sh_to_s")], "Z": [("S", "z_devoicing")],
             "ZH": [("SH", "zh_devoicing"), ("Z", "zh_to_z")],
             # Affricates: Northern Vietnamese d/gi = /z/, so JH->Z is a common transfer.
             "CH": [("SH", "ch_to_sh")], "JH": [("Z", "jh_to_z"), ("CH", "jh_devoicing")]}
    for i, p in enumerate(phones):
        for new, tag in swaps.get(base(p), []):
            out.append((_replace(phones, i, new), tag))
    if phones and base(phones[-1]) in {"S", "Z"}:
        out.append((_replace(phones, len(phones) - 1, None), "final_sibilant_deletion"))
    return out


def _clusters(phones: list[str]) -> list[Variant]:
    runs: list[list[int]] = []
    current: list[int] = []
    for i, p in enumerate(phones):
        if is_vowel(p):
            if len(current) >= 2:
                runs.append(current)
            current = []
        else:
            current.append(i)
    if len(current) >= 2:
        runs.append(current)
    out: list[Variant] = []
    for run in runs:
        if run[-1] == len(phones) - 1:  # coda cluster: schwa after it
            epen = tuple(phones) + ("AH0",)
        else:  # onset or medial: schwa after the first consonant
            epen = tuple(phones[: run[0] + 1]) + ("AH0",) + tuple(phones[run[0] + 1 :])
        out.append((epen, "epenthesis"))
        for i in run:
            out.append((_replace(phones, i, None), "cluster_deletion"))
    return out


def _tense_lax(phones: list[str]) -> list[Variant]:
    vowels = [i for i, p in enumerate(phones) if is_vowel(p)]
    ranked = sorted(vowels, key=lambda i: {"1": 0, "2": 1}.get(stress(phones[i]), 2))
    for i in ranked:
        if base(phones[i]) in TENSE_LAX:
            return [(_replace(phones, i, TENSE_LAX[base(phones[i])]), "tense_lax_swap")]
    return []


RULES = {
    "Dental_Fricatives": _dental,
    "Final_Voicing": _final_voicing,
    "Sibilants": _sibilants,
    "Consonant_Clusters": _clusters,
    "Tense_Lax_Vowels": _tense_lax,
}


def error_variants(canonical: list[tuple[str, ...]], category: str) -> list[Variant]:
    """Variants of every canonical pronunciation, minus anything that is itself canonical.

    All canonical forms are expanded (e.g. "thirty" as TH ER1 D IY0 and TH ER1 T IY2), otherwise
    an error on the second form ("T ER1 T IY2") has no matching option and ties with "correct".
    """
    seen = set(canonical)
    out: list[Variant] = []
    for pron in canonical:
        kept = 0
        for phones, tag in RULES[category](list(pron)):
            if phones and phones not in seen and kept < MAX_VARIANTS:
                seen.add(phones)
                out.append((phones, tag))
                kept += 1
    return out


def drop_error_forms(canonical: list[tuple[str, ...]], category: str) -> list[tuple[str, ...]]:
    """Remove dictionary pronunciations that are themselves an error in this category.

    The base dictionary lists casual forms such as "road" without its d. Kept as correct, they
    would hide exactly the missing final sound that Final_Voicing is about.
    """
    return [p for p in canonical
            if not any(p == phones for q in canonical if q != p and len(q) > len(p)
                       for phones, _ in RULES[category](list(q)))]
