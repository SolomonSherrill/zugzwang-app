"""EXPLAIN-MAP B, beside the map: does the ranking hang on the tactical definition, and what are the silent errors? No engine.

    python tools/xmap/shape.py      # his moves, half B -> review/scratch/xmap/b_shape.out
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402


def kind(why: list[str], sw: dict) -> str:
    """By the sign of each line's largest swing (tactic.swings, + for the mover), a line counted only where E8 calls it tactical."""
    if "mate" in why:
        return "a stored mate"
    b = sw["best"] if any(w.startswith("best") for w in why) else 0
    p = sw["played"] if any(w.startswith("played") for w in why) else 0
    if p < 0:
        return "the played line loses material" + (", the best line wins some" if b > 0 else "")
    if b > 0 and p <= 0:
        return "only the best line wins material (a chance missed)"
    if b > 0 and p > 0:
        return "both lines win material (the same, less or more)"
    if p > 0:
        return "only the played line wins material (what it costs is not material)"
    if b < 0:
        return "only the best line gives material up"
    return "neither line swings enough (quiet by E8; a pawn may still change hands)"


def silent_errors(base: dict, total: float) -> list[str]:
    """His silent blunders and mistakes, cut by what a dev build's cost text would do today and by the position before the move."""
    from zugzwang.core.classification import win_prob
    d: dict = defaultdict(lambda: [0, 0.0])
    before = {k: win_prob(*r["sb"]) for r in C.rows(C.SAID) if (k := (r["corpus"], r["key"], r["ply"])) in base}
    for k, r in base.items():
        if r["silent"] and r["label"] in ("blunder", "mistake"):
            dev = "a dev build's cost text speaks (off in a packaged build)" if r["dev_adds"] else "a cost text may speak: not known without a search" \
                if r["dev_adds"] is None else "no cost text either"
            w = before[k]
            pos = "before the move: winning (0.70 or more)" if w >= 0.7 else "before the move: losing (0.30 or less)" if w <= 0.3 else "before the move: in between"
            for x in (dev, pos, f"{dev.split(':')[0]} / {'tactical' if r['tactical'] else 'quiet'}"):
                d[x][0] += 1
                d[x][1] += r["loss"]
    return ["", "== his silent blunders and mistakes: moves | points | % of all his lost points",
            *[f"{k} | {n} | {p:.1f} | {100 * p / total:.2f}" for k, (n, p) in sorted(d.items())]]


def targets(base: dict, sw: dict, total: float) -> list[str]:
    """What each next study could reach among his silent blunders and mistakes, and how the parts overlap (part D)."""
    si = {k: r for k, r in base.items() if r["silent"] and r["label"] in ("blunder", "mistake")}
    calm = {k for k in si if max(abs(sw[k]["best"]), abs(sw[k]["played"])) < 1 and not si[k]["tactical"]}

    def row(name, keep):
        ks = [k for k in si if keep(k, si[k])]
        return f"{name} | {len(ks)} | {sum(si[k]['loss'] for k in ks):.1f} | {100 * sum(si[k]['loss'] for k in ks) / total:.2f}"
    out = ["", "== what a next study could reach: his silent blunders and mistakes (the rows overlap; do not add them): moves | points | % of all his lost points"]
    for lab in ("mistake", "blunder"):
        out += [row(f"{lab}s", lambda k, r: r["label"] == lab),
                row(f"{lab}s, quiet (E8)", lambda k, r: r["label"] == lab and not r["tactical"]),
                row(f"{lab}s, quiet and no line swings a whole pawn", lambda k, r: r["label"] == lab and k in calm),
                row(f"{lab}s, a dev cost text speaks", lambda k, r: r["label"] == lab and r["dev_adds"]),
                row(f"{lab}s, no cost text", lambda k, r: r["label"] == lab and r["dev_adds"] is False),
                row(f"{lab}s, no cost text, quiet", lambda k, r: r["label"] == lab and r["dev_adds"] is False and not r["tactical"]),
                row(f"{lab}s, no cost text, tactical", lambda k, r: r["label"] == lab and r["dev_adds"] is False and r["tactical"])]
    mid = {k for k in si if si[k]["label"] == "mistake" and not si[k]["tactical"] and k not in calm}
    out += [row("mistakes, quiet (E8), a line swings 1 to under 2 pawns", lambda k, r: k in mid),
            row("  of them: the best line's largest swing is a pawn or more better for him than the played line's", lambda k, r: k in mid and sw[k]["best"] - sw[k]["played"] >= 1),
            row("  of them: a dev cost text speaks", lambda k, r: k in mid and r["dev_adds"])]
    pairs = C.MAIN / ".work" / "xp" / "CONCEPTS-0" / "pairs_his.jsonl"      # CONCEPTS-0's own quiet pairs, its final definition
    if pairs.exists():
        q = {(str(x["key"]), x["ply"]) for x in C.rows(pairs) if x.get("kind") == "bp"}
        out.append(row("mistakes among CONCEPTS-0's quiet pairs (its final definition)", lambda k, r: r["label"] == "mistake" and (k[1], k[2]) in q))
    out += [row(f"a dev cost text speaks, {p}", lambda k, r: r["dev_adds"] and r["phase"] == p) for p in C.PHASES]
    out.append(row("rank 1's cell (blunder, middlegame, tactical), a dev cost text speaks",
                   lambda k, r: r["dev_adds"] and (r["label"], r["phase"], r["tactical"]) == ("blunder", "middlegame", True)))
    return out


