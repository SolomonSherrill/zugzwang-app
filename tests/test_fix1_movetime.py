"""FIX-1 C3: the bot's think time (core/movetime.py)."""
import random
import statistics

from zugzwang.core import movetime as MT


def test_speeds():
    assert MT.speed(60, 0) == "bullet" and MT.speed(180, 2) == "blitz" and MT.speed(300, 0) == "blitz"
    assert MT.speed(600, 0) == "rapid" and MT.speed(900, 10) == "rapid" and MT.speed(1800, 0) == "classical"


def test_never_flags():
    rng = random.Random(7)
    for before in (0.4, 1.0, 2.5, 5.0, 30.0, 300.0):
        for _ in range(400):
            t = MT.think_time((180.0, 0.0), before, 30, 0.1, rng)
            assert 0.0 <= t <= max(0.0, (before - 1.0) * 0.5)


def test_untimed_and_no_top():
    rng = random.Random(1)
    ts = [MT.think_time(None, None, 20, None, rng) for _ in range(2000)]
    assert min(ts) >= 0.0
    assert 3.0 < statistics.median(ts) < 12.0            # a 15+0 game's middlegame: seconds, not minutes


def test_longer_when_the_position_is_unclear_and_the_clock_is_full():
    sure = MT.mean_log(300, 0, 250, 20, 0.9)
    unsure = MT.mean_log(300, 0, 250, 20, 0.2)
    assert unsure > sure
    assert MT.mean_log(300, 0, 250, 20, 0.5) > MT.mean_log(300, 0, 20, 20, 0.5)
    assert MT.mean_log(300, 0, 250, 3, 0.5) < MT.mean_log(300, 0, 250, 20, 0.5)       # the opening's fast moves


def test_the_medians_are_a_persons():
    """The sampled median by speed near the fit's half B (c_movetime.out: bullet 1.2, blitz 2.9, rapid 5.4, classical 9.4
    sampled, on the real positions); here at a typical middlegame position of each."""
    rng = random.Random(3)
    med = {}
    for name, tc in (("bullet", (60.0, 0.0)), ("blitz", (300.0, 0.0)), ("rapid", (600.0, 0.0)), ("classical", (1800.0, 0.0))):
        med[name] = statistics.median(MT.think_time(tc, tc[0] * 0.6, 22, 0.5, rng) for _ in range(3000))
    assert med["bullet"] < med["blitz"] < med["rapid"] < med["classical"]
    assert 0.3 < med["bullet"] < 3 and 1 < med["blitz"] < 8 and 2 < med["rapid"] < 15 and 4 < med["classical"] < 30
