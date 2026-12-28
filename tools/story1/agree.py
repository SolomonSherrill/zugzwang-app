"""STORY-1 B: which words two of three markers share (U4). No engine.

    python tools/story1/agree.py split            # what the two coders differ on: marks/B.words.split.txt
    python tools/story1/agree.py count            # review/scratch/story1/words.out, and marks/B.codes.json
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story1 import common as S  # noqa: E402

CODES = re.findall(r"^\| ([A-Z]+) \|", (S.SCRATCH / "codebook.md").read_text(), re.M)
JOINED = {"BACK or TURN": ("BACK", "TURN"), "LEVEL or EVEN": ("LEVEL", "EVEN"), "SQUEEZE or TECH": ("SQUEEZE", "TECH"), "BLOW or SERIES": ("BLOW", "SERIES"),
          "ENDING or PAWN": ("ENDING", "PAWN"), "LETGO or UNDECIDED": ("LETGO", "UNDECIDED"), "ONE or EARLY": ("ONE", "EARLY")}
BAR, LEAST = 0.70, 4


def coder(c: str) -> dict[int, set[str]]:
    p = S.MARKS / f"B.words.{c}.txt"
    out = {}
    for line in p.read_text().splitlines() if p.exists() else ():
        if m := re.match(r"\s*(\d+)\s*\|\s*(.*)", line):
            out[int(m[1])] = {x for x in re.findall(r"[A-Z]+", m[2]) if x in CODES}
    return out


def split() -> None:
    a, b = coder("c1"), coder("c2")
    text = {int(x.split(" | ")[0]): x for x in (S.MARKS / "B.words.txt").read_text().splitlines()}
    L = [f"{text[n]}\n    to settle: {' '.join(sorted(a[n] ^ b[n]))}\n" for n in sorted(a) if a[n] ^ b[n]]
    (S.MARKS / "B.words.split.txt").write_text("\n".join(L))
    both = Counter(x for n in a for x in a[n] & b[n])
    one = Counter(x for n in a for x in a[n] ^ b[n])
    print(len(a), len(b), "texts; with a split", len(L), "codes split", sum(one.values()), "shared", sum(both.values()))
    print({c: f"{both[c]}/{both[c] + one[c]}" for c in CODES})


def codes() -> dict[int, dict[str, set[str]]]:
    """game -> marker -> the codes two of three coders give it"""
    a, b, c = coder("c1"), coder("c2"), coder("c3")
    out: dict = defaultdict(dict)
    for n, i, w in json.loads((S.MARKS / "B.words.key.json").read_text()):
        out[i][w] = (a[n] & b[n]) | (c.get(n, set()) & (a[n] ^ b[n]))
    return out


def count() -> None:
    G = codes()
    key = {k["i"]: k for k in json.loads((S.MARKS / "B.key.json").read_text())}
    (S.MARKS / "B.codes.json").write_text(json.dumps({i: {w: sorted(x) for w, x in m.items()} for i, m in G.items()}, indent=0))
    rnd = random.Random("story1:chance")
    L = [f"STORY-1 B: {len(G)} games of half A, three blind markers each, their words coded by two coders and a third on splits",
         f"kept: two of three name it in {BAR:.2f} of the games where one does, over at least {LEAST} such games", "",
         f"{'code':<20}{'one names it':>13}{'two or more':>13}{'all three':>11}   share [95 %]           chance  kept"]
    rows = [(c, (c,)) for c in CODES] + list(JOINED.items())
    for name, cs in rows:
        n = {i: sum(bool(x & set(cs)) for x in m.values()) for i, m in G.items()}
        one, two, three = sum(v >= 1 for v in n.values()), sum(v >= 2 for v in n.values()), sum(v == 3 for v in n.values())
        p = sum(n.values()) / (3 * len(G))
        got = tot = 0
        for _ in range(20000):
            k = sum(rnd.random() < p for _ in range(3))
            tot += k >= 1
            got += k >= 2
        kept = one >= LEAST and two / one >= BAR
        L.append(f"{name:<20}{one:>13}{two:>13}{three:>11}   {S.rate(two, one):<25}{got / max(1, tot):>6.2f}  {'KEPT' if kept else ''}")
        if len(cs) == 1 and name == CODES[-1]:
            L.append("joined codes, named before the count")
    L += ["", "each game: STORY-0's kind, then the codes two or more markers gave, with how many"]
    for i in sorted(G):
        c = Counter(x for m in G[i].values() for x in m)
        L.append(f"{i:>3} {key[i]['corpus']:<8}{key[i]['key']:<14}{key[i]['kind']:<26} " + " ".join(f"{x}{v}" for x, v in c.most_common() if v >= 2) + "   (one: " + " ".join(x for x, v in c.items() if v == 1) + ")")
    (S.SCRATCH / "words.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"split": split, "count": count}[sys.argv[1]]()
