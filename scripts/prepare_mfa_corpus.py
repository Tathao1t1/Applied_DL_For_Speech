#!/usr/bin/env python3
"""Slice recorded prompt blocks into an MFA-ready corpus for pilot alignment trials.

Reads speaker-organized block recordings (<recordings>/<speaker_id>/<block>.wav + .json, as
written by upload_server/scripts/sync_to_gdrive.py) and writes one 16 kHz mono PCM16 WAV plus one
.lab transcript per prompt window:

    <out>/<speaker_id>/<speaker_id>_<block_id>_<prompt_id>.wav
    <out>/<speaker_id>/<speaker_id>_<block_id>_<prompt_id>.lab

This is an exploratory shortcut around the Phase 3/4 database path. It does not register
anything and its output is not a production alignment batch.
"""

from __future__ import annotations

import argparse
import json
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

TARGET_RATE = 16_000


def load_prompt_texts(corpus_path: Path) -> dict[str, str]:
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    return {
        prompt["prompt_id"]: prompt["text"]
        for speaker in corpus["speakers"].values()
        for block in speaker["blocks"]
        for prompt in block["prompts"]
    }


def latest_attempts(speaker_dir: Path) -> list[tuple[Path, dict]]:
    """Returns one (wav, metadata) pair per block, keeping the highest attempt number."""
    latest: dict[str, tuple[int, Path, dict]] = {}
    for json_file in sorted(speaker_dir.glob("*.json")):
        wav_file = json_file.with_suffix(".wav")
        if not wav_file.is_file():
            continue
        metadata = json.loads(json_file.read_text(encoding="utf-8"))
        block_id = str(metadata["block_id"])
        attempt = int(metadata.get("block_attempt_number") or 1)
        if block_id not in latest or attempt > latest[block_id][0]:
            latest[block_id] = (attempt, wav_file, metadata)
    return [(wav, metadata) for _, wav, metadata in latest.values()]


def to_pcm16_16k(samples: np.ndarray, source_rate: int) -> np.ndarray:
    # Same resampler and quantization contract as the Phase 3 worker.
    divisor = gcd(source_rate, TARGET_RATE)
    if source_rate != TARGET_RATE:
        samples = resample_poly(
            samples, TARGET_RATE // divisor, source_rate // divisor, window=("kaiser", 5.0)
        )
    return np.clip(np.rint(np.clip(samples, -1.0, 1.0) * 32767), -32768, 32767).astype(np.int16)


def slice_block(
    wav_file: Path, metadata: dict, texts: dict[str, str], out_dir: Path, speaker_id: str
) -> int:
    samples, rate = sf.read(wav_file, dtype="float32", always_2d=False)
    if samples.ndim != 1:
        raise ValueError(f"{wav_file} is not mono")
    speaker_dir = out_dir / speaker_id
    speaker_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    for window in metadata["prompt_windows"]:
        prompt_id = window["prompt_id"]
        if prompt_id not in texts:
            print(f"SKIP {speaker_id} {prompt_id}: not in corpus script")
            continue
        # Use the whole window, not only the READ phase: speakers often run past read_end_ms.
        start = round(window["start_ms"] * rate / 1000)
        end = round(window["end_ms"] * rate / 1000)
        stem = f"{speaker_id}_{metadata['block_id']}_{prompt_id}"
        sf.write(
            speaker_dir / f"{stem}.wav",
            to_pcm16_16k(samples[start:end], rate),
            TARGET_RATE,
            subtype="PCM_16",
        )
        (speaker_dir / f"{stem}.lab").write_text(texts[prompt_id] + "\n", encoding="utf-8")
        written += 1
    return written


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recordings", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--corpus-script",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "recorder_website" / "src" / "data" / "master_corpus_script.json",
    )
    parser.add_argument("--speakers", nargs="*", help="Speaker IDs to include (default: all)")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    texts = load_prompt_texts(args.corpus_script)
    total = 0
    for speaker_dir in sorted(p for p in args.recordings.iterdir() if p.is_dir()):
        if args.speakers and speaker_dir.name not in args.speakers:
            continue
        for wav_file, metadata in latest_attempts(speaker_dir):
            # The folder name is the speaker: two people once recorded under SPK_001, and the
            # second one's blocks live in SPK_001_B although their metadata still says SPK_001.
            count = slice_block(wav_file, metadata, texts, args.out, speaker_dir.name)
            print(f"{speaker_dir.name} {metadata['block_id']}: {count} utterances")
            total += count
    print(f"Wrote {total} utterances to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