def main() -> int:
    tac = C.tactic()
    base = {(r["corpus"], r["key"], r["ply"]): r for r in C.rows(C.BASELINE) if r["corpus"] == "his" and r["half"] == "B" and r["whose"] == "his"}
    C.as_packaged()
    from tools.xmap.tactic import swings
    first, sw, prev = {}, {}, None
    for r in C.rows(C.SAID):
        k = (r["corpus"], r["key"], r["ply"])
        if k in base:
            first[k] = bool(r["tac"])
            if r["label"] in ("blunder", "mistake"):
                sw[k] = swings(r, prev if prev and prev["key"] == r["key"] and prev["ply"] == r["ply"] - 1 else None)
        prev = r
    total = sum(r["loss"] for r in base.values())
    rank = []
    for f in (lambda k: bool(tac[k]), lambda k: first[k]):
        d: dict = defaultdict(float)
        for k, r in base.items():
            if r["silent"] and r["label"] != "book":
                d[(r["label"], r["phase"], "tactical" if f(k) else "quiet")] += r["loss"]
        rank.append(sorted(d.items(), key=lambda x: -x[1]))
    pos = {c: i for i, (c, _v) in enumerate(rank[1], 1)}
    out = ["== EXPLAIN-MAP: the ranking under both definitions of tactical (his moves, half B; share of all his lost points, silent)",
           "cell | rank, % (the changed definition, used) | rank, % (the first)"]
    one = dict(rank[1])
    out += [f"{' / '.join(c)} | {i}, {100 * v / total:.2f} | {pos.get(c, '-')}, {100 * one.get(c, 0) / total:.2f}" for i, (c, v) in enumerate(rank[0][:20], 1)]
    d2: dict = defaultdict(float)
    n2: dict = defaultdict(int)
    for r in base.values():
        if r["silent"] and r["label"] != "book":
            d2[(r["label"], r["phase"])] += r["loss"]
            n2[(r["label"], r["phase"])] += 1
    out += ["", "== label / phase, no tactical split: moves silent, points, % of all his lost points",
            *[f"{' / '.join(c)} | {n2[c]} | {v:.1f} | {100 * v / total:.2f}" for c, v in sorted(d2.items(), key=lambda x: -x[1])[:12]]]
    s: dict = defaultdict(lambda: [0, 0.0, 0, 0.0])
    for k, r in base.items():
        if r["label"] in ("blunder", "mistake"):
            x = s[(r["label"], kind(tac[k], sw[k]))]
            x[0] += 1
            x[1] += r["loss"]
            if r["silent"]:
                x[2] += 1
                x[3] += r["loss"]
    out += ["", "== his blunders and mistakes by what the stored lines do (a line counts when its settled balance swings by 2 pawns or more, or by 1 with a proven win; + for him is a win): moves | points | silent moves | silent points | % of all his lost points, silent",
            *[f"{a}: {b} | {x[0]} | {x[1]:.1f} | {x[2]} | {x[3]:.1f} | {100 * x[3] / total:.2f}" for (a, b), x in sorted(s.items(), key=lambda q: -q[1][3])]]
    out += silent_errors(base, total)
    out += targets(base, sw, total)
    print("\n".join(out))
    (C.SCRATCH / "b_shape.out").write_text("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
