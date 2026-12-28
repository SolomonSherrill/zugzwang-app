"""STORY-1 U5': the second set of half A, and both sets marked from the fixed list. No engine.

    python tools/story1/second.py pack        # marks/L.p1.txt (B's sixty, two packs) and marks/L.p3.txt (the second sixty, two packs)
    python tools/story1/second.py count       # review/scratch/story1/list.out and marks/L.codes.json
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story1 import common as S  # noqa: E402
from tools.story1 import measure as ME  # noqa: E402
from tools.story1 import words as W  # noqa: E402

LIST = ("ONE", "BACK", "TURN", "LEVEL", "EVEN", "QUIET", "KING", "SQUEEZE", "BLOW", "SERIES", "ENDING", "PAWN", "DEVELOP", "CLOCK", "LETGO", "UNDECIDED", "NONE")


def sides(r, k):
    return [x[0] for x in r[k]]


#: code -> how strongly its loose rule holds: 1 and more holds, 0.6 to 1 nearly
LOOSE = {
    "ONE": lambda r: r["winner"] and not r["off"] and 0.35 * r["n"] / max(1, r["top_from"]),
    "BACK": lambda r: (len(r["runs70"]) >= 3) + 0.7 * (len(r["runs70"]) == 2),
    "TURN": lambda r: r["winner"] and not r["off"] and r["best_loser"] / 0.70,
    "LEVEL": lambda r: r["winner"] and not r["off"] and r["level_to"] / (0.45 * r["n"]),
    "EVEN": lambda r: 0.22 / max(0.05, r["max_dev"]),
    "QUIET": lambda r: 0.024 / r["wild_live"] if r["wild_live"] else 0,
    "KING": lambda r: r["winner"] and not r["off"] and (min(r["att_pnr"], 3) + min(r["w_checks_near"], 3)) / 4,
    "SQUEEZE": lambda r: r["winner"] and not r["off"] and r["lost"] and r["n"] >= 50 and 0.16 / max(0.05, r["lost"][0][0]),
    "ENDING": lambda r: r["end"] is not None and (r["n"] - r["end"]) / 30,
    "PAWN": lambda r: r["winner"] and not r["off"] and (1.2 if r["promo"] else 0.8 if r["wpassed"] >= 5 else 0),
    "DEVELOP": lambda r: r["winner"] and not r["off"] and not r["castled"] and (0.5 + 0.35 * r["undeveloped"]),
    "LETGO": lambda r: any(x[2] - x[1] >= 6 for x in r["runs80"] if x[0] != r["winner"]) and (r["off"] or not r["winner"]) and 1.2 or (r["off"] or not r["winner"]) and any(x[0] != r["winner"] for x in r["runs70"]) and 0.8,
}


def choose(had: list[dict] = ()) -> list[dict]:
    K, T = S.kinds(), ME.table()
    R = [r for (c, k), r in K.items() if r["half"] == "A" and not r["error"] and (c, k) in T]
    F = sorted(S.fresh(R), key=lambda r: S.sha("L", r["key"]))
    got: list[dict] = []
    have = Counter(k["why"] for k in had)
    for n, (code, f) in enumerate(LOOSE.items()):
        s = {r["key"]: float(f(T[r["corpus"], r["key"]]) or 0) for r in F}
        for lo, hi, k in ((1.0, 99, 3), (0.6, 1.0, 2)):
            for q in range(have[f"{code} {'holds' if lo == 1.0 else 'nearly'}"], k):
                pool = [r for r in F if r["key"] not in {x["key"] for x in got} and lo <= s[r["key"]] < hi and T[r["corpus"], r["key"]]["n"] >= 20]
                first = ("his", "lichess")[(q + n) % 2]
                x = next((r for r in pool if r["corpus"] == first), pool[0] if pool else None)
                if x:
                    got.append({**x, "why": f"{code} {'holds' if lo == 1.0 else 'nearly'}"})
    return got


def pack() -> None:
    first = json.loads((S.MARKS / "B.key.json").read_text())
    rows = choose()
    K = S.kinds()
    S.draw([(r["key"], q) for r in rows for q in sorted(set(r["ways"]["3"]) or {0})])
    both = sorted(first, key=lambda r: S.sha("L", r["key"])) + sorted(rows, key=lambda r: S.sha("order", "L", r["key"]))
    G = S.games([(r["corpus"], r["key"]) for r in both])
    out, key = defaultdict(list), []
    for i, r in enumerate(both, 1):
        p = 1 + (i - 1) // 30
        out[p].append(W.game_text(i, G[r["corpus"], r["key"]]))
        key.append({"i": i, "pack": p, "corpus": r["corpus"], "key": r["key"], "kind": K[r["corpus"], r["key"]]["kind"], "why": r.get("why")})
    for p, v in out.items():
        (S.MARKS / f"L.p{p}.txt").write_text("\n".join(v))
    (S.MARKS / "L.key.json").write_text(json.dumps(key, indent=1))
    (S.SCRATCH / "L.set.txt").write_text("".join(f"{k['i']}\t{k['corpus']}\t{k['key']}\t{k['kind']}\t{k['why'] or 'B'}\n" for k in key))
    print(len(key), {p: len(v) for p, v in out.items()}, Counter(k["corpus"] for k in key[60:]))


def more() -> None:
    """The first draw repeated games (a test on whole rows, one field added since; three markers said so): one line a distinct game stays, the missing ones are drawn: marks/L.p5.txt"""
    key, seen = [], set()
    for k in json.loads((S.MARKS / "L.key.json").read_text()):
        if k["key"] not in seen:
            seen.add(k["key"])
            key.append(k)
    rows = choose([k for k in key if k["why"]])
    S.draw([(r["key"], q) for r in rows for q in sorted(set(r["ways"]["3"]) or {0})])
    G = S.games([(r["corpus"], r["key"]) for r in rows])
    (S.MARKS / "L.p5.txt").write_text("\n".join(W.game_text(i, G[r["corpus"], r["key"]]) for i, r in enumerate(rows, 121)))
    key += [{"i": i, "pack": 5, **{x: r[x] for x in ("corpus", "key", "kind", "why")}} for i, r in enumerate(rows, 121)]
    assert len({k["key"] for k in key}) == len(key)
    (S.MARKS / "L.key.json").write_text(json.dumps(key, indent=1))
    (S.SCRATCH / "L.set.txt").write_text("".join(f"{k['i']}\t{k['corpus']}\t{k['key']}\t{k['kind']}\t{k['why'] or 'B'}\n" for k in key))
    print(len(key), "distinct games;", len(rows), "new", Counter(k["corpus"] for k in key if k["why"]))


def answers() -> dict[int, dict[str, set[str]]]:
    out: dict = defaultdict(dict)
    for f in sorted(S.MARKS.glob("L.m?.p?.txt")):
        for line in f.read_text().splitlines():
            if m := re.match(r"\s*(\d+)\s*\|\s*(.*)", line):
                out[int(m[1])][f.name.split(".")[1]] = {x for x in re.findall(r"[A-Z]+", m[2]) if x in LIST}
    return out


def count() -> None:
    A = answers()
    key = {k["i"]: k for k in json.loads((S.MARKS / "L.key.json").read_text())}
    (S.MARKS / "L.codes.json").write_text(json.dumps({i: {w: sorted(x) for w, x in m.items()} for i, m in A.items()}))
    L = [f"STORY-1 U5': {len(key)} games of half A marked from the fixed list, three markers each (missing: {[i for i in key if len(A.get(i, {})) != 3]})",
         f"{'code':<12}{'one':>5}{'two+':>6}{'three':>7}   two of the games where one", ""]
    for c in LIST:
        n = [sum(c in x for x in A[i].values()) for i in key]
        one, two = sum(v >= 1 for v in n), sum(v >= 2 for v in n)
        L.append(f"{c:<12}{one:>5}{two:>6}{sum(v == 3 for v in n):>7}   {S.rate(two, one)}")
    L += ["", "each game: the codes two or more gave, with how many"]
    for i, k in key.items():
        c = Counter(x for m in A[i].values() for x in m)
        L.append(f"{i:>3} {k['corpus']:<8}{k['key']:<14}{(k['why'] or 'B'):<16} " + " ".join(f"{x}{v}" for x, v in c.most_common() if v >= 2) + "   (one: " + " ".join(x for x, v in c.items() if v == 1) + ")")
    (S.SCRATCH / "list.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"pack": pack, "more": more, "count": count}[sys.argv[1]]()
