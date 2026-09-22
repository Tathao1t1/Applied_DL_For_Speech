from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from praatio import textgrid

from app.alignment.schema import ParsedAlignment, PhoneInterval, WordInterval
from app.core.errors import (
    PhoneTierMissingError,
    TextGridParseError,
    WordTierMissingError,
)

STRESS_PATTERN = re.compile(r"^(?P<base>.+?)(?P<stress>[012])$")


def split_phone_label(label: str) -> tuple[str, int | None]:
    match = STRESS_PATTERN.fullmatch(label)
    if match is None:
        return label, None
    return match.group("base"), int(match.group("stress"))


def _tier_name(available: tuple[str, ...], aliases: tuple[str, ...]) -> str | None:
    lowered = {name.lower(): name for name in available}
    for alias in aliases:
        if alias.lower() in lowered:
            return lowered[alias.lower()]
    return None


def _entry_values(entry: Any) -> tuple[float, float, str]:
    return float(entry.start), float(entry.end), str(entry.label)


def parse_textgrid(
    path: Path,
    *,
    word_tier_aliases: tuple[str, ...],
    phone_tier_aliases: tuple[str, ...],
) -> ParsedAlignment:
    try:
        grid = textgrid.openTextgrid(str(path), includeEmptyIntervals=True)
    except Exception as exc:
        raise TextGridParseError() from exc
    available = tuple(grid.tierNames)
    word_name = _tier_name(available, word_tier_aliases)
    if word_name is None:
        raise WordTierMissingError()
    phone_name = _tier_name(available, phone_tier_aliases)
    if phone_name is None:
        raise PhoneTierMissingError()
    try:
        word_entries = grid.getTier(word_name).entries
        phone_entries = grid.getTier(phone_name).entries
        words = tuple(
            WordInterval(label, start, end, end - start)
            for entry in word_entries
            for start, end, label in [_entry_values(entry)]
            if label.strip()
        )
        phones_list: list[PhoneInterval] = []
        for entry in phone_entries:
            start, end, label = _entry_values(entry)
            if not label.strip():
                continue
            base, stress = split_phone_label(label)
            phones_list.append(PhoneInterval(label, base, stress, start, end, end - start))
    except (AttributeError, TypeError, ValueError) as exc:
        raise TextGridParseError() from exc
    return ParsedAlignment(words=words, phones=tuple(phones_list))
