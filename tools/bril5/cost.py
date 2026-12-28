"""BRIL-5: what the searches of each rule's candidates cost (engine seconds, one thread, as cached in deep.jsonl), a set at a time. No engine.
python tools/bril5/cost.py -> cost.out"""
import json

import deep as T
from common import OUT, WORK, Deep

from data import his, lichess

D = Deep()
out = []
for name, src in (("his", lambda: his(WORK / "relabel.db")), ("lichess", lichess)):
    games = json.loads((OUT / f"scan_{name}.jsonl").read_text())["games"]
    rows = T.rows(name)
    runs = {(r.colour is None, r.key): r for r in src()}
    for rule, want in (("D", lambda r: "d" in r), ("M", lambda r: r.get("m") == "threat"), ("X", lambda r: "x" in r)):
        rs = [r for r in rows if want(r)]
        fens: set[str] = set()
        for r in rs:
            empty = Deep.__new__(Deep)
            empty.cache, empty.asked = {}, []
            # the positions the rule asks for, answered from the cache as they come
            real = D.cache
            seen: list[str] = []

            class Log(dict):
                def get(self, k, d=None):
                    if k in real:
                        seen.append(k)
                    return real.get(k, d)
            empty.cache = Log()
            T.wants({"D": "d", "M": "m", "X": "x"}[rule], r, runs, empty)
            fens |= set(seen)
        s = sum(D.cache[f]["s"] for f in fens)
        out.append(f"{name} {rule}: {len(rs)} candidates in {games} games, {len(fens)} searches, {s:.0f} engine seconds, {s / games:.2f} a game")
(OUT / "cost.out").write_text("\n".join(out) + "\n")
print("\n".join(out))
