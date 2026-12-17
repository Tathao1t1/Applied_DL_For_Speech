import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vote import majority  # noqa: E402


def test_unanimous() -> None:
    assert majority(["correct", "correct", "correct"]) == ("correct", "3-0", "")
    assert majority(["th_to_t", "th_to_t", "th_to_t"]) == ("error", "3-0", "th_to_t")


def test_two_against_one() -> None:
    assert majority(["correct", "th_to_t", "correct"]) == ("correct", "2-1", "")
    assert majority(["th_to_t", "correct", "th_to_s"]) == ("error", "2-1", "mixed")


def test_one_abstains_two_agree() -> None:
    assert majority(["final_deletion", "uncertain", "final_deletion"]) == ("error", "2-0", "final_deletion")
    assert majority(["correct", "correct", "uncertain"]) == ("correct", "2-0", "")


def test_one_abstains_two_split() -> None:
    assert majority(["correct", "uncertain", "th_to_t"]) == ("no_majority", "1-1", "")


def test_too_few_votes() -> None:
    assert majority(["dh_to_z", "uncertain", "uncertain"]) == ("no_majority", "1 vote", "")
    assert majority(["unmatched", "uncertain", "uncertain"]) == ("no_majority", "0 votes", "")


def test_error_type_tie_is_mixed_but_majority_wins() -> None:
    assert majority(["th_to_t", "th_to_t", "th_to_s"]) == ("error", "3-0", "th_to_t")
