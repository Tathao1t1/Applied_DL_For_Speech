"""Step 8 (no training labels): Goodness of Pronunciation from the espeak phoneme model.

For each clip, the phoneme model gives a probability for every sound in every 20 ms frame. The
whole sentence is scored as MFA aligned it, once as expected and once with the target sound
changed. The score is how much more likely the best change is than the expected sound:

    gop = log P(sentence with the best change) - log P(sentence as expected)

Above 0, the model hears something other than the expected sound, and the word is marked wrong.
That cut-off is fixed here and is never tuned on the test speakers. Scoring the whole sentence
keeps the neighbouring words out of the difference: they are the same in both versions.

Two kinds of change, both decided before any score was seen:
  gop_free      any English sound in place of each target sound, the sound dropped, or a schwa
                added next to it (the standard definition: it also catches unexpected errors)
  gop_expected  only the expected Vietnamese error forms in variants.json

Writes gop/gop_scores.csv for every clip and results/report_gop.md for the test speakers.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd
import soundfile as sf
import torch
import torch.nn.functional as F
from app.alignment.textgrid_parser import parse_textgrid
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC

from common import LABELS, PRELABELS, RESULTS, VARIANTS_JSON, WORK, Clip, gold_speakers, load_clips
from make_review import target_sounds
from prelabel import ESPEAK_MODEL, target_interval
from train_eval import tool_binary as tool_label_binary
from variants import VOWELS, base

GOP_DIR = WORK / "gop"
SKIP = {"sil", "sp", "spn", ""}
# ARPAbet -> the symbols the espeak model writes for American English (counted from its output).
TOKEN = {"AA": "ɑː", "AE": "æ", "AO": "ɔː", "AW": "aʊ", "AY": "aɪ", "EH": "ɛ", "ER": "ɚ", "EY": "eɪ",
         "IH": "ɪ", "IY": "iː", "OW": "oʊ", "OY": "ɔɪ", "UH": "ʊ", "UW": "uː",
         "B": "b", "CH": "tʃ", "D": "d", "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "dʒ", "K": "k",
         "L": "l", "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "ɹ", "S": "s", "SH": "ʃ", "T": "t",
         "TH": "θ", "V": "v", "W": "w", "Y": "j", "Z": "z", "ZH": "ʒ"}
SCHWA = "AH0"
INVENTORY = [p + ("1" if p in VOWELS else "") for p in TOKEN] + ["AH1", SCHWA]


def token(phone: str) -> str:
    b = base(phone)
    if b == "AH":
        return "ə" if phone.endswith("0") else "ʌ"
    if b == "IY" and phone.endswith("0"):
        return "i"
    return TOKEN[b]


def free_changes(pron: list[str], hits: list[int]) -> list[tuple[str, ...]]:
    """Every target sound swapped for any other sound, dropped, or with a schwa added before or after it."""
    out = []
    for i in hits:
        if i >= len(pron):
            continue
        for p in INVENTORY:
            if token(p) != token(pron[i]):
                out.append((*pron[:i], p, *pron[i + 1:]))
        out.append((*pron[:i], *pron[i + 1:]))
        out.append((*pron[:i], SCHWA, *pron[i:]))
        out.append((*pron[:i + 1], SCHWA, *pron[i + 1:]))
    return out


def device() -> str:
    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


class Scorer:
    def __init__(self, model: Wav2Vec2ForCTC | None = None, symbols: dict[str, str] | None = None) -> None:
        """model: a fine-tuned copy of the phoneme model (finetune_adapt.py); the original by default.
        symbols: replacements for the model's own symbols, for a model trained with fewer of them."""
        self.symbols = symbols or {}
        self.device = device()
        self.fe = Wav2Vec2FeatureExtractor.from_pretrained(ESPEAK_MODEL)
        self.model = (model or Wav2Vec2ForCTC.from_pretrained(ESPEAK_MODEL)).to(self.device).eval()
        self.vocab = self.fe_vocab()
        self.blank = self.vocab["<pad>"]
        missing = {t for t in TOKEN.values() if t not in self.vocab} | {t for t in ("ə", "ʌ", "i") if t not in self.vocab}
        if missing:
            raise SystemExit(f"The phoneme model has no symbol for {missing}")

    @staticmethod
    def fe_vocab() -> dict[str, int]:
        from huggingface_hub import hf_hub_download
        return json.load(open(hf_hub_download(ESPEAK_MODEL, "vocab.json"), encoding="utf-8"))

    @torch.no_grad()
    def log_probs(self, clip: Clip) -> torch.Tensor:
        audio, sr = sf.read(clip.wav, dtype="float32")
        x = self.fe(audio, sampling_rate=sr, return_tensors="pt").input_values.to(self.device)
        return self.model(x).logits[0].float().log_softmax(-1).cpu()  # [T, V]

    def sentence_logp(self, lp: torch.Tensor, sentences: list[list[str]]) -> np.ndarray:
        """log P(phone sequence | audio) for each sentence, by CTC over the whole clip."""
        targets = [torch.tensor([self.vocab[self.symbols.get(token(p), token(p))] for p in s]) for s in sentences]
        n = len(targets)
        loss = F.ctc_loss(lp.unsqueeze(1).expand(-1, n, -1), torch.cat(targets),
                          torch.full((n,), lp.shape[0], dtype=torch.long),
                          torch.tensor([len(t) for t in targets]), blank=self.blank, reduction="none", zero_infinity=False)
        return -loss.numpy()


