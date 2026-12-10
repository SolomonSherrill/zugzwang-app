"""SKILLS-0 B (COACH.md "SKILLS-0", S2-S6): the areas' and candidate subgroups' points, shares (pooled with a game-bootstrap interval,
each half), trends, the subgroup rule's (b) to (d), and the themes' miss rates. Reads .work/skills0/b_moves.jsonl.gz and b_games.jsonl.gz
(labels.py). No engine.

    python tools/skills0/areas.py [--drop area,area]      # review/scratch/skills0/b_areas.out, b_subgroups.out, b_moves.set.txt.gz,
                                                          # .work/skills0/b_summary.json (for D, E, F and G)
--drop: S5's merge, the areas whose labels failed D taken out of S3's order (their moves fall to the next rule that holds).
"""
from __future__ import annotations

import gzip
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from tools.points0.analyse import Cut, summarise, trend, weights, wilson  # noqa: E402
from tools.skills0 import common as C  # noqa: E402
from tools.skills0 import labels as LB  # noqa: E402

MIN_MOVES, MIN_GAMES, MIN_HALF = 40, 30, 15          # S5 (b)
#: the rest of a split (no theme, a family outside the top 8, no family the concepts favour): never a candidate (decided for the owner:
#: "other" is not something a player can read or train); reported as the rest of its area
REMAINDERS = frozenset({"other", "other families", "other against you"})
TOP_FAMILIES = 8                                     # S4 openings

#: S5 (d): what in the app could train each split's subgroups
TRAIN = {
    ("tactics", "theme"): "Puzzles by the matching Lichess theme; Practice (his own positions)",
    ("defending", "part"): "Puzzles by the matching Lichess theme and Practice (their threats); Practice (pieces left loose)",
    ("defending", "threat theme"): "Puzzles by the matching Lichess theme; Practice (his own positions)",
    ("defending", "piece"): "Practice (his own positions)",
    ("defending", "how"): "Practice (his own positions)",
    ("openings", "family"): "the opening trainer (his families); Practice",
    ("openings", "since"): "the opening trainer; Practice",
    ("endgames", "material"): "Puzzles' endgame themes; Practice",
    ("converting", "lead"): "Practice and Spar from the position",
    ("worse", "deficit"): "Practice and Spar from the position",
    ("attacking", "how"): "Practice (his own positions)",
    ("positional", "family"): "Practice (his own positions)",
}
SPLITS = {"tactics": ["theme"], "defending": ["part", "threat theme", "piece", "how"], "openings": ["family", "since"],
          "endgames": ["material"], "converting": ["lead"], "worse": ["deficit"], "attacking": ["how"],
          "positional": ["family"], "time": []}


def _theme(themes, mate) -> str:
    return LB.theme_group(list(themes or []), None, bool(mate))


def subgroup(mv: dict, split: str, top_fams: set[str]) -> str | None:
    """S4: the move's subgroup in *split* (None where the split does not apply to it)."""
    a = mv["area"]
    if a == "tactics" and split == "theme":
        if mv.get("missed_themes") is not None:
            return _theme(mv["missed_themes"], (mv.get("missed_mate") or [False])[0])
        t = mv.get("th_me") or [[], False, None]
        return _theme(t[0], t[1])
    if a == "defending":
        if split == "part":
            return {"threats": "their threats", "loose": "your pieces left loose"}[mv["part"]]
        if split == "threat theme" and mv["part"] == "threats":
            if mv.get("allowed_themes") is not None:
                g = _theme(mv["allowed_themes"], (mv.get("allowed_mate") or [False])[0])
            else:
                t = mv.get("th_opp") or [[], False, None]
                g = _theme(t[0], t[1])
            return "hanging pieces against you" if g == "loose pieces" else g + " against you"
        if split in ("piece", "how") and mv["part"] == "loose":
            piece, how = LB.loose_split(mv["fen"], mv["played"], (mv.get("reply") or [""])[0])
            return piece if split == "piece" else how
        return None
    if a == "openings":
        if split == "family":
            return mv["family"] if mv["family"] in top_fams else "other families"
        if split == "since":
            return LB.since_group(mv["book"], mv["since"])
    if a == "endgames" and split == "material":
        return LB.endgame_material(mv["fen"])
    if a == "converting" and split == "lead":
        return LB.lead_group(mv["lead"])
    if a == "worse" and split == "deficit":
        return LB.lead_group(mv["lead"], worse=True)
    if a == "attacking" and split == "how":
        import chess
        b = chess.Board(mv["fen"])
        return "a check you didn't give" if mv["best"] and b.gives_check(chess.Move.from_uci(mv["best"])) else "a piece brought to their king"
    if a == "positional" and split == "family":
        return mv.get("pfam") or "other"
    return None


