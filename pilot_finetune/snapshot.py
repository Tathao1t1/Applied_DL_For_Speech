"""Step 0: freeze which recordings belong to this corpus version and pick the test speakers.

Writes to CAPT_WORK, and refuses to overwrite:
  snapshot.csv        one row per block (latest attempt) with hash, sample rate, QC and clipping
  recordings/         links to exactly those files, the input for scripts/prepare_mfa_corpus.py
  gold_speakers.txt   the speakers whose sentences people label; never used for training

The speaker is the folder name, not the metadata speaker_id: several IDs were used by more than
one person, and the extra people live in SPK_xxx_B/_C/_D folders.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

import pandas as pd

from common import GOLD_FILE, RECORDINGS, REPO, SNAPSHOT, WORK

sys.path.insert(0, str(REPO / "scripts"))
from prepare_mfa_corpus import latest_attempts  # noqa: E402

BLOCKS_PER_SPEAKER = 6
GOLD_MIX = {"PASS": 5, "WARNING": 3}
SEED = 20261212
# Same rule as classifyBlockClipping in Recording_pipeline/src/audio/qc.ts.
CLIP_MIN_SAMPLES, CLIP_MIN_RUN, CLIP_SEVERE_RATIO = 24, 3, 0.001
# Kept in training but not eligible as test speakers.
NOT_GOLD = {"SPK_021": "a block from 25 Nov may be another person, so the sentences may be shared"}


def is_study_speaker(folder: str) -> bool:
    return folder.startswith("SPK_") and not folder.startswith(("SPK_DEMO_", "SPK_PILOT_"))


def clipping_level(near_clip: int, max_run: int, total_samples: int) -> str:
    if near_clip < CLIP_MIN_SAMPLES or max_run < CLIP_MIN_RUN:
        return "NONE"
    return "SEVERE" if near_clip / max(total_samples, 1) >= CLIP_SEVERE_RATIO else "MILD"


def collect(recordings: Path) -> pd.DataFrame:
    rows = []
    for folder in sorted(p for p in recordings.iterdir() if p.is_dir() and is_study_speaker(p.name)):
        for wav, meta in latest_attempts(folder):
            audio, qc, cap = meta["audio"], meta["calibration_qc"], meta["capture_metrics"]
            samples = int(audio["sample_rate"] * audio["duration_ms"] / 1000)
            rows.append({
                "speaker": folder.name, "metadata_speaker_id": meta["speaker_id"],
                "block_id": meta["block_id"], "attempt": meta["block_attempt_number"],
                "recording_id": meta["recording_id"], "sha256": audio["sha256"],
                "sample_rate": audio["sample_rate"], "platform": meta["client_device"]["platform_hint"],
                "qc_class": qc["overall_qc_class"], "noise_rms_dbfs": round(qc["noise_rms_dbfs"], 1),
                "snr_db": round(qc["snr_db"], 1),
                "clipping": clipping_level(cap["near_clip_sample_count"], cap["max_near_clip_run"], samples),
                "prompt_ids": " ".join(w["prompt_id"] for w in meta["prompt_windows"]),
                "wav": str(wav),
            })
    return pd.DataFrame(rows).sort_values(["speaker", "block_id"]).reset_index(drop=True)


def eligible_for_gold(df: pd.DataFrame) -> dict[str, list[str]]:
    """Complete speakers with their own sentences, full-band audio and no severe clipping, by QC class."""
    readers: dict[str, set[str]] = {}
    for speaker, ids in zip(df["speaker"], df["prompt_ids"], strict=True):
        for pid in ids.split():
            readers.setdefault(pid, set()).add(speaker)
    shared = {s for group in readers.values() if len(group) > 1 for s in group}
    pool: dict[str, list[str]] = {"PASS": [], "WARNING": []}
    for speaker, s in df.groupby("speaker"):
        if (s["block_id"].nunique() == BLOCKS_PER_SPEAKER and speaker not in shared
                and speaker not in NOT_GOLD and (s["sample_rate"] >= 44_100).all()
                and not (s["clipping"] == "SEVERE").any()):
            pool["WARNING" if (s["qc_class"] == "WARNING").any() else "PASS"].append(str(speaker))
    return {k: sorted(v) for k, v in pool.items()}


def pick_gold(pool: dict[str, list[str]], mix: dict[str, int] = GOLD_MIX, seed: int = SEED) -> list[str]:
    rng = random.Random(seed)
    return sorted(s for qc, n in mix.items() for s in rng.sample(pool[qc], n))


def verify_hashes(df: pd.DataFrame) -> None:
    for r in df.itertuples():
        with open(r.wav, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != r.sha256:
                raise SystemExit(f"Hash mismatch, file is damaged or not fully downloaded: {r.wav}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--recordings", type=Path, required=True, help="CAPT_Recordings folder")
    args = ap.parse_args()
    for path in (SNAPSHOT, GOLD_FILE, RECORDINGS):
        if path.exists():
            raise SystemExit(f"{path} already exists. A snapshot is frozen; use a new CAPT_WORK for a new version.")
    df = collect(args.recordings)
    verify_hashes(df)
    pool = eligible_for_gold(df)
    gold = pick_gold(pool)
    df["split"] = df["speaker"].isin(gold).map({True: "gold", False: "train"})

    WORK.mkdir(parents=True, exist_ok=True)
    for r in df.itertuples():
        folder = RECORDINGS / r.speaker
        folder.mkdir(parents=True, exist_ok=True)
        for src in (Path(r.wav), Path(r.wav).with_suffix(".json")):
            (folder / src.name).symlink_to(src)
    df.to_csv(SNAPSHOT, index=False)
    GOLD_FILE.write_text("\n".join(gold) + "\n", encoding="utf-8")
    (WORK / "snapshot_info.json").write_text(json.dumps(
        {"seed": SEED, "gold_mix": GOLD_MIX, "pool": pool, "not_gold": NOT_GOLD}, indent=1), encoding="utf-8")

    print(f"{df['speaker'].nunique()} speakers, {len(df)} blocks, {df['prompt_ids'].str.split().str.len().sum()} sentences")
    print(f"gold pool: {len(pool['PASS'])} PASS, {len(pool['WARNING'])} WARNING -> {', '.join(gold)}")
    odd = df[(df["sample_rate"] < 44_100) | (df["clipping"] != "NONE")]
    print("flagged (kept):\n" + odd[["speaker", "block_id", "sample_rate", "clipping", "split"]].to_string(index=False))


if __name__ == "__main__":
    main()
