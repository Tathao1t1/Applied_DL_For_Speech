from pathlib import Path

from app.prompts.registry import PromptRegistry
from app.prompts.vocabulary import build_oov_report, load_dictionary_words, normalize_words


def test_normalization_is_explicit() -> None:
    assert normalize_words("This isn't naïve—really.") == ("THIS", "ISN'T", "NAÏVE", "REALLY")


def test_oov_report_maps_words_to_prompts(registry: PromptRegistry) -> None:
    report = build_oov_report(registry, {"THIS", "IS", "A"})
    assert report.total_words == 4
    assert report.unique_words == 4
    assert [(entry.word, entry.prompt_ids) for entry in report.oov_words] == [
        ("TEST", ("TEST_001",))
    ]


def test_dictionary_loader_uses_headwords(tmp_path: Path) -> None:
    path = tmp_path / "dictionary.dict"
    path.write_text("TEST T EH1 S T\nWORD(2) W ER1 D\n# comment\n")
    assert load_dictionary_words(path) == {"TEST", "WORD(2)"}
