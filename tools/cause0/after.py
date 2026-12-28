"""CAUSE-0, after stop rule 1 was read: where the items fall out, and the depth-20 check of the causes named (U2). Describes; decides nothing.

    python tools/cause0/after.py        # review/scratch/cause0/after.out (one engine)
"""
from __future__ import annotations

import json
import sys
from collections import Counter

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import changes as CH  # noqa: E402
from tools.cause0 import common as C  # noqa: E402
from tools.cause0 import judge as J  # noqa: E402

LESS = 0.10


def main() -> int:
    ch = json.load(open(C.DATA / "chosen.json"))
    c, d = ch["c"], ch["d"]
    rs = list(C.rows(C.DATA / "facts.jsonl"))
    by = {r["id"]: r for r in rs}
    for r in rs:
        r["g"] = J.gap(r, by)
    out = [f"CAUSE-0, after stop rule 1 (c {c}, d {d}); half A"]
    for name, q in (("main", [r for r in rs if r["set"] == "main"]), ("his", [r for r in rs if r["set"] == "main" and r["corpus"] == "his"]), ("wide", [r for r in rs if r["set"] == "wide"]),
                    ("good moves", [r for r in rs if r["set"] == "good"])):
        n = Counter()
        for r in q:
            if r["g"] is None:
                n["0 no gap at depth 16"] += 1
                continue
            u = [t for t in r["f"].get("atoms", []) if t["used"] is not None]
            sc = [s for s in J.scored(r, r["g"]) if s["t"]["used"] is not None]
            if not u:
                n["1 no listed change is used by their next three moves"] += 1
            elif not sc:
                n["2 used, but no legal edit undoes it alone"] += 1
            elif not any(s["close"] >= c for s in sc):
                n["3 undone, and the gap stays"] += 1
            elif not J.passing(r, r["g"], c, d):
                n["4 the gap closes, but a placebo edit closes it as well"] += 1
            else:
                n["5 passes"] += 1
        out.append(f"  {name}: {len(q)} items: " + "; ".join(f"{k[2:]} {v}" for k, v in sorted(n.items())))
    m = [r for r in rs if r["set"] == "main" and r["g"] is not None]
    s1 = {r["id"]: J.close(r, r["f"]["without"], r["g"]) or 0 for r in m}
    for t, q in (("one reply carries at least half", [r for r in m if s1[r["id"]] >= .5]), ("it does not", [r for r in m if s1[r["id"]] < .5])):
        out.append(f"  where {t}: a cause passes on {C.rate(sum(bool(J.passing(r, r['g'], c, d)) for r in q), len(q))}")
    q = [r for r in rs if r["set"] == "main"]
    no = lambda r: [s for s in J.passing(r, r["g"], c, d) if s["t"]["kind"] != "tempo"]  # noqa: E731
    out.append(f"  without the tempo kind (its control is another free move): main {C.rate(sum(bool(no(r)) for r in q), len(q))}; good moves {C.rate(sum(bool(no(r)) for r in rs if r['set'] == 'good'), sum(r['set'] == 'good' for r in rs))}")
    fr = [e for r in m for t in r["f"].get("atoms", []) if t["used"] is not None for e in t["edits"] if e.get("r") is not None and e.get("v") is not None]
    out.append(f"  after an edit that undoes a used change, the punishing reply is worse than O's best by 0.05 or more: {C.rate(sum(e['r'] - e['v'] >= .05 for e in fr), len(fr))}")
    C.init()
    held, tot, rows = 0, 0, []
    for r in rs:
        x = J.pick(J.passing(r, r["g"], c, d)) if r["set"] == "main" else None
        if not x:
            continue
        p0 = chess.Board(r["fen"])
        me = p0.turn
        bp, bb = (CH.after(p0, chess.Move.from_uci(r[k])) for k in ("played", "best"))
        v0, v1 = C.value(bp, me, depth=C.CONFIRM), C.value(bb, me, depth=C.CONFIRM)
        cl = []
        for e in x["t"]["edits"]:
            b = chess.Board(e["fen"])
            if e["cls"] == "T":
                b = CH.turned(b, me)
            cl.append((C.value(b, me, depth=C.CONFIRM) - v0) / (v1 - v0) if v1 - v0 >= .02 else -9)
        tot += 1
        ok = min(cl) >= c - LESS
        held += ok
        rows.append(f"    {r['id']} {r['key']} {r['ply']} {J.name(x['t'])}: gap {r['g']:.3f} -> {v1 - v0:.3f}, closes {x['close']:.2f} -> {min(cl) if min(cl) > -9 else float('nan'):.2f} {'holds' if ok else 'does not hold'}")
    new = C.drain()
    with open(C.CACHE, "a") as f:
        f.writelines(json.dumps(x, separators=(",", ":")) + "\n" for x in new)
    out.append(f"  the causes named, searched again at depth {C.CONFIRM}: {C.rate(held, tot)} still close at least {c - LESS:.2f} of the gap")
    out += rows
    s = [r["engine_s"] for r in rs if r["set"] == "main" and r["searches"]]
    s.sort()
    out.append(f"  engine seconds an item, half A main, every search included: median {s[len(s) // 2]:.1f}, 95th {s[int(len(s) * .95)]:.1f}; searches: median {sorted(r['searches'] for r in rs if r['set'] == 'main')[len(q) // 2]}")
    text = "\n".join(out)
    print(text)
    (C.SCRATCH / "after.out").write_text(text + "\n")
    C._engine.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