def load():
    games = [json.loads(line) for line in gzip.open(C.DATA / "b_games.jsonl.gz", "rt")]
    games = [g for g in games if "drop" not in g and "error" not in g and g.get("n_moves", 0) > 0]   # as POINTS-0: a game with no move of his out
    by = defaultdict(list)
    for line in gzip.open(C.DATA / "b_moves.jsonl.gz", "rt"):
        mv = json.loads(line)
        by[mv["key"]].append(mv)
    return games, by


def reassign(by: dict, drop: frozenset) -> None:
    """S5: the areas in *drop* taken out of S3's order; positional play's moves to "other mistakes"."""
    if not drop:
        return
    for mvs in by.values():
        for mv in mvs:
            if "area" in mv:
                f = {k: mv[k] for k in ("time_low", "allowed", "missed", "forcing_opp", "forcing_me", "hung", "book", "phase", "wp",
                                        "best_at_king", "played_at_king")}
                mv["area"], mv["part"] = LB.area(f, drop)


def cut_of(games, by, cats, cat_of, total_of=None) -> Cut:
    ix = {c: j for j, c in enumerate(cats)}
    G = np.zeros((len(games), len(cats)))
    M = np.zeros((len(games), len(cats)))
    T = np.zeros(len(games))
    for i, g in enumerate(games):
        for mv in by[g["key"]]:
            if total_of is None or total_of(mv):
                T[i] += mv["L"]
            c = cat_of(mv)
            if c is not None and c in ix:
                G[i, ix[c]] += mv["L"]
                M[i, ix[c]] += 1
    return Cut("cut", cats, G, M, T)


def trend_verdict(cut, games, halves, rng) -> tuple[list[str], dict]:
    """S6: growing / shrinking when the slope's interval excludes zero on both halves with the same sign, else steady."""
    tA = trend(cut, games, halves == 0, rng)
    tB = trend(cut, games, halves == 1, rng)
    tP = trend(cut, games, np.ones(len(games), dtype=bool), rng)
    out = []
    for j in range(len(cut.cats)):
        if not tA or not tB:
            out.append("steady")
        elif tA["lo"][j] > 0 and tB["lo"][j] > 0:
            out.append("growing")
        elif tA["hi"][j] < 0 and tB["hi"][j] < 0:
            out.append("shrinking")
        else:
            out.append("steady")
    return out, {"pooled": tP, "A": tA, "B": tB}


def rates(games) -> dict:
    """S6: per theme group, the copy's stored coach moments missed of all (missed and caught), chances and threats."""
    from zugzwang.core import coach as CO
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    runs = {g["run_id"] for g in games}
    cnt = Counter()
    for run_id, js in con.execute("SELECT run_id, moments_json FROM coach_moments"):
        if run_id not in runs or not js:
            continue
        for m in CO.moments_from_json(js):
            g = _theme(m.themes, m.mate)
            if m.kind == "threat":
                g = "hanging pieces against you" if g == "loose pieces" else g + " against you"
            cnt[(m.kind, g, m.outcome)] += 1
    con.close()
    out = {}
    for (kind, g, _) in list(cnt):
        mi, ca = cnt[(kind, g, "missed")], cnt[(kind, g, "caught")]
        out[f"{kind}:{g}"] = {"missed": mi, "caught": ca, "rate": mi / (mi + ca) if mi + ca else None,
                              "wilson": wilson(mi, mi + ca)}
    return out


def fmt_pct(x):
    return f"{100 * x:.1f} %"