def sentence_parts(clip: Clip) -> tuple[list[str], list[str]] | None:
    """The phones MFA aligned before and after the target word."""
    span = target_interval(clip)
    if span is None:
        return None
    start, end, _ = span
    aln = parse_textgrid(clip.textgrid, word_tier_aliases=("words",), phone_tier_aliases=("phones",))
    phones = [p for p in aln.phones if p.phone_raw.lower() not in SKIP]
    before = [p.phone_raw for p in phones if p.end_seconds <= start + 1e-4]
    after = [p.phone_raw for p in phones if p.start_seconds >= end - 1e-4]
    return before, after


def score_clip(scorer: Scorer, clip: Clip, entry: dict) -> dict | None:
    parts = sentence_parts(clip)
    if parts is None:
        return None
    before, after = parts
    canonical = [tuple(p.split()) for p in entry["canonical"]]
    main = list(canonical[0])
    hits = target_sounds(main, clip.category)[1]
    expected = [tuple(p.split()) for p, _ in entry["errors"]]
    free = [c for c in dict.fromkeys(free_changes(main, hits)) if c not in canonical]
    words = canonical + expected + free
    lp = scorer.log_probs(clip)
    logp = scorer.sentence_logp(lp, [before + list(w) + after for w in words])
    nc, ne = len(canonical), len(expected)
    correct = logp[:nc].max()
    best_free = int(np.argmax(logp[nc + ne:])) if free else None
    return {"stem": clip.stem,
            "gop_free": float(logp[nc + ne:].max() - correct) if free else np.nan,
            "gop_expected": float(logp[nc:nc + ne].max() - correct) if ne else np.nan,
            "best_change": " ".join(free[best_free]) if best_free is not None else "",
            "frames": lp.shape[0]}


def score_all() -> pd.DataFrame:
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    out = GOP_DIR / "gop_scores.csv"
    done = pd.read_csv(out) if out.exists() else pd.DataFrame(columns=["stem"])
    todo = [c for c in load_clips() if c.stem not in set(done["stem"])]
    if todo:
        scorer, rows = Scorer(), []
        for n, clip in enumerate(todo, 1):
            row = score_clip(scorer, clip, variants[clip.target_word])
            if row:
                rows.append(row)
            if n % 100 == 0:
                print(f"gop: {n}/{len(todo)}", flush=True)
        GOP_DIR.mkdir(parents=True, exist_ok=True)
        done = pd.concat([done, pd.DataFrame(rows)], ignore_index=True)
        done.to_csv(out, index=False)
    print(f"{out}: {len(done)} clips")
    return done


