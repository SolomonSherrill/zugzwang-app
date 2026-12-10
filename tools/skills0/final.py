"""SKILLS-0 D (COACH.md "SKILLS-0", S5, S5′, S6): what is kept, from B's summary and D's tally; the final table of shares. No engine.

    python tools/skills0/final.py      # review/scratch/skills0/d_kept.out; .work/skills0/d_kept.json

An area is kept if its labels pass D. A subgroup is kept if (a) its labels pass D, (b) it has enough moves, (c) it holds on both halves,
(d) something in the app could train it (S5); S5′: a kept subgroup keeps its moves even when its area fails. Every costly move outside a
kept area or kept subgroup is "other mistakes" (areas below the bar taken out of S3's order: with none kept, all of them). Shares as S6.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from tools.points0.analyse import summarise, weights  # noqa: E402
from tools.skills0 import areas as AR  # noqa: E402
from tools.skills0 import common as C  # noqa: E402
from tools.skills0 import labels as LB  # noqa: E402


def main() -> int:
    summary = json.loads((C.DATA / "b_summary.json").read_text())
    tally = json.loads((C.DATA / "d_tally.json").read_text())
    out = ["SKILLS-0 D: what is kept (S5, S5′). An area: its labels pass D (rate of yes verdicts at least 0.85). A subgroup: (a) its "
           "labels pass D, (b) enough moves (S5 b), (c) holds on both halves (S5 c), (d) something could train it (S5 d).", ""]
    kept_areas = [a for a in LB.AREAS if tally.get(f"area:{a}", {}).get("pass")]
    out.append("Areas:")
    for a in LB.AREAS:
        t = tally.get(f"area:{a}")
        out.append(f"  {LB.AREA_NAMES[a]:28s} D {t['yes']:2d} yes of {t['n']:2d} moves, {t['rate']:.2f} of 20  "
                   + ("KEPT" if a in kept_areas else "below the bar: its moves fall to the next rule (S5); "
                      + ("positional play's go to other mistakes" if a == "positional" else "taken out of the order")))
    out += ["", "Subgroups (the candidates D marked; the rest of each split and those without enough moves are never candidates):"]
    kept_subs = []
    for k, s in summary["subgroups"].items():
        t = tally.get(f"sub:{k}")
        if t is None:
            continue
        a_ok, b_ok, c_ok, d_ok = t["pass"], s["enough"], s["holds"], bool(s["train"])
        keep = a_ok and b_ok and c_ok and d_ok
        why = [] if keep else [w for w, ok in (("(a) D below the bar", a_ok), ("(b) not enough", b_ok),
                                               ("(c) does not hold on both halves", c_ok), ("(d) nothing to train it", d_ok)) if not ok]
        if keep:
            kept_subs.append(k)
        out.append(f"  {LB.AREA_NAMES[s['area']]:26s} {s['split']:13s} {s['name']:32s} D {t['yes']:2d} yes of {t['n']:2d} moves, {t['rate']:.2f} of 20  "
                   f"holds {'yes' if c_ok else 'no ':3s}  " + ("KEPT" if keep else "merged: " + "; ".join(why)))
    # the final table: kept subgroups (S5′), kept areas' other moves, other mistakes, small losses
    games, by = AR.load()
    fam_count = __import__("collections").Counter(mv["family"] for g in games for mv in by[g["key"]] if mv.get("area") == "openings")
    top_fams = {f for f, _ in fam_count.most_common(AR.TOP_FAMILIES) if f}
    ks = [(k, summary["subgroups"][k]) for k in kept_subs]
    # a move in two kept subgroups of different splits of one area (none expected: S5′ keeps each subgroup's moves) counts once,
    # under the first in this order
    def area_cat(a):
        return LB.AREA_NAMES[a] + (" (the rest)" if any(s["area"] == a for _, s in ks) else "")
    cats = [f"{LB.AREA_NAMES[s['area']]}: {s['name']}" for _, s in ks] + [area_cat(a) for a in kept_areas] \
        + ["other mistakes", "small losses"]

    def cat(mv):
        if "area" not in mv:
            return "small losses"
        for k, s in ks:
            if mv["area"] == s["area"] and AR.subgroup(mv, s["split"], top_fams) == s["name"]:
                return f"{LB.AREA_NAMES[s['area']]}: {s['name']}"
        if mv["area"] in kept_areas:
            return area_cat(mv["area"])
        return "other mistakes"
    cut = AR.cut_of(games, by, cats, cat)
    halves = np.array([g["half"] for g in games])
    rng = np.random.default_rng(C.SEED)
    masks = {"P": np.ones(len(games), dtype=bool), "A": halves == 0, "B": halves == 1}
    S = {k: summarise(cut, m, weights(rng, int(m.sum()), C.N_BOOT)) for k, m in masks.items()}
    tv, _ = AR.trend_verdict(cut, games, halves, rng)
    out += ["", f"The final table (S6 after S5 and S5′): shares of all his points lost ({S['P']['total']:,.2f} in {len(games):,} games), "
            f"pooled [95 %], each half, points per game, the rank (by points), the trend.", ""]
    final = []
    order = sorted(range(len(cats)), key=lambda j: -S["P"]["points"][j])
    rank = {j: r + 1 for r, j in enumerate(order)}
    for j, c in enumerate(cats):
        P, A, B = S["P"], S["A"], S["B"]
        out.append(f"  {c:58s} {P['points'][j]:8.2f} {100 * P['share'][j]:5.1f} % [{100 * P['lo'][j]:.1f}, {100 * P['hi'][j]:.1f}]  "
                   f"A {100 * A['share'][j]:5.1f} %  B {100 * B['share'][j]:5.1f} %  per game {P['points'][j] / len(games):.4f}  "
                   f"rank {rank[j]:2d}  moves {int(P['moves'][j]):6d}  games {int(P['games_with'][j]):5d}  {tv[j]}")
        final.append({"cat": c, "points": float(P["points"][j]), "share": float(P["share"][j]), "lo": float(P["lo"][j]),
                      "hi": float(P["hi"][j]), "A": float(A["share"][j]), "B": float(B["share"][j]), "moves": int(P["moves"][j]),
                      "games": int(P["games_with"][j]), "per_game": float(P["points"][j] / len(games)), "rank": rank[j], "trend": tv[j]})
    # S5 (d) and S6: per kept subgroup, what could train it, and the miss rate where the coach stores its moments
    out += ["", "Per kept subgroup: what could train it (S5 d), and how often he misses it (S6: the stored coach moments of its theme, "
            "missed of all; only threat and chance themes have them).", ""]
    for k, s in ks:
        rk = (f"threat:{s['name']}" if (s["area"], s["split"]) == ("defending", "threat theme")
              else f"chance:{s['name']}" if s["area"] == "tactics" else None)
        r = summary["rates"].get(rk) if rk else None
        miss = (f"misses {r['missed']} of {r['missed'] + r['caught']} = {r['rate']:.3f} [95 %: {r['wilson'][0]:.3f}, {r['wilson'][1]:.3f}]"
                if r else "no miss rate: " + ("the coach stores no chance moments for mates" if rk else "not a theme the coach stores"))
        out.append(f"  {LB.AREA_NAMES[s['area']] + ': ' + s['name']:58s} trained by: {s['train']}; {miss}")
    (C.SCRATCH / "d_kept.out").write_text("\n".join(out) + "\n")
    (C.DATA / "d_kept.json").write_text(json.dumps({"kept_areas": kept_areas, "kept_subgroups": kept_subs, "final": final,
                                                    "tally": tally}, indent=1))
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
