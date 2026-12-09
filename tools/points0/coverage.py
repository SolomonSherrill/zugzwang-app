"""POINTS-0 C (N7): what the app trains today, per finding. Reads b_findings.json (analyse.py), the moves and games (measure.py) and
the copy's Practice items, repertoire and trainer schedule. No engine.

    python tools/points0/coverage.py     # review/scratch/points0/c_coverage.out

Of each finding's moves with L >= 0.10 (an inaccuracy or worse), the share the app ever shows him again: (a) a Practice item for that
game and ply; (b) a coach moment (a missed chance or threat at that ply: K3 or K4 in the second assignment, which is the moment's own
rule); (c) for a move in the opening (K1 or K6, or the opening phase), the trainer has lines for the game's family and his colour (N7's
definition: the trainer's lines are not checked to reach the position, so (c) is an upper bound); any of the three. Counts with Wilson intervals, and the points those moves carry.
"""
from __future__ import annotations

import gzip
import json
import os
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.points0 import common as C  # noqa: E402
from tools.points0.analyse import KIND_NAMES, TOP_FAMILIES, wilson  # noqa: E402

TRAIN = 0.10

#: by design, from the code (COACH.md as built; LEVEL-1; OPEN-6; COST-3): which part works on which kind
BY_DESIGN = {
    "allowed": "Focus (its cost by theme, 12 months), Practice (a missed threat becomes an item), Spar (Maia aims at Focus's themes), "
               "Review (the label, the card, the report's moments)",
    "missed": "Focus, Practice (a missed chance becomes an item; findable ones sooner, LEVEL-1), Spar, Review",
    "hung": "Review only (the label and card); Practice and Focus only when gate P made it a moment (then it is K3, not K5)",
    "quiet": "Review only (the label, the card; COST-3's sentences in dev builds); nothing trains it",
    "forcing": "Review only; not a moment, so neither Focus nor Practice",
    "opening": "Openings (the trainer's lines, only for repertoire families), Review's opening-exit sentence",
    "book": "Openings (the trainer drills the book's moves), Review's opening-exit sentence",
    "time": "Review (LEVEL-1's 'You moved in N seconds, with M left'); nothing trains the clock",
}


