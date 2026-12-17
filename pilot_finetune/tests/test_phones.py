import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phones import arpa_to_ipa, distance, normalize, to_phones  # noqa: E402


def test_allosaurus_tokens_merge() -> None:
    assert to_phones(["t̠", "ʃ", "iː", "p"]) == ["tʃ", "i", "p"]
    assert to_phones(["a", "ɪ", "ʔ", "d̠", "ʒ"]) == ["aɪ", "dʒ"]


def test_arpa_to_ipa() -> None:
    assert arpa_to_ipa(["TH", "AH1", "N", "D", "ER0"]) == ["θ", "ʌ", "n", "d", "ɚ"]
    assert arpa_to_ipa(["AH0"]) == ["ə"]


def test_normalize() -> None:
    assert normalize("iː") == ["i"]
    assert normalize("ɑːɹ") == ["ɑ", "ɹ"]
    assert normalize("ʔ") == []


def test_distance_ignores_padding_phones() -> None:
    heard = ["ə", "t", "ɪ", "k", "s"]  # "a" | "tick" | "s", padding on both sides
    assert distance(["t", "ɪ", "k"], heard, 1, 1) == 0
    assert distance(["θ", "ɪ", "k"], heard, 1, 1) == 1
    assert distance(["t", "ɪ", "k"], heard) == 2  # no padding: the extra phones count


def test_deletion_variant_cannot_hide_inside_word() -> None:
    heard = ["l", "ɛ", "ɡ"]  # "leg" fully inside the word span
    assert distance(["l", "ɛ", "ɡ"], heard) == 0
    assert distance(["l", "ɛ"], heard) == 1


def test_vowel_substitution_is_cheaper() -> None:
    assert distance(["ʃ", "ɪ", "p"], ["ʃ", "i", "p"]) == 0.5
