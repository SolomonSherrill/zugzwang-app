"""SKILLS-0 E (COACH.md "SKILLS-0", S9, S12): the words and their checks."""
from __future__ import annotations

import pytest

from tools.skills0 import words as WD


@pytest.mark.parametrize("x, want", [
    (0.50, "about half"), (0.45, "about half"), (0.33, "about a third"), (0.292, "about a third"), (0.25, "about a quarter"),
    (0.20, "about a fifth"), (0.167, "about a fifth"), (0.06, "about 1 in 17"), (0.05, "about 1 in 20"), (0.028, "about 1 in 36"),
    (0.019, "less than 1 in 50"), (0.73, "about 73 in 100"),
])
def test_share_words(x, want):
    assert WD.share(x) == want
    assert WD.check_share(want, x)


def test_every_share_phrase_passes_its_check():
    for k in range(20, 1000):
        x = k / 1000
        assert WD.check_share(WD.share(x), x), x


def test_a_wrong_phrase_fails():
    assert not WD.check_share("about a third", 0.20)
    assert not WD.check_share("about 1 in 6", 0.25)
    assert not WD.check_share("less than 1 in 50", 0.05)


def test_ratings():
    assert WD.rating(1037.4) == "plays like ≈1025"
    assert WD.rating(1038) == "plays like ≈1050"
    assert WD.rating_range(948, 1102) == "between 950 and 1100"
    assert WD.check_rating("plays like ≈1050", 1040) and not WD.check_rating("plays like ≈1000", 1040)


def test_miss_rate_and_trend():
    assert WD.miss_rate(1 / 6) == "you miss about a fifth" or WD.miss_rate(1 / 6) == "you miss about 1 in 6"
    assert WD.miss_rate(0.157) == "you miss about a fifth" or WD.miss_rate(0.157) == "you miss about 1 in 6"
    assert WD.trend("growing") == "growing" and WD.trend("x") == "steady"
