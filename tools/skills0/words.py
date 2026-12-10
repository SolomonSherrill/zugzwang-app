"""SKILLS-0 E (COACH.md "SKILLS-0", S9): numbers in a player's words, and the check of each phrase against its number."""
from __future__ import annotations

NAMED = ((1 / 2, "about half"), (1 / 3, "about a third"), (1 / 4, "about a quarter"), (1 / 5, "about a fifth"))
TOL = 0.20          # S9: a phrase's fraction within 20 % of its number (relative)
ROUND = 25          # S7.8


def share(x: float) -> str:
    """A share (0 to 1) in words: the named fraction nearest within TOL, else "about 1 in N", "less than 1 in 50" below 0.02."""
    if x < 0.02:
        return "less than 1 in 50"
    best = min(NAMED, key=lambda t: abs(t[0] - x) / x)
    if abs(best[0] - x) / x <= TOL:
        return best[1]
    if x > 0.5:
        return f"about {round(100 * x)} in 100"
    return f"about 1 in {round(1 / x)}"


def fraction(phrase: str) -> float | None:
    """The fraction a share phrase says (None for "less than ...")."""
    for f, p in NAMED:
        if phrase == p:
            return f
    if phrase.startswith("about 1 in "):
        return 1 / int(phrase.rsplit(" ", 1)[1])
    if phrase.startswith("about ") and phrase.endswith(" in 100"):
        return int(phrase.split()[1]) / 100
    return None


def check_share(phrase: str, x: float) -> bool:
    """S9: the phrase's fraction within TOL of x (relative); "less than 1 in 50" when x < 0.02."""
    if phrase == "less than 1 in 50":
        return x < 0.02
    f = fraction(phrase)
    return f is not None and abs(f - x) / x <= TOL


def miss_rate(x: float) -> str:
    """A rate missed: "you miss about 1 in 6"."""
    return "you miss " + share(x)


def rounded(r: float) -> int:
    return int(ROUND * round(r / ROUND))


def rating(r: float) -> str:
    return f"plays like ≈{rounded(r)}"


def rating_range(lo: float, hi: float) -> str:
    return f"between {rounded(lo)} and {rounded(hi)}"


def check_rating(phrase: str, r: float) -> bool:
    return phrase == f"plays like ≈{rounded(r)}"


def trend(t: str) -> str:
    return {"growing": "growing", "shrinking": "shrinking"}.get(t, "steady")


def of_what_you_lose(x: float) -> str:
    return f"{share(x)} of what you lose"
