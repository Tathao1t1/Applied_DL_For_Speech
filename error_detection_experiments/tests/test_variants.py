import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from variants import error_variants  # noqa: E402


def v(pron: str, category: str) -> dict[str, str]:
    return {" ".join(p): tag for p, tag in error_variants([tuple(pron.split())], category)}


def test_thunder() -> None:
    assert v("TH AH1 N D ER0", "Dental_Fricatives") == {
        "T AH1 N D ER0": "th_to_t",
        "S AH1 N D ER0": "th_to_s",
    }


def test_leg() -> None:
    assert v("L EH1 G", "Final_Voicing") == {"L EH1 K": "final_devoicing", "L EH1": "final_deletion"}


def test_street() -> None:
    out = v("S T R IY1 T", "Consonant_Clusters")
    assert out["S AH0 T R IY1 T"] == "epenthesis"
    assert out["T R IY1 T"] == "cluster_deletion"
    assert len(out) <= 5


def test_ship() -> None:
    assert v("SH IH1 P", "Tense_Lax_Vowels") == {"SH IY1 P": "tense_lax_swap"}


def test_wash() -> None:
    assert v("W AA1 SH", "Sibilants") == {"W AA1 S": "sh_to_s"}


def test_affricates() -> None:
    assert v("CH IY1 P", "Sibilants") == {"SH IY1 P": "ch_to_sh"}
    assert v("JH AA1 B", "Sibilants") == {"Z AA1 B": "jh_to_z", "CH AA1 B": "jh_devoicing"}


def test_every_canonical_form_gets_variants() -> None:
    prons = [tuple("TH ER1 D IY0".split()), tuple("TH ER1 T IY2".split())]
    got = {" ".join(p): t for p, t in error_variants(prons, "Dental_Fricatives")}
    assert got["T ER1 D IY0"] == "th_to_t"
    assert got["T ER1 T IY2"] == "th_to_t"


def test_canonical_never_returned() -> None:
    prons = [tuple("R IY1 D".split()), tuple("R IH1 D".split())]
    assert all(p not in prons for p, _ in error_variants(prons, "Tense_Lax_Vowels"))


def test_missing_final_sound_is_an_error_even_if_the_dictionary_lists_it() -> None:
    from variants import drop_error_forms

    road = [("R", "OW1", "D"), ("R", "OW1")]
    kept = drop_error_forms(road, "Final_Voicing")
    assert kept == [("R", "OW1", "D")]
    assert (("R", "OW1"), "final_deletion") in error_variants(kept, "Final_Voicing")
    # A dropped r is an accent, not a final-voicing error, and other categories keep casual forms.
    cars = [("K", "AA1", "R", "Z"), ("K", "AA1", "Z")]
    assert drop_error_forms(cars, "Final_Voicing") == cars
    assert drop_error_forms(road, "Tense_Lax_Vowels") == road
