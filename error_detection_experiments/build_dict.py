"""Step 2: build the MFA dictionary with error variants for each target word."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from common import CUSTOM_DICT, VARIANTS_JSON, load_clips, read_base_dict, tokenize
from variants import drop_error_forms, error_variants


def g2p(words: list[str]) -> dict[str, tuple[str, ...]]:
    if not words:
        return {}
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "words.txt", Path(tmp) / "g2p.dict"
        src.write_text("\n".join(words) + "\n", encoding="utf-8")
        subprocess.run(["conda", "run", "-n", "mfa", "mfa", "g2p", str(src), "english_us_arpa", str(out)],
                       check=True, capture_output=True)
        result = {}
        for line in out.read_text(encoding="utf-8").splitlines():
            cols = line.split("\t")
            result.setdefault(cols[0], tuple(cols[-1].split()))
        return result


def main() -> None:
    clips = load_clips()
    base = read_base_dict()
    words = sorted({w for c in clips for w in tokenize(c.text)})
    oov = [w for w in words if w not in base]
    generated = g2p(oov)
    print(f"{len(words)} words, OOV via G2P: {generated}")

    prons: dict[str, list[tuple[str, ...]]] = {w: list(base.get(w) or [generated[w]]) for w in words}
    variants: dict[str, dict] = {}
    for c in clips:
        if c.target_word in variants:
            continue
        canonical = drop_error_forms(base[c.target_word], c.category)
        errs = error_variants(canonical, c.category)
        if not errs:
            print(f"WARN no variants for {c.target_word} ({c.category}) {canonical[0]}")
        variants[c.target_word] = {
            "category": c.category,
            "canonical": [" ".join(p) for p in canonical],
            "errors": [[" ".join(p), tag] for p, tag in errs],
        }
        prons[c.target_word] += [p for p, _ in errs if p not in prons[c.target_word]]

    CUSTOM_DICT.parent.mkdir(parents=True, exist_ok=True)
    CUSTOM_DICT.write_text(
        "".join(f"{w}\t{' '.join(p)}\n" for w in words for p in prons[w]), encoding="utf-8"
    )
    VARIANTS_JSON.write_text(json.dumps(variants, indent=1), encoding="utf-8")
    n_err = sum(len(v["errors"]) for v in variants.values())
    print(f"Wrote {CUSTOM_DICT} and {VARIANTS_JSON}: {len(variants)} target words, {n_err} error variants")


if __name__ == "__main__":
    main()
