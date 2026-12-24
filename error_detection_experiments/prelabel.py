"""Step 4: pre-label each clip's target word with three independent tools.

1. MFA: which listed pronunciation (correct or an error variant) it chose during alignment.
2. espeak: facebook/wav2vec2-xlsr-53-espeak-cv-ft free phone recognition.
3. allosaurus: CMU universal phone recognizer (different architecture and training data).

Phone recognizer output is cached in prelabels/tokens_<tool>.json, so reruns skip inference.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

import numpy as np
import pandas as pd
import soundfile as sf
import torch
from app.alignment.textgrid_parser import parse_textgrid
from huggingface_hub import hf_hub_download
from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC

from common import PRELABELS, VARIANTS_JSON, Clip, load_clips, tokenize
from phones import arpa_to_ipa, distance, to_phones

ESPEAK_MODEL = "facebook/wav2vec2-xlsr-53-espeak-cv-ft"
PAD_S = 0.08
FRAME_S = 0.02
Tokens = list[tuple[float, str]]


def strip_stress(phones: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    return tuple(re.sub(r"[012]$", "", p) for p in phones)


def target_interval(clip: Clip) -> tuple[float, float, tuple[str, ...]] | None:
    if not clip.textgrid.exists():  # MFA skips the few clips it can't align
        return None
    aln = parse_textgrid(clip.textgrid, word_tier_aliases=("words",), phone_tier_aliases=("phones",))
    words = tokenize(clip.text)
    nth = words[: words.index(clip.target_word)].count(clip.target_word)
    hits = [w for w in aln.words if w.word.lower() == clip.target_word]
    if len(hits) <= nth:
        return None
    w = hits[nth]
    phones = tuple(p.phone_raw for p in aln.phones
                   if p.start_seconds >= w.start_seconds - 1e-4 and p.end_seconds <= w.end_seconds + 1e-4)
    return w.start_seconds, w.end_seconds, phones


def candidates(entry: dict) -> list[tuple[str, tuple[str, ...]]]:
    out = [("correct", tuple(p.split())) for p in entry["canonical"]]
    out += [(tag, tuple(p.split())) for p, tag in entry["errors"]]
    return out


def mfa_label(entry: dict, phones: tuple[str, ...]) -> str:
    got = strip_stress(phones)
    for tag, pron in candidates(entry):
        if strip_stress(pron) == got:
            return tag
    return "unmatched"


def phone_label(entry: dict, heard: list[str], free_left: int, free_right: int) -> str:
    """Closest candidate to the heard phones; 'uncertain' when correct and an error tie."""
    scored = [(distance(arpa_to_ipa(pron), heard, free_left, free_right), tag)
              for tag, pron in candidates(entry)]
    best_correct = min(d for d, t in scored if t == "correct")
    errors = [(d, t) for d, t in scored if t != "correct"]
    if not errors:
        return "correct"
    best_err, err_tag = min(errors)
    if best_correct < best_err:
        return "correct"
    if best_err < best_correct:
        return err_tag
    return "uncertain"


def split_span(tokens: Tokens, start: float, end: float) -> tuple[list[str], list[str], list[str]]:
    near = [(ts, t) for ts, t in tokens if start - PAD_S <= ts <= end + PAD_S]
    left = to_phones([t for ts, t in near if ts < start])
    core = to_phones([t for ts, t in near if start <= ts <= end])
    right = to_phones([t for ts, t in near if ts > end])
    return left, core, right


class EspeakModel:
    def __init__(self) -> None:
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.fe = Wav2Vec2FeatureExtractor.from_pretrained(ESPEAK_MODEL)
        self.model = Wav2Vec2ForCTC.from_pretrained(ESPEAK_MODEL).to(self.device).eval()
        vocab = json.load(open(hf_hub_download(ESPEAK_MODEL, "vocab.json"), encoding="utf-8"))
        self.id2tok = {i: t for t, i in vocab.items()}
        self.blank = vocab["<pad>"]

    @torch.no_grad()
    def __call__(self, clip: Clip) -> Tokens:
        audio, sr = sf.read(clip.wav, dtype="float32")
        inputs = self.fe(audio, sampling_rate=sr, return_tensors="pt").input_values.to(self.device)
        ids = self.model(inputs).logits[0].argmax(-1).cpu().numpy()
        out, prev = [], -1
        for frame, i in enumerate(ids):
            if i != prev and i != self.blank:
                tok = self.id2tok[int(i)]
                if not tok.startswith("<"):
                    out.append((frame * FRAME_S, tok))
            prev = i
        return out


class AllosaurusModel:
    def __init__(self) -> None:
        from allosaurus.app import read_recognizer

        self.rec = read_recognizer()

    def __call__(self, clip: Clip) -> Tokens:
        out = []
        for line in self.rec.recognize(str(clip.wav), "eng", timestamp=True).splitlines():
            start, _dur, phone = line.split()
            out.append((float(start), phone))
        return out


def cached_tokens(name: str, make: Callable[[], Callable[[Clip], Tokens]], clips: list[Clip]) -> dict[str, Tokens]:
    path = PRELABELS / f"tokens_{name}.json"
    cache: dict[str, Tokens] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    todo = [c for c in clips if c.stem not in cache]
    if todo:
        model = make()
        for n, clip in enumerate(todo, 1):
            cache[clip.stem] = model(clip)
            if n % 50 == 0:
                print(f"{name}: {n}/{len(todo)}")
        PRELABELS.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return cache


def main() -> None:
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    clips = load_clips()
    recognizers = {"pm": cached_tokens("espeak", EspeakModel, clips),
                   "al": cached_tokens("allosaurus", AllosaurusModel, clips)}
    rows = []
    for clip in clips:
        entry = variants[clip.target_word]
        row = dict(stem=clip.stem, speaker=clip.speaker, block=clip.block, prompt_id=clip.prompt_id,
                   category=clip.category, target_word=clip.target_word, text=clip.text,
                   canonical=entry["canonical"][0])
        span = target_interval(clip)
        if span is None:
            rows.append(row | dict(mfa_label="unmatched", pm_label="uncertain", al_label="uncertain"))
            continue
        start, end, phones = span
        row |= dict(start=round(start, 3), end=round(end, 3), mfa_phones=" ".join(phones),
                    mfa_label=mfa_label(entry, phones))
        for key, tokens in recognizers.items():
            left, core, right = split_span(tokens[clip.stem], start, end)
            row[f"{key}_heard"] = " ".join(left + core + right)
            row[f"{key}_label"] = phone_label(entry, left + core + right, len(left), len(right))
        audio, sr = sf.read(clip.wav, dtype="float32")
        seg = audio[int(start * sr): int(end * sr)]
        rms = float(np.sqrt(np.mean(seg**2))) if len(seg) else 0.0
        row |= dict(span_rms_dbfs=round(20 * np.log10(max(rms, 1e-9)), 1),
                    span_clipped=bool((np.abs(seg) >= 0.99).sum() >= 3))
        rows.append(row)
    df = pd.DataFrame(rows)
    PRELABELS.mkdir(parents=True, exist_ok=True)
    df.to_csv(PRELABELS / "prelabels.csv", index=False)

    def b(s: pd.Series) -> pd.Series:
        return s.map(lambda x: None if x in ("uncertain", "unmatched") else x == "correct")

    tools = {"MFA": b(df["mfa_label"]), "espeak": b(df["pm_label"]), "allosaurus": b(df["al_label"])}
    print(f"Wrote {PRELABELS / 'prelabels.csv'} ({len(df)} rows)")
    print("abstain rate:", {k: round(v.isna().mean(), 2) for k, v in tools.items()})
    print("pairwise agreement on correct-vs-error (both voting):")
    names = list(tools)
    for i, a in enumerate(names):
        for c in names[i + 1:]:
            both = tools[a].notna() & tools[c].notna()
            print(f"  {a} vs {c}: {(tools[a][both] == tools[c][both]).mean():.2f} (n={both.sum()})")


if __name__ == "__main__":
    main()
