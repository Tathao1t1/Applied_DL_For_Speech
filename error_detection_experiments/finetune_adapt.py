"""Step 10: does fine-tuning the phoneme model on more of our speakers help GOP?

The espeak phoneme model (gop.py) was trained on other people and other microphones. Here its top
transformer layers are fine-tuned (CTC) on 7, 14 and all 28 training speakers, then GOP is
measured again on the 8 test speakers against the human labels. No human label is used for
training.

What each training sentence is taught as: the phones MFA aligned for every word, and for the
target word the GOP decision of the original model (the expected sounds when gop_free <= 0, else
the best change it found). Because the target sound comes from GOP itself, the model may simply
learn GOP's mistakes; a flat curve is a possible and valid result.

Fixed before any result was seen: nested speaker sets (7 within 14 within 28, one seeded draw),
top 4 of 24 layers plus the output layer trained, 3 epochs, AdamW 3e-5, 4 sentences per update,
SpecAugment as in the original model, GOP cut-off 0.

    python finetune_adapt.py --trial     time 20 updates and estimate the full run
    python finetune_adapt.py             run it (resumes: sizes already scored are skipped)

Runs on a CUDA GPU, Apple MPS or the CPU. Writes gop/adapt_<n>/gop_scores.csv (test speakers
only; the fine-tuned weights are not kept) and results/report_adapt.md.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import time

import numpy as np
import pandas as pd
import soundfile as sf
import torch
import torch.nn.functional as F
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from transformers import Wav2Vec2ForCTC

import gop
from common import RESULTS, VARIANTS_JSON, gold_speakers, load_clips
from prelabel import ESPEAK_MODEL

SIZES = [7, 14, 28]
# Overridable for GPU variants, e.g. CAPT_TOP_LAYERS=24 (whole model), CAPT_SEED=2 (a repeat).
# CAPT_TAG names the variant: its outputs go to folders and reports ending in _<tag>.
TOP_LAYERS = int(os.environ.get("CAPT_TOP_LAYERS", 4))
EPOCHS = 3
LR = 3e-5
ACCUMULATE = 4
SEED = int(os.environ.get("CAPT_SEED", 20261215))
TAG = os.environ.get("CAPT_TAG", "")


def tagged(name: str) -> str:
    return f"{name}_{TAG}" if TAG else name


def training_set(scorer: gop.Scorer) -> list[tuple]:
    """(clip, label ids) for every aligned clip of the training speakers, test sentences excluded."""
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    scores = pd.read_csv(gop.GOP_DIR / "gop_scores.csv").fillna({"best_change": ""}).set_index("stem")
    clips = load_clips()
    gold = set(gold_speakers())
    test_prompts = {c.prompt_id for c in clips if c.speaker in gold}
    out = []
    for clip in clips:
        if clip.speaker in gold or clip.prompt_id in test_prompts or clip.stem not in scores.index:
            continue
        parts = gop.sentence_parts(clip)
        if parts is None:
            continue
        s = scores.loc[clip.stem]
        word = s["best_change"].split() if s["gop_free"] > 0 else variants[clip.target_word]["canonical"][0].split()
        out.append((clip, torch.tensor([scorer.vocab[gop.token(p)] for p in parts[0] + word + parts[1]])))
    return out


def fine_tune(scorer: gop.Scorer, data: list[tuple], max_updates: int | None = None) -> Wav2Vec2ForCTC:
    torch.manual_seed(SEED)
    model = Wav2Vec2ForCTC.from_pretrained(ESPEAK_MODEL, layerdrop=0.0).to(scorer.device)
    for p in model.parameters():
        p.requires_grad = False
    trainable = [*model.wav2vec2.encoder.layers[-TOP_LAYERS:], model.lm_head]
    for module in trainable:
        for p in module.parameters():
            p.requires_grad = True
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR)
    model.train()
    rng, updates, start = random.Random(SEED), 0, time.time()
    for epoch in range(EPOCHS):
        order = data[:]
        rng.shuffle(order)
        total = 0.0
        for n, (clip, labels) in enumerate(order, 1):
            # A clip of ours, or a 16 kHz recording already in memory (l2arctic_finetune.py).
            audio, sr = (clip, 16_000) if isinstance(clip, np.ndarray) else sf.read(clip.wav, dtype="float32")
            x = scorer.fe(audio, sampling_rate=sr, return_tensors="pt").input_values.to(scorer.device)
            # CTC is not available on Apple's GPU, so there it runs on the CPU.
            ctc_device = "cpu" if scorer.device == "mps" else scorer.device
            lp = model(x).logits[0].float().log_softmax(-1).to(ctc_device)
            loss = F.ctc_loss(lp.unsqueeze(1), labels.to(ctc_device).unsqueeze(0), torch.tensor([lp.shape[0]]),
                              torch.tensor([len(labels)]), blank=scorer.blank, zero_infinity=True) / ACCUMULATE
            loss.backward()
            total += loss.item() * ACCUMULATE
            if n % ACCUMULATE == 0 or n == len(order):
                opt.step()
                opt.zero_grad()
                updates += 1
                if max_updates and updates >= max_updates:
                    return model.eval()
            if n % 200 == 0:
                print(f"  epoch {epoch + 1}, {n}/{len(order)} sentences, loss {total / n:.3f}, "
                      f"{(time.time() - start) / 60:.0f} min", flush=True)
    return model.eval()


def score_test(scorer: gop.Scorer) -> pd.DataFrame:
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    gold = set(gold_speakers())
    rows = [gop.score_clip(scorer, c, variants[c.target_word]) for c in load_clips() if c.speaker in gold]
    return pd.DataFrame([r for r in rows if r])


def summary(results: dict[str, pd.DataFrame]) -> str:
    rows = []
    for name, scores in results.items():
        df = gop.test_table(scores)
        df["pred"] = (df["gop_free"] > 0).astype(int)
        for cat, s in [("ALL", df), *df.groupby("category")]:
            rows.append({"category": cat, "model": name,
                         "BA": round(balanced_accuracy_score(s["y"], s["pred"]), 2),
                         "AUC": round(roc_auc_score(s["y"], s["gop_free"]), 2),
                         "flags": round(s["pred"].mean(), 2)})
    df = pd.DataFrame(rows)
    order = list(results)
    lines = ["# Fine-tuning the phoneme model on more of our speakers (test: human labels, 8 speakers)", "",
             "GOP (gop_free, cut-off 0) after fine-tuning on n training speakers; 0 = the original model.",
             "BA: balanced accuracy (0.50 = chance). AUC: ranking at any cut-off. flags: share marked wrong.",
             "One seeded draw of speakers per size, so small differences are within noise.", ""]
    for metric in ("BA", "AUC", "flags"):
        t = df.pivot(index="category", columns="model", values=metric)[order]
        lines += [f"## {metric}", "", t.reset_index().to_markdown(index=False), ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trial", action="store_true", help="Time 20 updates and estimate the full run")
    args = ap.parse_args()
    scorer = gop.Scorer()
    data = training_set(scorer)
    speakers = sorted({clip.speaker for clip, _ in data})
    random.Random(SEED).shuffle(speakers)
    print(f"{len(data)} training sentences from {len(speakers)} speakers, on {scorer.device}")
    if args.trial:
        start = time.time()
        fine_tune(scorer, data, max_updates=20)
        per_sentence = (time.time() - start) / (20 * ACCUMULATE)
        sentences = sum(sum(c.speaker in speakers[:n] for c, _ in data) for n in SIZES) * EPOCHS
        print(f"{per_sentence:.2f} s per sentence. Full run: about {sentences * per_sentence / 3600:.1f} h "
              f"of training, plus about {len(SIZES) * 3} min of scoring.")
        return
    results = {"0 (original)": gop.GOP_DIR / "gop_scores.csv"}
    for n in SIZES:
        out = gop.GOP_DIR / f"adapt_{n}" / "gop_scores.csv"
        if not out.exists():
            subset = [d for d in data if d[0].speaker in speakers[:n]]
            print(f"Fine-tuning on {n} speakers ({len(subset)} sentences)", flush=True)
            model = fine_tune(scorer, subset)
            out.parent.mkdir(parents=True, exist_ok=True)
            score_test(gop.Scorer(model)).to_csv(out, index=False)
            del model
        results[f"{n} speakers"] = out
    text = summary({k: pd.read_csv(v) for k, v in results.items()})
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "report_adapt.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    np.random.seed(SEED)
    main()
