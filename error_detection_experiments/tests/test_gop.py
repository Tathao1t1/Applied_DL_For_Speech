import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gop  # noqa: E402


def test_every_english_sound_has_a_model_symbol_and_schwa_differs() -> None:
    assert gop.token("AH0") == "ə" and gop.token("AH1") == "ʌ" and gop.token("IY0") == "i" and gop.token("IY1") == "iː"


def test_free_changes_cover_swap_drop_and_schwa() -> None:
    pron = ["TH", "IH1", "NG", "K"]
    changes = gop.free_changes(pron, [0])
    assert ("T", "IH1", "NG", "K") in changes and ("F", "IH1", "NG", "K") in changes
    assert ("IH1", "NG", "K") in changes
    assert ("AH0", "TH", "IH1", "NG", "K") in changes and ("TH", "AH0", "IH1", "NG", "K") in changes
    assert tuple(pron) not in changes


def test_self_training_keeps_a_balanced_confident_share():
    import pandas as pd

    from self_train import choose
    scores = pd.DataFrame({"category": ["A"] * 10 + ["B"] * 10,
                           "gop_free": [5, 4, 3, -1, -2, -3, -4, -5, -6, -7] + [1, -1, -2, -3, -4, -5, -6, -7, -8, -9]})
    kept = choose(scores, 0.4)
    a, b = kept[kept["category"] == "A"], kept[kept["category"] == "B"]
    assert sorted(a["gop_free"]) == [-7, -6, 4, 5]          # 2 most confident of each side
    assert len(b) == 4 and (b["gop_free"] > 0).sum() == 1   # only one "wrong" exists: the rest from "correct"