def main() -> int:
    drop = frozenset()
    if "--drop" in sys.argv:
        drop = frozenset(a for a in sys.argv[sys.argv.index("--drop") + 1].split(",") if a)
    suffix = "" if not drop else "_merged"
    games, by = load()
    reassign(by, drop)
    halves = np.array([g["half"] for g in games])
    rng = np.random.default_rng(C.SEED)
    n = len(games)
    W = {"P": weights(rng, n, C.N_BOOT)}
    masks = {"P": np.ones(n, dtype=bool), "A": halves == 0, "B": halves == 1}
    W["A"] = weights(rng, int(masks["A"].sum()), C.N_BOOT)
    W["B"] = weights(rng, int(masks["B"].sum()), C.N_BOOT)
    allL = sum(mv["L"] for g in games for mv in by[g["key"]])
    out = [f"SKILLS-0 B: the areas (S3, one per costly move, L >= {C.COSTLY}); shares of all his points lost; 95 % game-bootstrap "
           f"intervals ({C.N_BOOT} resamples, seed {C.SEED}); halves by the coach's half_of. Population: {n:,} games, "
           f"{sum(len(by[g['key']]) for g in games):,} moves of his, {allL:,.2f} points lost."
           + (f" MERGED (S5): {', '.join(sorted(drop))} taken out of the order." if drop else ""), ""]
    areas = [a for a in LB.AREAS if a not in drop] + (["other"] if "positional" in drop else [])
    cats = areas + ["small losses"]

    def cat_area(mv):
        return mv.get("area", "small losses")
    cut = cut_of(games, by, cats, cat_area)
    S = {k: summarise(cut, masks[k], W[k]) for k in ("P", "A", "B")}
    tv, tr = trend_verdict(cut, games, halves, rng)
    out.append(f"{'area':28s} {'points':>9s} {'share [95 %]':>22s} {'half A [95 %]':>22s} {'half B [95 %]':>22s} {'per game':>9s} "
               f"{'moves':>7s} {'games':>6s} {'rank':>4s}  trend (share a year: pooled [A lo, hi] [B lo, hi])")
    summary = {"population": {"games": n, "moves": int(sum(len(by[g['key']]) for g in games)), "points": allL},
               "drop": sorted(drop), "areas": {}, "subgroups": {}, "rates": {}}
    for j, c in enumerate(cats):
        P, A, B = S["P"], S["A"], S["B"]
        t = tr["pooled"]
        ts = (f"{tv[j]:9s} {t['slope'][j]:+.3f} [{tr['A']['lo'][j]:+.3f}, {tr['A']['hi'][j]:+.3f}] "
              f"[{tr['B']['lo'][j]:+.3f}, {tr['B']['hi'][j]:+.3f}]") if t else tv[j]
        name = LB.AREA_NAMES.get(c, c)
        out.append(f"{name:28s} {P['points'][j]:9.2f} {fmt_pct(P['share'][j]):>8s} [{100 * P['lo'][j]:.1f}, {100 * P['hi'][j]:.1f}] "
                   f"{fmt_pct(A['share'][j]):>8s} [{100 * A['lo'][j]:.1f}, {100 * A['hi'][j]:.1f}] "
                   f"{fmt_pct(B['share'][j]):>8s} [{100 * B['lo'][j]:.1f}, {100 * B['hi'][j]:.1f}] {P['points'][j] / n:9.3f} {int(P['moves'][j]):7d} "
                   f"{int(P['games_with'][j]):6d} {int(P['rank'][j]):4d}  {ts}")
        summary["areas"][c] = {"name": name, "points": P["points"][j], "share": P["share"][j], "lo": P["lo"][j], "hi": P["hi"][j],
                               "A": A["share"][j], "B": B["share"][j], "A_lo": A["lo"][j], "A_hi": A["hi"][j],
                               "B_lo": B["lo"][j], "B_hi": B["hi"][j], "moves": int(P["moves"][j]),
                               "games": int(P["games_with"][j]), "rank": int(P["rank"][j]), "trend": tv[j],
                               "slope": float(t["slope"][j]) if t else None, "per_game": P["points"][j] / n}
    out += ["", "Months in the trends (at least 10 games): " + (", ".join(tr["pooled"]["months"]) if tr["pooled"] else "none"), ""]
    # ── the subgroups ──
    sub = [f"SKILLS-0 B: the candidate subgroups (S4) and S5's (b) enough (at least {MIN_MOVES} costly moves in {MIN_GAMES} games, "
           f"{MIN_HALF} on each half), (c) holds on both halves (each half's share of the area inside the other half's 95 % interval), "
           f"(d) what could train it. The rank is within the split, by points. (a), the markers, is D's (d_tally.out). Shares: of the area's points (pooled [95 %], half A, half B) "
           f"and of all his points; trend of the share of all his points." + (f" MERGED: {', '.join(sorted(drop))}." if drop else ""), ""]
    fam_count = Counter(mv["family"] for g in games for mv in by[g["key"]] if mv.get("area") == "openings")
    top_fams = {f for f, _ in fam_count.most_common(TOP_FAMILIES) if f}
    for a in areas:
        for split in SPLITS.get(a, []):
            seen = Counter()
            for g in games:
                for mv in by[g["key"]]:
                    if mv.get("area") == a:
                        s = subgroup(mv, split, top_fams)
                        if s is not None:
                            seen[s] += mv["L"]
            scats = [s for s, _ in seen.most_common()]
            if not scats:
                continue

            def cat_s(mv, a=a, split=split):
                return subgroup(mv, split, top_fams) if mv.get("area") == a else None

            def in_area(mv, a=a):
                return mv.get("area") == a              # S5 (c): the share of its AREA's points (for Defending's parts too)
            ca = cut_of(games, by, scats, cat_s, total_of=in_area)
            call = cut_of(games, by, scats, cat_s)
            SA = {k: summarise(ca, masks[k], W[k]) for k in ("P", "A", "B")}
            Sall = summarise(call, masks["P"], W["P"])
            SallA = summarise(call, masks["A"], W["A"])
            SallB = summarise(call, masks["B"], W["B"])
            tvs, _ = trend_verdict(call, games, halves, rng)
            nA = ca.M[masks["A"]].sum(axis=0)
            nB = ca.M[masks["B"]].sum(axis=0)
            sub.append(f"== {LB.AREA_NAMES[a]}, by {split} (could train it: {TRAIN.get((a, split), '-')})")
            sub.append(f"  {'subgroup':34s} {'moves':>6s} {'games':>6s} {'A':>5s} {'B':>5s} {'of the area [95 %]':>24s} {'half A':>8s} "
                       f"{'half B':>8s} {'of all [95 %]':>20s} {'A':>6s} {'B':>6s} {'points':>8s} {'/game':>6s} {'rank':>4s}  enough holds trend")
            for j, s in enumerate(scats):
                P, A_, B_ = SA["P"], SA["A"], SA["B"]
                enough = (P["moves"][j] >= MIN_MOVES and P["games_with"][j] >= MIN_GAMES and nA[j] >= MIN_HALF and nB[j] >= MIN_HALF
                          and s not in REMAINDERS)
                holds = bool(A_["lo"][j] <= B_["share"][j] <= A_["hi"][j] and B_["lo"][j] <= A_["share"][j] <= B_["hi"][j])
                sub.append(f"  {s:34s} {int(P['moves'][j]):6d} {int(P['games_with'][j]):6d} {int(nA[j]):5d} {int(nB[j]):5d} "
                           f"{fmt_pct(P['share'][j]):>8s} [{100 * P['lo'][j]:.1f}, {100 * P['hi'][j]:.1f}] {fmt_pct(A_['share'][j]):>8s} "
                           f"{fmt_pct(B_['share'][j]):>8s} {fmt_pct(Sall['share'][j]):>7s} [{100 * Sall['lo'][j]:.1f}, {100 * Sall['hi'][j]:.1f}] "
                           f"{fmt_pct(SallA['share'][j]):>6s} {fmt_pct(SallB['share'][j]):>6s} {P['points'][j]:8.2f} {P['points'][j] / n:6.3f} "
                           f"{int(Sall['rank'][j]):4d}  {('rest' if s in REMAINDERS else 'yes' if enough else 'no'):6s} "
                           f"{'yes' if holds else 'no':5s} {tvs[j]}")
                summary["subgroups"][f"{a}|{split}|{s}"] = {
                    "area": a, "split": split, "name": s, "moves": int(P["moves"][j]), "games": int(P["games_with"][j]),
                    "nA": int(nA[j]), "nB": int(nB[j]), "of_area": P["share"][j], "lo": P["lo"][j], "hi": P["hi"][j],
                    "A": A_["share"][j], "B": B_["share"][j], "of_all": Sall["share"][j], "of_all_lo": Sall["lo"][j],
                    "of_all_hi": Sall["hi"][j], "of_all_A": SallA["share"][j], "of_all_B": SallB["share"][j], "points": P["points"][j], "enough": bool(enough), "holds": holds,
                    "rest": s in REMAINDERS,
                    "trend": tvs[j], "train": TRAIN.get((a, split))}
            sub.append("")
    R = rates(games)
    summary["rates"] = R
    sub.append("== The themes' miss rates (S6; the copy's stored coach moments, version 3: missed of missed and caught, Wilson 95 %)")
    for k in sorted(R):
        r = R[k]
        if r["rate"] is not None:
            sub.append(f"  {k:44s} missed {r['missed']:5d} of {r['missed'] + r['caught']:5d}  {r['rate']:.3f} "
                       f"[{r['wilson'][0]:.3f}, {r['wilson'][1]:.3f}]")
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / f"b_areas{suffix}.out").write_text("\n".join(out) + "\n")
    (C.SCRATCH / f"b_subgroups{suffix}.out").write_text("\n".join(sub) + "\n")
    with gzip.open(C.SCRATCH / f"b_moves{suffix}.set.txt.gz", "wt") as f:
        f.write("# platform key, ply, L, area, part (costly moves, L >= 0.10; every other move of his is a small loss)\n")
        for g in games:
            for mv in by[g["key"]]:
                if "area" in mv:
                    f.write(f"{mv['key']}\t{mv['ply']}\t{mv['L']:.6f}\t{mv['area']}\t{mv['part'] or ''}\n")

    def conv(o):
        if isinstance(o, (np.floating, np.integer)):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
        if isinstance(o, tuple):
            return list(o)
        raise TypeError(type(o))
    (C.DATA / f"b_summary{suffix}.json").write_text(json.dumps(summary, default=conv, indent=1))
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
