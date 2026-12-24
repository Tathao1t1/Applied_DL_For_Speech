"""Step 12: fine-tune the phoneme model on expert labels (L2-ARCTIC), then GOP on our test speakers.

L2-ARCTIC (Texas A&M / Iowa State, CC BY-NC 4.0, via the gated Hugging Face copy KoelLabs/L2Arctic)
has 3,599 read sentences from 24 non-native speakers, 4 of them Vietnamese. For each one,
experts wrote down the sounds actually said. That is the label our own training data lacks.

The model is fine-tuned exactly as in finetune_adapt.py (top 4 of 24 layers, 3 epochs, same
settings), so the only change is where the labels come from. Speaker sets, fixed before any
result was seen:
   4   the 4 Vietnamese speakers
  14   those plus the first 2 speakers (by code) of each other first language
  24   everyone
Then GOP (gop_free, cut-off 0) is measured on our 8 test speakers against the human labels.

L2-ARCTIC writes the vowel in "the" and "but" with one symbol (ʌ) and has no long-vowel marks,
so its labels are mapped onto the model's symbols (i -> iː ...), and the fine-tuned models score
ə as ʌ. The original model is scored both ways, so the comparison is fair.

    python l2arctic_finetune.py --trial    time 20 updates and estimate the run
    python l2arctic_finetune.py            run it (sizes already scored are skipped)

Needs `hf auth login` with access to the dataset. The data is cached in CAPT_work/../external.
Writes gop/l2arctic_<n>/gop_scores.csv and results/report_l2arctic.md.
"""

from __future__ import annotations

import argparse
import io
import time
from pathlib import Path

import pandas as pd
import soundfile as sf
import torch
from datasets import Audio, load_dataset

import gop
from common import RESULTS, WORK
from finetune_adapt import ACCUMULATE, EPOCHS, fine_tune, score_test, summary, tagged

CACHE = WORK.parent / "external" / "l2arctic" / "hf_cache"
VIETNAMESE = ["HQTV", "PNV", "THV", "TLV"]
SIZES = [4, 14, 24]
MULTI = ["tʃ", "dʒ", "aɪ", "aʊ", "eɪ", "oʊ", "ɔɪ"]
# L2-ARCTIC symbol -> the model's symbol for the same English sound (as in gop.TOKEN).
SINGLE = {"i": "iː", "u": "uː", "ɑ": "ɑː", "ɔ": "ɔː", "ɝ": "ɚ", "ə": "ʌ", "a": "ɑː", "e": "eɪ", "o": "oʊ"}
SCORE_SYMBOLS = {"ə": "ʌ", "i": "iː"}


def tokens(ipa: str) -> list[str]:
    s, out, i = ipa.replace("ˈ", "").replace("ˌ", "").replace(" ", ""), [], 0
    while i < len(s):
        two = s[i:i + 2]
        if two in MULTI:
            out.append(two)
            i += 2
        else:
            out.append(SINGLE.get(s[i], s[i]))
            i += 1
    return out


def speaker_sets(meta: pd.DataFrame) -> dict[int, list[str]]:
    others = meta[~meta["speaker_code"].isin(VIETNAMESE)].drop_duplicates("speaker_code")
    two_each = others.sort_values("speaker_code").groupby("speaker_native_language").head(2)["speaker_code"].tolist()
    return {4: VIETNAMESE, 14: VIETNAMESE + two_each, 24: sorted(meta["speaker_code"].unique())}


def load(scorer: gop.Scorer) -> tuple[list[tuple], pd.DataFrame]:
    ds = load_dataset("KoelLabs/L2Arctic", cache_dir=str(CACHE))["scripted"].cast_column("audio", Audio(decode=False))
    meta = ds.remove_columns("audio").to_pandas()
    unknown = {t for ipa in meta["ipa"] for t in tokens(ipa)} - set(scorer.vocab)
    if unknown:
        raise SystemExit(f"L2-ARCTIC symbols the model doesn't have: {unknown}")
    data = []
    for row in ds:
        audio, sr = sf.read(io.BytesIO(row["audio"]["bytes"]), dtype="float32")
        assert sr == 16_000
        data.append((audio, torch.tensor([scorer.vocab[t] for t in tokens(row["ipa"])])))
    return data, meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trial", action="store_true", help="Time 20 updates and estimate the run")
    args = ap.parse_args()
    scorer = gop.Scorer()
    data, meta = load(scorer)
    sets = speaker_sets(meta)
    print(f"{len(data)} L2-ARCTIC sentences, {meta['speaker_code'].nunique()} speakers, on {scorer.device}")
    if args.trial:
        start = time.time()
        fine_tune(scorer, data, max_updates=20)
        per = (time.time() - start) / (20 * ACCUMULATE)
        n = sum(meta["speaker_code"].isin(sets[k]).sum() for k in SIZES) * EPOCHS
        print(f"{per:.2f} s per sentence. Full run: about {n * per / 3600:.1f} h of training, plus about 12 min of scoring.")
        return
    results: dict[str, Path] = {"0 (original)": gop.GOP_DIR / "gop_scores.csv"}
    same = gop.GOP_DIR / "l2arctic_0" / "gop_scores.csv"
    if not same.exists():
        same.parent.mkdir(parents=True, exist_ok=True)
        score_test(gop.Scorer(symbols=SCORE_SYMBOLS)).to_csv(same, index=False)
    results["0 (original, same symbols)"] = same
    for k in SIZES:
        out = gop.GOP_DIR / tagged(f"l2arctic_{k}") / "gop_scores.csv"
        if not out.exists():
            subset = [d for d, spk in zip(data, meta["speaker_code"]) if spk in sets[k]]
            print(f"Fine-tuning on {k} L2-ARCTIC speakers ({len(subset)} sentences): {', '.join(sets[k])}", flush=True)
            model = fine_tune(scorer, subset)
            out.parent.mkdir(parents=True, exist_ok=True)
            score_test(gop.Scorer(model, SCORE_SYMBOLS)).to_csv(out, index=False)
            del model
        results[f"{k} L2-ARCTIC speakers"] = out
    text = summary({name: pd.read_csv(path) for name, path in results.items()})
    text = text.replace("# Fine-tuning the phoneme model on more of our speakers",
                        "# Fine-tuning the phoneme model on expert labels (L2-ARCTIC)", 1)
    text = text.replace("after fine-tuning on n training speakers", "after fine-tuning on n L2-ARCTIC speakers", 1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{tagged('report_l2arctic')}.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
