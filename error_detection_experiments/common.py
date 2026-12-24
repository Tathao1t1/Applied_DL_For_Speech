"""Shared paths and helpers for the pilot fine-tuning trial."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("CAPT_WORK", Path.home() / "CAPT_work" / "pilot_v1"))
CLIPS = WORK / "clips"
MFA_OUT = WORK / "mfa_out"
PRELABELS = WORK / "prelabels"
LABELS = WORK / "labels"
# The settled test labels. CAPT_HUMAN_LABELS picks another file in labels/, e.g. human_labels_agreed.csv.
HUMAN_LABELS = LABELS / os.environ.get("CAPT_HUMAN_LABELS", "human_labels.csv")
FEATURES = WORK / "features"
RESULTS = WORK / "results"
SNAPSHOT = WORK / "snapshot.csv"
RECORDINGS = WORK / "recordings"
GOLD_FILE = WORK / "gold_speakers.txt"
CORPUS_SCRIPT = REPO / "recorder_website" / "src" / "data" / "master_corpus_script.json"
BASE_DICT = Path.home() / "Documents" / "MFA" / "pretrained_models" / "dictionary" / "english_us_arpa.dict"
CUSTOM_DICT = WORK / "custom.dict"
VARIANTS_JSON = WORK / "variants.json"

CLIP_STEM = re.compile(r"^(?P<speaker>SPK_[A-Z0-9_]+?)_(?P<block>BLK_\d{3})_(?P<prompt>(?:P|DEMO)_\d+)$")


@dataclass(frozen=True)
class Clip:
    stem: str
    speaker: str
    block: str
    prompt_id: str
    text: str
    target_word: str
    category: str

    @property
    def wav(self) -> Path:
        return CLIPS / self.speaker / f"{self.stem}.wav"

    @property
    def textgrid(self) -> Path:
        return MFA_OUT / self.speaker / f"{self.stem}.TextGrid"


def gold_speakers() -> list[str]:
    """Test speakers of this work folder; pilot_v1 predates the file and used SPK_001 and SPK_031."""
    if GOLD_FILE.exists():
        return GOLD_FILE.read_text(encoding="utf-8").split()
    return ["SPK_001", "SPK_031"]


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def prompt_index() -> dict[str, dict]:
    corpus = json.loads(CORPUS_SCRIPT.read_text(encoding="utf-8"))
    return {
        p["prompt_id"]: p
        for speaker in corpus["speakers"].values()
        for block in speaker["blocks"]
        for p in block["prompts"]
    }


def load_clips() -> list[Clip]:
    prompts = prompt_index()
    clips = []
    for wav in sorted(CLIPS.glob("*/*.wav")):
        m = CLIP_STEM.match(wav.stem)
        if not m:
            raise ValueError(f"Unexpected clip name {wav.name}")
        p = prompts[m["prompt"]]
        clips.append(Clip(wav.stem, m["speaker"], m["block"], m["prompt"], p["text"],
                          p["target_word"].lower(), p["category"]))
    return clips


def read_base_dict() -> dict[str, list[tuple[str, ...]]]:
    """word -> pronunciations, most probable first."""
    entries: dict[str, list[tuple[float, tuple[str, ...]]]] = {}
    for line in BASE_DICT.read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) < 2:
            continue
        word, phones = cols[0], tuple(cols[-1].split())
        prob = float(cols[1]) if len(cols) == 6 else 1.0
        entries.setdefault(word, []).append((prob, phones))
    return {w: [p for _, p in sorted(v, key=lambda x: -x[0])] for w, v in entries.items()}
