from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from app.prompts.registry import PromptRegistry

WORD_PATTERN = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", re.UNICODE)


@dataclass(frozen=True, slots=True)
class OovEntry:
    word: str
    prompt_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OovReport:
    registry_version: str
    total_words: int
    unique_words: int
    oov_words: tuple[OovEntry, ...]


def normalize_words(text: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", text).upper().replace("’", "'")
    return tuple(match.group(0) for match in WORD_PATTERN.finditer(normalized))


def load_dictionary_words(path: Path) -> set[str]:
    words: set[str] = set()
    with path.open(encoding="utf-8") as dictionary:
        for line in dictionary:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                words.add(stripped.split(maxsplit=1)[0].upper())
    return words


def build_oov_report(registry: PromptRegistry, dictionary_words: set[str]) -> OovReport:
    occurrences: dict[str, set[str]] = {}
    total = 0
    for prompt in registry.enabled_prompts():
        for word in normalize_words(prompt.canonical_text):
            total += 1
            occurrences.setdefault(word, set()).add(prompt.prompt_id)
    oov = tuple(
        OovEntry(word, tuple(sorted(prompt_ids)))
        for word, prompt_ids in sorted(occurrences.items())
        if word not in dictionary_words
    )
    return OovReport(registry.version, total, len(occurrences), oov)
