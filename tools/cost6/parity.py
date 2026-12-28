"""COST-6 E: the app's builder (`zugzwang/core/cost/item.py`) with one switch per set, on 300 of his games. No engine (the searches are the cache's).

    python tools/cost6/parity.py [--games 300]                 # the checks
    python tools/cost6/parity.py --dump OUT                    # M's and L's items and texts as this tree makes them (run with PYTHONPATH on main's tree too)

(1) M5 on: the app's item is judge.py's, its sentence and marks the judged ones. (2) M5 off: every move's item is what it is without M5. (3) M off, L off: the
other's item and texts are unchanged. (4) what a packaged build and the website show (M5 alone): no line, no read, no sentence but M5's.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from collections import Counter

ROOT = os.environ.get("COST6_TREE") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from tools.cost5 import common as C5  # noqa: E402

FIELDS = ("fen", "uci", "best", "after", "score_after", "drop", "reply", "reply_label", "reply_best")


def games(n: int):
    from tools.why0 import common as W
    C5.refuse_live(C5.COPY)
    runs = sorted(W.owner_runs(C5.COPY), key=lambda r: hashlib.sha1(f"cost6-parity:{r[2]}".encode()).hexdigest())
    for row in runs[:n] if n else runs:
        yield W.owner_game(row, C5.COPY)


def moves(n: int):
    from tools.cost1 import population as PO
    from zugzwang.core.cost import item as IT
    for g in games(n):
        by_ply = {m.ply: m for m in g.plies}
        for m in g.plies:
            if m.classification in IT.BAD:
                yield g, by_ply, m, PO.today(g, g.rows, m)[0]


def dump(out: str, n: int) -> None:
    """The items of M and L alone and the texts they have before any read."""
    from zugzwang.core.cost import item as IT
    if hasattr(IT, "SETS"):
        IT.SETS = frozenset({"M", "L"})
    else:
        IT.COST5_SETS = frozenset()
    k = 0
    with open(out, "w") as f:
        for g, by_ply, m, today in moves(n):
            it = IT.read_item(by_ply, m.ply, g.final_lines, g.player, today)
            say = {a: b for a, b in IT.say(it).items() if a in ("sentence", "line", "form")} if it else None
            f.write(json.dumps([str(g.key), m.ply, it, say], sort_keys=True, default=str) + "\n")
            k += 1
    print(f"dump: {k} moves, {hashlib.sha256(open(out, 'rb').read()).hexdigest()}")


def main() -> int:
    n = int(sys.argv[sys.argv.index("--games") + 1]) if "--games" in sys.argv else 300
    if "--dump" in sys.argv:
        dump(sys.argv[sys.argv.index("--dump") + 1], n)
        return 0
    from tools.cost5 import engine as E
    from tools.cost6 import common as C
    from tools.cost6 import judge as J
    from zugzwang.core.cost import allowed as AL
    from zugzwang.core.cost import item as IT
    J.init()
    t0 = time.time()
    want = {(x["key"], x["ply"]): x for h in "AB" for x in C.rows(C.DATA / f"his.{h}.items.jsonl")}
    c: Counter = Counter()
    out, keys = [], set()

    def item(sets, by_ply, m, g, today):
        IT.SETS = frozenset(sets)
        return IT.read_item(by_ply, m.ply, g.final_lines, g.player, today)

    def less(it, s):
        """The item without the set *s* (None where it is in no other)."""
        if it is None:
            return None
        sets = [z for z in it["sets"] if z != s]
        return {k: v for k, v in it.items() if not (s == "M5" and k == "m5") and not (s == "L" and k == "effect")} | {"sets": sets} if sets else None
    for g, by_ply, m, today in moves(n):
        keys.add(str(g.key))
        k = (str(g.key), m.ply)
        full = item({"M", "L", "M5"}, by_ply, m, g, today)
        for s in ("M5", "M", "L"):
            got = item({"M", "L", "M5"} - {s}, by_ply, m, g, today)
            exp = less(full, s)
            if exp is not None and s == "L" and exp["sets"] == ["M5"]:
                exp["lines"] = {}
            if exp is not None and got is not None and s != "M5" and got["sets"] == ["M5"]:
                exp["lines"] = got["lines"]
            ok = exp == got
            c[f"{s} off: the other sets' item " + ("the same" if ok else "DIFFERENT")] += 1
            if not ok:
                out.append(f"{s} OFF {k}")
        only = item({"M5"}, by_ply, m, g, today)
        w = want.get(k)
        if (w is None) != (only is None):
            out.append(f"SET {k}: the app {only is not None}, judged {w is not None}")
            c["M5's set DIFFERENT"] += 1
            continue
        if only is None:
            continue
        c["M5 moves"] += 1
        bad = [f for f in FIELDS if only["m5"][f] != w[f]]
        if any(only["lines"].values()) or IT.needs_end(only) or IT.needs_stable(only):
            bad.append("reads a line of COST-3's")
        only["m5_said"] = AL.judge(only["m5"], E.search)
        s = IT.say(only)
        if s["sentence"] != w["r"].get("sentence") or s["line"] is not None:
            bad.append(f"{s['sentence']!r} != {w['r'].get('sentence')!r}")
        if s["sentence"] and json.loads(json.dumps(s["marks"])) != json.loads(json.dumps(w["r"]["marks"])):
            bad.append("marks")
        c["said"] += s["sentence"] is not None
        c["M5 alone " + ("the same as judged" if not bad else "DIFFERENT")] += 1
        if bad:
            out.append(f"DIFF {k}: " + "; ".join(bad))
    new = E.drain()
    print(f"COST-6 parity, {C.now()}: {len(keys)} of his games; load {C.load_avg()}; {time.time() - t0:.0f} s; searches not in the cache {len(new)}")
    for a, b in sorted(c.items()):
        print(f"  {a}: {b}")
    for ln in out[:30]:
        print("  " + ln)
    (C.SCRATCH / "parity.set.txt").write_text("# COST-6 parity: the games (platform id)\n" + "\n".join(sorted(keys)) + "\n")
    sys.stdout.flush()
    os._exit(1 if out else 0)                                # the engine process is not waited for


if __name__ == "__main__":
    raise SystemExit(main())
