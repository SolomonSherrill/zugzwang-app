"""COACH-3 B's tools: the pointed coach's policies on a constructed position (no engine, no Maia)."""
from __future__ import annotations

from tools.coach3 import report as RP


def _pos(mode="sample"):
    cands = [
        {"move": "a", "loss": 0.00, "top8": True, "chance": [], "threat": []},
        {"move": "b", "loss": 0.03, "top8": True, "chance": [], "threat": ["hangingPiece"]},
        {"move": "c", "loss": 0.04, "top8": False, "chance": [], "threat": ["mateIn1"]},
        {"move": "d", "loss": 0.30, "top8": True, "chance": [], "threat": ["hangingPiece"]},
    ]
    probs = [["a", 0.5], ["b", 0.2], ["c", 0.005], ["d", 0.295]]
    return RP.Pos("k", 1, cands, probs, RP.ITEMS, 0.05, mode)


def test_the_pointed_set_needs_sound_and_plausible():
    x = _pos()
    assert x.S == {"a", "b", "c"}
    assert x.Q(0.0) == {"b", "c"}
    assert x.Q(0.01) == {"b"}                     # c is under Maia's cut-off; d is not sound
    assert x.Q(0.01, only="threat:mateIn1") == set()


def test_always_plays_a_pointed_move_when_one_exists():
    pol, q = _pos().policy(("always", None), 0.01)
    assert q == {"b"} and pol == {"b": 1.0}


def test_the_base_is_maias_own_sample_or_the_sound_set():
    assert abs(sum(_pos("sample").base.values()) - 1) < 1e-9 and "d" in _pos("sample").base
    assert set(_pos("sound").base) == {"a", "b", "c"}


def test_probability_and_reweight_mix_with_the_base():
    x = _pos()
    pol, _q = x.policy(("probability", 0.5), 0.01)
    assert abs(pol["b"] - (0.5 + 0.5 * x.base["b"])) < 1e-9
    pol, _q = x.policy(("reweight", 10.0), 0.01)
    assert pol["b"] > x.base["b"] and abs(sum(pol.values()) - 1) < 1e-9


def test_halves_are_stable():
    assert RP.half("1234") == RP.half("1234") and {RP.half(str(i)) for i in range(50)} == {"A", "B"}
