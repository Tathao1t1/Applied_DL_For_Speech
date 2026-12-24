import pandas as pd

import annotate_more as am


def test_plan_keeps_test_speakers_out_and_fills_batches(monkeypatch):
    monkeypatch.setattr(am, "gold_speakers", lambda: ["T1", "T2"])
    pre = pd.DataFrame({"speaker": ["T1", "T2"] + [f"S{i}" for i in range(10)]})
    plan = am.make_plan(pre, 4)
    assert set(plan["speaker"]) == {f"S{i}" for i in range(10)}
    assert plan["batch"].value_counts().sort_index().tolist() == [4, 4, 2]
    assert plan.equals(am.make_plan(pre, 4))


def test_check_items_differ_between_batches_and_skip_unusable():
    rows = [{"stem": f"{c}{i}", "category": c, "human_binary": "unusable" if i == 0 else "correct"}
            for c in "ABCDE" for i in range(12)]
    settled = pd.DataFrame(rows)
    one, two = am.check_items(settled, 1), am.check_items(settled, 2)
    assert len(one) == len(two) == 20
    assert not set(one["stem"]) & set(two["stem"])
    assert "unusable" not in set(one["human_binary"]) | set(two["human_binary"])
