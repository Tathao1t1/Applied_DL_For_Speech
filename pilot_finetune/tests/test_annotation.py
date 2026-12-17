import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agreement  # noqa: E402
import annotate  # noqa: E402
import make_review  # noqa: E402
import snapshot  # noqa: E402
from variants import RULES  # noqa: E402


def labels(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame([{
        "stem": stem, "speaker": "SPK_1", "prompt_id": "P_1", "category": cat, "target_word": "w",
        "human_label": lab, "note": "",
        "human_binary": lab if lab in ("correct", "unusable") else "error"} for stem, cat, lab in rows])


# ---------------------------------------------------------------- snapshot

def test_demo_pilot_and_excluded_folders_are_skipped() -> None:
    keep = [f for f in ("SPK_001", "SPK_001_B", "SPK_DEMO_001", "SPK_PILOT_001", "_EXCLUDED") if snapshot.is_study_speaker(f)]
    assert keep == ["SPK_001", "SPK_001_B"]


def test_clipping_matches_the_recorder() -> None:
    assert snapshot.clipping_level(23, 9, 1000) == "NONE"
    assert snapshot.clipping_level(24, 3, 4_800_000) == "MILD"
    assert snapshot.clipping_level(4_800, 3, 4_800_000) == "SEVERE"


def blocks(speaker: str, first_prompt: int, n: int = 6, qc: str = "PASS", rate: int = 48_000, clip: str = "NONE") -> list[dict]:
    return [{"speaker": speaker, "block_id": f"BLK_{i}", "prompt_ids": f"P_{first_prompt + i}", "qc_class": qc,
             "sample_rate": rate, "clipping": clip} for i in range(n)]


def test_gold_pool_rules() -> None:
    df = pd.DataFrame(
        blocks("OK", 0) + blocks("OK_WARN", 10, qc="WARNING") + blocks("PARTIAL", 20, n=3)
        + blocks("SAME_1", 30) + blocks("SAME_2", 30) + blocks("LOW_RATE", 40, rate=16_000)
        + blocks("CLIPPED", 50, clip="SEVERE") + blocks("SPK_021", 60))
    assert snapshot.eligible_for_gold(df) == {"PASS": ["OK"], "WARNING": ["OK_WARN"]}


def test_gold_pick_is_repeatable() -> None:
    pool = {"PASS": [f"P{i}" for i in range(15)], "WARNING": [f"W{i}" for i in range(8)]}
    gold = snapshot.pick_gold(pool)
    assert gold == snapshot.pick_gold(pool)
    assert (sum(s[0] == "P" for s in gold), sum(s[0] == "W" for s in gold)) == (5, 3)


# ---------------------------------------------------------------- agreement

def test_kappa_on_a_known_example() -> None:
    # 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no -> observed 0.7, expected 0.5, kappa 0.4
    a = pd.Series(["y"] * 25 + ["n"] * 25)
    b = pd.Series(["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15)
    assert agreement.kappa(a, b) == pytest.approx(0.4)


def test_error_type_mismatch_needs_no_settling() -> None:
    both = agreement.pair(labels([("s1", "X", "th_to_t"), ("s2", "X", "correct"), ("s3", "X", "unusable")]),
                          labels([("s1", "X", "th_to_s"), ("s2", "X", "correct"), ("s3", "X", "correct")]))
    row = agreement.table(both).iloc[0]
    assert (row["kappa"], row["same_error_type"], row["both_usable"], row["only_one_said_unusable"]) == (1.0, 0.0, 2, 1)
    assert list(agreement.disagreements(both)["stem"]) == ["s3"]
    out = agreement.merge(both, labels([("s3", "X", "correct")])).set_index("stem")
    assert (out.loc["s1", "human_binary"], out.loc["s1", "human_label"]) == ("error", "wrong_types_differ")


def test_merge_uses_settled_labels_and_refuses_open_ones() -> None:
    both = agreement.pair(labels([("s1", "X", "th_to_t"), ("s2", "X", "correct")]),
                          labels([("s1", "X", "correct"), ("s2", "X", "correct")]))
    with pytest.raises(SystemExit):
        agreement.merge(both, labels([("s2", "X", "correct")]))
    out = agreement.merge(both, labels([("s1", "X", "th_to_t")])).set_index("stem")
    assert (out.loc["s1", "human_binary"], out.loc["s1", "source"]) == ("error", "adjudicated")
    assert (out.loc["s2", "human_binary"], out.loc["s2", "source"]) == ("correct", "both")


def test_advisor_decides_what_a_and_b_sent_on() -> None:
    both = agreement.pair(labels([("s1", "X", "th_to_t"), ("s2", "X", "correct"), ("s3", "X", "correct")]),
                          labels([("s1", "X", "correct"), ("s2", "X", "th_to_t"), ("s3", "X", "correct")]))
    settled = labels([("s1", "X", "correct"), ("s2", "X", "th_to_t")])
    settled.loc[1, "note"] = "[ask advisor] airflow?"
    with pytest.raises(SystemExit):
        agreement.merge(both, settled)
    out = agreement.merge(both, settled, labels([("s2", "X", "correct")])).set_index("stem")
    assert list(out["source"]) == ["adjudicated", "advisor", "both"]
    assert out.loc["s2", "human_binary"] == "correct"


def test_settling_summary_counts_sides_and_keeps_notes() -> None:
    both = agreement.pair(labels([("s1", "X", "th_to_t"), ("s2", "X", "correct"), ("s3", "Y", "correct")]),
                          labels([("s1", "X", "correct"), ("s2", "X", "th_to_t"), ("s3", "Y", "unusable")]))
    settled = labels([("s1", "X", "correct"), ("s2", "X", "correct"), ("s3", "Y", "th_to_t")])
    settled.loc[0, "note"] = "weak airflow still counts"
    settled.loc[2, "note"] = "[ask advisor]"
    text = agreement.settling_summary(both, settled)
    assert "| ALL        |         3 |           1 |           1 |         1 |                 1 |" in text
    assert "- w: weak airflow still counts" in text and "[ask advisor]" not in text.split("## Notes")[1]


# ---------------------------------------------------------------- blind page

VARIANTS = {"think": {"canonical": ["TH IH1 NG K"], "errors": [["T IH1 NG K", "th_to_t"], ["S IH1 NG K", "th_to_s"]]}}


def prelabels(n: int) -> pd.DataFrame:
    return pd.DataFrame([{
        "stem": f"s{i}", "speaker": "SPK_1", "prompt_id": f"P_{i}", "category": "Dental_Fricatives",
        "target_word": "think", "text": "I think so.", "start": "", "end": "", "mfa_label": "SECRET",
        "pm_label": "SECRET", "al_label": "SECRET", "vote_label": "SECRET", "vote_strength": "SECRET"} for i in range(n)])


def test_blind_items_hide_tools_and_differ_in_order() -> None:
    a, b = (make_review.blind_items(prelabels(30), VARIANTS, seed) for seed in ("A", "B"))
    assert "SECRET" not in str(a)
    assert [i["stem"] for i in a] != [i["stem"] for i in b]
    assert sorted(i["stem"] for i in a) == sorted(i["stem"] for i in b)
    assert a[0]["errors"] == [["th_to_t", "th → t", ["tɪŋk"]], ["th_to_s", "th → s", ["sɪŋk"]],
                              *[[t, n, []] for t, n in make_review.HEARD_ONLY["Dental_Fricatives"].items()]]


def test_every_error_tag_has_a_readable_name() -> None:
    phones = ["S", "TH", "DH", "IH1", "SH", "Z", "ZH", "CH", "JH", "D", "S"]
    tags = {tag for rule in RULES.values() for _, tag in rule(phones)}
    assert tags <= set(make_review.TAG_NAMES)


def test_categories_stay_together_with_different_orders() -> None:
    df = pd.concat([prelabels(12).assign(category=c, stem=lambda d, c=c: c + d["stem"]) for c in RULES])
    orders = []
    for seed in ("A", "B"):
        cats = [i["category"] for i in make_review.blind_items(df, VARIANTS, seed)]
        runs = [c for i, c in enumerate(cats) if i == 0 or cats[i - 1] != c]
        assert len(runs) == 5
        orders.append(runs)
    assert orders[0] != orders[1]


def test_tool_only_pronunciations_are_not_shown() -> None:
    variants = {"think": {"canonical": ["TH IH1 NG K", "TH IH1 NG"], "errors": []}}
    assert make_review.blind_items(prelabels(1), variants, "A")[0]["ipa"] == [["θ", True], ["ɪ", False], ["ŋ", False], ["k", False]]


def test_page_rules_come_from_the_guideline() -> None:
    rules = make_review.guideline_rules(make_review.GUIDELINE.read_text(encoding="utf-8"))
    assert set(rules) == {*make_review.RULE_SECTIONS, "general"}
    assert "<table>" in rules["Sibilants"] and "Accent is not an error" in rules["general"]


def test_listening_gain_evens_out_speakers_without_clipping() -> None:
    tone = np.sin(np.linspace(0, 2000, 16_000)).astype("float32")
    quiet, loud = tone * 0.005, tone * 0.5
    a, b = (x * make_review.listening_gain(x, 16_000) for x in (quiet, loud))
    assert np.abs(a).max() == pytest.approx(np.abs(b).max(), rel=0.01)
    click = quiet.copy()
    click[100] = 0.9
    assert np.abs(click * make_review.listening_gain(click, 16_000)).max() <= 0.971
    assert make_review.listening_gain(np.zeros(16_000, dtype="float32"), 16_000) == 1.0


# ---------------------------------------------------------------- annotate.py

def export(path: Path, stems: list[str], annotator: str = "A", label: str = "correct") -> None:
    pd.DataFrame([{"stem": s, "annotator": annotator, "human_label": label} for s in stems]).to_csv(path, index=False)


def test_collect_takes_only_finished_files_and_never_replaces_them(tmp_path, monkeypatch) -> None:
    downloads, saved = tmp_path / "Downloads", tmp_path / "labels"
    downloads.mkdir()
    monkeypatch.setattr(annotate, "LABELS", saved)
    folders, expected = [saved, downloads], {"s1", "s2"}
    export(downloads / "human_A.csv", ["s1"])
    assert not annotate.collect("human_A", "A", expected, folders)
    export(downloads / "human_A (1).csv", ["s1", "s2"], annotator="B")
    assert not annotate.collect("human_A", "A", expected, folders)
    export(downloads / "human_A (2).csv", ["s1", "s2"])
    assert annotate.collect("human_A", "A", expected, folders)
    export(downloads / "human_A (3).csv", ["s1", "s2"], label="unusable")
    assert annotate.collect("human_A", "A", expected, folders)
    assert set(pd.read_csv(saved / "human_A.csv")["human_label"]) == {"correct"}


def test_practice_rounds_never_share_sentences_or_use_test_speakers(monkeypatch) -> None:
    monkeypatch.setattr(make_review, "gold_speakers", lambda: ["GOLD"])
    df = pd.DataFrame([{"stem": f"{c}{i}", "category": c, "speaker": "GOLD" if i < 10 else "SPK_1"}
                       for c in "VWXYZ" for i in range(60)])
    rounds = [make_review.practice_sample(df, n) for n in (1, 2, 3)]
    assert [len(r) for r in rounds] == [40, 40, 40]
    assert pd.concat(rounds)["stem"].is_unique
    assert "GOLD" not in set(pd.concat(rounds)["speaker"])


@pytest.mark.parametrize(("pron", "category", "expected"), [
    ("M AH0 S AA1 ZH", "Sibilants", ["s, in the middle", "zh as in measure, at the end"]),
    ("K OW1 L D", "Final_Voicing", ["d, at the end"]),
    ("P L AE1 N T", "Consonant_Clusters", ["p + l, at the start", "n + t, at the end"]),
    ("M AH1 DH ER0", "Dental_Fricatives", ["th as in this, in the middle"]),
    ("SH IY1 P", "Tense_Lax_Vowels", ["long ee as in sheep, in the middle"]),
])
def test_page_names_the_target_sound(pron: str, category: str, expected: list[str]) -> None:
    assert make_review.target_sounds(pron.split(), category)[0] == expected