# ---------------------------------------------------------------- evaluation on the test speakers

RNG = np.random.default_rng(20261215)


def bootstrap(df: pd.DataFrame, metric, n: int = 1000) -> tuple[float, float]:
    """Resample whole speakers: one person's sentences are not independent."""
    speakers, by = df["speaker"].unique(), dict(tuple(df.groupby("speaker")))
    vals = []
    for _ in range(n):
        s = pd.concat([by[sp] for sp in RNG.choice(speakers, len(speakers), replace=True)])
        if s["y"].nunique() == 2:
            vals.append(metric(s))
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))) if vals else (np.nan, np.nan)


def fmt(df: pd.DataFrame, metric) -> str:
    if df["y"].nunique() < 2:
        return "n/a"
    lo, hi = bootstrap(df, metric)
    return f"{metric(df):.2f} [{lo:.2f}, {hi:.2f}]"


def ba(col: str):
    return lambda s: balanced_accuracy_score(s["y"], s[col])


def auc(col: str):
    return lambda s: roc_auc_score(s["y"], s[col])


def test_table(scores: pd.DataFrame) -> pd.DataFrame:
    """The test speakers' usable sentences with the human answer (y) and each method's decision."""
    gold = gold_speakers()
    pre = pd.read_csv(PRELABELS / "prelabels.csv")
    hum = pd.read_csv(LABELS / "human_labels.csv")[["stem", "human_binary"]]
    df = pre[pre["speaker"].isin(gold)].merge(hum, on="stem").merge(scores, on="stem", how="left")
    df = df[df["human_binary"] != "unusable"].copy()
    df["y"] = (df["human_binary"] == "error").astype(int)
    for col in ("gop_free", "gop_expected"):
        df[col] = df[col].fillna(-np.inf)  # nothing to change: counts as correct
        df[col + "_pred"] = (df[col] > 0).astype(int)
    # The vote and espeak alone, with "no answer" counted as correct, as in report_gold.md.
    df["vote_pred"] = df["vote_label"].map(tool_label_binary).fillna(0).astype(int)
    df["espeak_pred"] = df["pm_label"].map(tool_label_binary).fillna(0).astype(int)
    return df


def report(scores: pd.DataFrame) -> str:
    df, gold = test_table(scores), gold_speakers()
    rows = []
    for cat, s in [("ALL", df), *df.groupby("category")]:
        rows.append({"category": cat, "n": len(s), "human_error_rate": round(s["y"].mean(), 2),
                     "gop_free_AUC": fmt(s, auc("gop_free")), "gop_free_BA": fmt(s, ba("gop_free_pred")),
                     "gop_free_flags": round(s["gop_free_pred"].mean(), 2),
                     "gop_expected_AUC": fmt(s, auc("gop_expected")), "gop_expected_BA": fmt(s, ba("gop_expected_pred")),
                     "vote_BA": fmt(s, ba("vote_pred")), "espeak_BA": fmt(s, ba("espeak_pred"))})
    return "\n".join([
        "# Goodness of Pronunciation on the test speakers (no training labels)", "",
        f"Test speakers: {', '.join(gold)}. Gold = the settled human labels ({len(df)} usable sentences).", "",
        "AUC: how well the score ranks wrong words above correct ones, at any cut-off (0.50 = chance).",
        "BA: balanced accuracy at the fixed cut-off of 0 (0.50 = chance). flags: share of words marked wrong.",
        "95% speaker-bootstrap interval in brackets.", "",
        "gop_free is the main method, fixed before scoring. espeak is reported because the first pilot",
        "showed it was the best single tool: chosen after seeing the test set, so it is not a fair rival.", "",
        pd.DataFrame(rows).to_markdown(index=False), ""])


def main() -> None:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    scores = score_all()
    text = report(scores)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "report_gop.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
