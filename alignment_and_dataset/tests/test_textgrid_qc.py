from __future__ import annotations

from pathlib import Path

import pytest

from app.alignment.qc import reconcile_counts, validate_alignment
from app.alignment.schema import ParsedAlignment, PhoneInterval, WordInterval
from app.alignment.textgrid_parser import parse_textgrid, split_phone_label
from app.core.errors import (
    AlignmentQcError,
    BoundaryInvalidError,
    PhoneTierMissingError,
    TextGridParseError,
    WordTierMissingError,
)

FIXTURES = Path(__file__).parents[1] / "test_fixtures"


def test_phone_stress_normalization_preserves_raw() -> None:
    assert split_phone_label("IH1") == ("IH", 1)
    assert split_phone_label("TH") == ("TH", None)
    assert split_phone_label("SIL") == ("SIL", None)


def test_parse_words_phones_and_stress() -> None:
    parsed = parse_textgrid(
        FIXTURES / "valid.TextGrid",
        word_tier_aliases=("words",),
        phone_tier_aliases=("phones",),
    )
    assert parsed.words[0].word == "think"
    assert parsed.words[0].duration_seconds == 1.0
    assert [phone.phone_raw for phone in parsed.phones] == ["TH", "IH1", "NG"]
    assert parsed.phones[1].phone_base == "IH"
    assert parsed.phones[1].stress == 1


def test_parser_rejects_corrupt_and_missing_tiers(tmp_path: Path) -> None:
    corrupt = tmp_path / "corrupt.TextGrid"
    corrupt.write_text("not a textgrid")
    with pytest.raises(TextGridParseError):
        parse_textgrid(corrupt, word_tier_aliases=("words",), phone_tier_aliases=("phones",))
    content = (FIXTURES / "valid.TextGrid").read_text()
    no_words = tmp_path / "no-words.TextGrid"
    no_words.write_text(content.replace('name = "words"', 'name = "other"'))
    with pytest.raises(WordTierMissingError):
        parse_textgrid(no_words, word_tier_aliases=("words",), phone_tier_aliases=("phones",))
    no_phones = tmp_path / "no-phones.TextGrid"
    no_phones.write_text(content.replace('name = "phones"', 'name = "other"'))
    with pytest.raises(PhoneTierMissingError):
        parse_textgrid(no_phones, word_tier_aliases=("words",), phone_tier_aliases=("phones",))


def _alignment(start: float = 0.0, end: float = 1.0) -> ParsedAlignment:
    duration = end - start
    return ParsedAlignment(
        (WordInterval("test", start, end, duration),),
        (PhoneInterval("T", "T", None, start, end, duration),),
    )


@pytest.mark.parametrize(
    "alignment",
    [_alignment(-0.1, 0.5), _alignment(0.7, 0.5), _alignment(0.0, 1.2)],
)
def test_boundary_qc_rejects_invalid_times(alignment: ParsedAlignment) -> None:
    with pytest.raises(BoundaryInvalidError):
        validate_alignment(alignment, audio_duration=1.0, tolerance=0.001)


def test_ordering_and_overlap_are_rejected() -> None:
    alignment = ParsedAlignment(
        (
            WordInterval("one", 0.5, 0.8, 0.3),
            WordInterval("two", 0.4, 1.0, 0.6),
        ),
        (PhoneInterval("T", "T", None, 0.0, 1.0, 1.0),),
    )
    with pytest.raises(BoundaryInvalidError):
        validate_alignment(alignment, audio_duration=1.0, tolerance=0.001)


def test_empty_alignment_fails_qc() -> None:
    with pytest.raises(AlignmentQcError):
        validate_alignment(ParsedAlignment((), ()), audio_duration=1.0, tolerance=0.001)


def test_corpus_accounting_never_silently_loses_recordings() -> None:
    assert reconcile_counts(10, 9, 1)["needs_review"] == 1
    with pytest.raises(AlignmentQcError):
        reconcile_counts(10, 9, 0)
