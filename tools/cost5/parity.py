"""COST-5 E: the app's builder (`zugzwang/core/cost/item.py`) against COST-5's items, word for word, no engine.

    python tools/cost5/parity.py [--games 300]     # a seeded sample of the copy's games (sha1("cost5-parity:" + game id)); all with 0

For each of his moves in the games: the app gives M5 exactly where the population has it in M5; its item is the population's; and the text it
says, its test's searches from COST-5's cache, is the one `run.py` stored (the one the markers read), marks too. Also: with the set off, the
app's item for every move of his is COST-3's (its other sets, lines and texts unchanged). Every difference is printed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import common as C  # noqa: E402
from tools.cost5 import engine as E  # noqa: E402

FIELDS = ("fen", "uci", "best", "after", "score_after", "drop", "reply", "reply_label", "reply_best")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=300)
    a = ap.parse_args()
    from tools.cost1 import population as PO
    from tools.why0 import common as W
    from zugzwang.core.cost import item as IT
    C.refuse_live(C.COPY)
    t0 = time.time()
    E.load_cache()
    want = {}
    for h in "AB":
        for x in C.rows(C.DATA / f"items{h}.jsonl"):
            if x["source"] == "his" and x["set"] == "M5":
                want[(x["key"], x["ply"])] = x
    runs = sorted(W.owner_runs(C.COPY), key=lambda r: hashlib.sha1(f"cost5-parity:{r[2]}".encode()).hexdigest())
    runs = runs[: a.games] if a.games else runs
    n: Counter = Counter()
    out, keys = [], []
    on = IT.SETS
    for row in runs:
        g = W.owner_game(row, C.COPY)
        keys.append(str(g.key))
        by_ply = {m.ply: m for m in g.plies}
        for m in g.plies:
            if m.classification not in IT.BAD:
                continue
            today = PO.today(g, g.rows, m)[0]
            it = IT.read_item(by_ply, m.ply, g.final_lines, g.player, today)
            IT.SETS = on - {"M5"}
            old = IT.read_item(by_ply, m.ply, g.final_lines, g.player, today)
            IT.SETS = on
            rest = None if it is None else {k: v for k, v in it.items() if k != "m5"} | {"sets": [s for s in it["sets"] if s != "M5"]}
            if rest is not None and not rest["sets"]:
                rest = None
            n["with the set off, COST-3's item" + ("" if rest == old else ": DIFFERENT")] += 1
            if rest != old:
                out.append(f"OLD {g.key} ply {m.ply}")
            w = want.get((g.key, m.ply))
            got = it is not None and "M5" in it["sets"]
            if w is None and not got:
                continue
            n["M5 moves"] += 1
            if (w is not None) != got:
                out.append(f"SET {g.key} ply {m.ply}: app {got}, population {w is not None}")
                continue
            bad = [f for f in FIELDS if it["m5"][f] != w[f]]
            it["lines"] = {}                                  # COST-3's reads are not this check's
            it["sets"] = ["M5"]
            it["m5_said"] = {}
            from zugzwang.core.cost import allowed as AL
            it["m5_said"] = AL.judge(it["m5"], E.search)
            s = IT.say(it)
            if s["sentence"] != w["r"].get("sentence"):
                bad.append(f"sentence {s['sentence']!r} != {w['r'].get('sentence')!r}")
            if s["sentence"] and json.loads(json.dumps(s["marks"])) != w["r"]["marks"]:
                bad.append("marks")
            n["said"] += s["sentence"] is not None
            n["the same" if not bad else "DIFFERENT"] += 1
            if bad:
                out.append(f"DIFF {g.key} ply {m.ply}: " + "; ".join(bad))
    print(f"COST-5 parity, {C.now()}: {len(runs)} of his games; load {C.load_avg()}; {time.time() - t0:.0f} s, no engine")
    for k, v in sorted(n.items()):
        print(f"  {k}: {v}")
    for ln in out[:40]:
        print("  " + ln)
    (C.SCRATCH / "e_parity.set.txt").write_text("# the games (platform id)\n" + "\n".join(keys) + "\n")
    return 1 if out else 0


if __name__ == "__main__":
    raise SystemExit(main())