def main() -> int:
    games = {}
    for line in gzip.open(C.GAMES, "rt"):
        g = json.loads(line)
        if "drop" not in g and "error" not in g:
            games[g["key"]] = g
    moves = [json.loads(line) for line in gzip.open(C.MOVES, "rt")]
    fam_count = Counter()
    for m in moves:
        fam_count[games[m["key"]]["family"] or "none"] += 1
    top_f = {f for f, _ in fam_count.most_common(TOP_FAMILIES)}
    C.refuse_live(C.COPY)
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    practice = {(k, p) for k, p in con.execute("SELECT game_key, ply FROM practice_items WHERE source = 'game'")}
    rep = {(f, c) for f, c in con.execute("SELECT family, color FROM repertoire WHERE saved = 1")}
    sched = {(n.split(":", 1)[0].strip(), c) for n, c in con.execute("SELECT name, color FROM opening_line_schedule")}
    con.close()
    trained = rep & sched

    def cat(cut: str, m: dict) -> str:
        g = games[m["key"]]
        return {"1 phase": m["phase"], "2 kind": m["kind"], "2b kind, the second assignment (no time, no opening)": m["kind2"],
                "3 position before the move": m["position"], "4 findability at his level": m["find"], "5a time control": g["speed"],
                "5b colour": g["colour"], "5d month": g["month"],
                "5c opening family": (g["family"] or "none") if (g["family"] or "none") in top_f else "other"}[cut]

    fj = json.load(open(C.SCRATCH / "b_findings.json"))
    fl = [f for f in fj["findings"] if f["finding"]]
    out = [f"POINTS-0 C: what the app trains today (N7). Of each finding's moves with L >= {TRAIN}: shown again by (a) a Practice "
           f"item, (b) a coach moment (missed chance or threat), (c) a trainer family (opening moves of a family in his repertoire "
           f"with schedule rows: {sorted(trained)}; the lines are not checked to reach the position, so (c) is an upper bound); any. Practice items in the copy (source game): {len(practice)} distinct "
           "game and ply. Wilson 95 % intervals."]

    def block(title, ms):
        ms = [m for m in ms if m["L"] >= TRAIN]
        n = len(ms)
        pts = sum(m["L"] for m in ms)
        a = [m for m in ms if (m["key"], m["ply"]) in practice]
        b = [m for m in ms if m["kind2"] in ("allowed", "missed")]
        c = [m for m in ms if (m["kind"] in ("book", "opening") or m["phase"] == "opening")
             and (games[m["key"]]["family"], games[m["key"]]["colour"]) in trained]
        anyx = {(m["key"], m["ply"]) for m in a + b + c}
        out.append(f"\n## {title}")
        out.append(f"moves with L >= {TRAIN}: {n} ({pts:.2f} points)")
        for nm, s in (("(a) a Practice item", a), ("(b) a coach moment", b), ("(c) a trainer family", c)):
            lo, hi = wilson(len(s), n)
            out.append(f"  {nm:22s} {len(s):6d} {len(s) / max(n, 1):.3f} [{lo:.3f}, {hi:.3f}]  points {sum(m['L'] for m in s):8.2f}"
                       f" ({sum(m['L'] for m in s) / max(pts, 1e-9):.3f} of the points)")
        k = len(anyx)
        lo, hi = wilson(k, n)
        p_any = sum(m["L"] for m in ms if (m["key"], m["ply"]) in anyx)
        out.append(f"  {'any':22s} {k:6d} {k / max(n, 1):.3f} [{lo:.3f}, {hi:.3f}]  points {p_any:8.2f} "
                   f"({p_any / max(pts, 1e-9):.3f} of the points)")
        mix = Counter(m["kind"] for m in ms)
        out.append("  its moves by kind: " + ", ".join(f"{KIND_NAMES[k2].split(' ', 1)[0]} {v}" for k2, v in mix.most_common()))
        return {"n": n, "any": k, "practice": len(a), "moment": len(b), "trainer": len(c), "points": pts, "points_any": p_any}

    res = {}
    out.append("\n# By design (from the code), per kind")
    for k, v in BY_DESIGN.items():
        out.append(f"{KIND_NAMES[k]}: {v}")
    out.append("\n# Per finding (N6)")
    for f in sorted(fl, key=lambda f: -f["share"]):
        ms = [m for m in moves if cat(f["cut"], m) == f["cat"]]
        lab = KIND_NAMES.get(f["cat"], f["cat"]) if f["cut"].startswith("2") else f["cat"]
        note = " (a month's share is mostly how many games he played that month)" if f["cut"].startswith("5d") else ""
        res[f"{f['cut']}|{f['cat']}"] = block(f"{f['cut']}: {lab} (share {f['share']:.3f}){note}", ms)
    out.append("\n# The trend findings (N5.5): the category's moves over all his games")
    for t in fj["trends"]:
        if t["finding"]:
            lab = KIND_NAMES.get(t["cat"], t["cat"]) if t["cut"].startswith("2") else t["cat"]
            res[f"trend|{t['cut']}|{t['cat']}"] = block(f"{t['cut']}: {lab}, {'growing' if t['A'] > 0 else 'shrinking'}",
                                                         [m for m in moves if cat(t["cut"], m) == t["cat"]])
    out.append("\n# The deciding moves (N5.6) of the games he did not win")
    dk = {(g["key"], g["deciding"]["ply"]) for g in games.values() if g["result"] != "win" and g.get("deciding")}
    res["deciding|all"] = block("every deciding move", [m for m in moves if (m["key"], m["ply"]) in dk])
    for d in fj["deciding"]:
        if d["finding"]:
            res[f"deciding|{d['field']}|{d['cat']}"] = block(f"deciding moves, {d['field']} = {d['cat']} (a finding)",
                                                           [m for m in moves if (m["key"], m["ply"]) in dk and m[d["field"]] == d["cat"]])
    out.append("\n# Every move of his with L >= 0.10, for scale")
    res["all"] = block("all his moves", moves)
    (C.SCRATCH / "c_coverage.out").write_text("\n".join(out) + "\n")
    json.dump(res, open(C.SCRATCH / "c_coverage.json", "w"), indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
