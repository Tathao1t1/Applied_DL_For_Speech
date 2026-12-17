"""Step 6: cache frozen wav2vec2 hidden states pooled over each clip's target word."""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
import soundfile as sf
import torch
from transformers import AutoFeatureExtractor, Wav2Vec2Model

from common import CLIPS, FEATURES, PRELABELS

MODELS = {"base": "facebook/wav2vec2-base", "xlsr": "facebook/wav2vec2-large-xlsr-53"}
FRAME_S = 0.02


@torch.no_grad()
def extract(model_key: str) -> None:
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    fe = AutoFeatureExtractor.from_pretrained(MODELS[model_key])
    model = Wav2Vec2Model.from_pretrained(MODELS[model_key]).to(device).eval()
    df = pd.read_csv(PRELABELS / "prelabels.csv").dropna(subset=["start", "end"])
    span_feats, utt_feats = [], []
    for n, row in enumerate(df.itertuples(), 1):
        audio, sr = sf.read(CLIPS / row.speaker / f"{row.stem}.wav", dtype="float32")
        x = fe(audio, sampling_rate=sr, return_tensors="pt").input_values.to(device)
        hs = torch.stack(model(x, output_hidden_states=True).hidden_states)[:, 0]  # [L+1, T, D]
        a = int(row.start / FRAME_S)
        b = max(a + 1, int(np.ceil(row.end / FRAME_S)))
        span_feats.append(hs[:, a:b].mean(1).cpu().numpy().astype(np.float32))
        utt_feats.append(hs.mean(1).cpu().numpy().astype(np.float32))
        if n % 50 == 0:
            print(f"{model_key}: {n}/{len(df)}")
    FEATURES.mkdir(parents=True, exist_ok=True)
    out = FEATURES / f"{model_key}.npz"
    np.savez_compressed(out, stems=df["stem"].to_numpy(), span=np.stack(span_feats), utt=np.stack(utt_feats))
    print(f"Wrote {out}: span {np.stack(span_feats).shape}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    for key in ap.parse_args().models:
        extract(key)
