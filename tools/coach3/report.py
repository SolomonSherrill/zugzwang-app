"""COACH-3 B: the tables (tools/coach3/measure.py's stages first). Every figure is over positions keyed by platform game
id + stored ply (listed in review/scratch/coach3/b_positions.set.txt).

Run: .venv/bin/python -m tools.coach3.report --main <checkout> [--steering <COACH-1 steering.json>]

Definitions (fixed 2026-12-01 before any result was seen):
- p(m): Maia-3's probability of move m at the label, the owner's side at his Lichess-scale rating.
- loss(m): the coach's win probability after the best move minus after m, Stockfish 18 depth 10 (measure.py).
- The sound set S: the moves searched whose loss is within the budget (his level's, 0.05, COACH-2 B); a move nobody
  searched (Maia under 1 % at every label and outside the engine's 8) is never in S.
- A move points at a Focus item when it carries the item's theme on the item's side (COACH-2 B: a threat item, the
  threat it sets; a chance item, the chance it leaves him), proven as gate P proves (measure.py).
- Q_c: the pointed moves of S with p(m) >= c (c = 0: no Maia filter, every searched move).
- The base coach: Maia's distribution restricted to S, renormalised.
- Preferences, each a distribution over moves at a position where Q_c is not empty (else the base): "always" (Q_c only,
  in proportion to p); "with probability q" (q of "always", 1 - q of the base); "reweight w" (p times w on Q_c, over S).
- Moments a game: the expected number of positions where the chosen move points, over the games of the set.
- Humanlike: the chosen move's mean Maia probability, E[p(m)], against Maia's own sampling, sum p(m)^2.
- Evaluation given up: the chosen move's mean loss minus the base coach's, per move (win probability).

The defaults' rule (fixed before any result): on the seeded half A of the games (the first byte of sha1("coach3-half:" + id) even), among
every (cut-off, preference) measured, the one with the most moments a game such that (1) its chosen moves' mean Maia
probability is at least 0.80 of the base coach's and (2) it gives up at most 0.005 win probability a move on average
against the base; ties go to the higher cut-off, then the simpler preference. Judged on half B with the same figures.
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

BUDGET = 0.05
CUTOFFS = (0.0, 0.01, 0.02, 0.05, 0.10, 0.20)
ITEMS = (("threat", "hangingPiece", "Loose pieces against you"), ("threat", "mateIn1", "Mates in one against you"),
         ("chance", "hangingPiece", "Your own loose pieces"))
PREFS = (("always", None), ("probability", 0.25), ("probability", 0.5), ("reweight", 3.0), ("reweight", 10.0))
TAU = 0.01           # the fallback's controlled randomness: weight exp(-loss / TAU) over the engine's sound moves


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def half(key: str) -> str:
    return "A" if hashlib.sha1(("coach3-half:" + key).encode()).digest()[0] % 2 == 0 else "B"


def points(c: dict, items) -> list[str]:
    out = []
    for kind, theme, _t in items:
        if theme in (c.get("threat") if kind == "threat" else c.get("chance")) or []:
            out.append(f"{kind}:{theme}")
    return out


def norm(w: dict) -> dict:
    s = sum(w.values())
    return {m: v / s for m, v in w.items()} if s > 0 else {}


class Pos:
    """One position at one label: the candidates' loss and pointing, Maia's probabilities."""
    def __init__(self, key, ply, cands, probs, items, budget=BUDGET, mode="sound"):
        self.key, self.ply = key, ply
        self.p = dict(probs)
        self.loss = {c["move"]: c["loss"] for c in cands}
        self.top8 = {c["move"] for c in cands if c.get("top8")}
        self.pt = {c["move"]: points(c, items) for c in cands if c["loss"] <= budget}
        self.S = {m for m in self.loss if self.loss[m] <= budget}
        best = min(self.loss, key=self.loss.get) if self.loss else None
        if mode == "sample":       # the base coach is Maia's own sample (over the moves searched, ~99 % of its mass)
            w = {m: self.p.get(m, 0.0) for m in self.loss if self.p.get(m, 0.0) > 0}
        else:                      # the base coach is Maia within the sound set
            w = {m: max(self.p.get(m, 0.0), 1e-4) for m in self.S}
        self.base = norm(w) or ({best: 1.0} if best else {})

    def Q(self, c, only=None, top8_only=False):
        return {m for m in self.S if self.pt.get(m) and self.p.get(m, 0.0) >= c and (not top8_only or m in self.top8)
                and (only is None or only in self.pt[m])}

    def policy(self, pref, c, only=None):
        q = self.Q(c, only)
        if not q:
            return self.base, q
        kind, k = pref
        qd = norm({m: max(self.p.get(m, 0.0), 1e-4) for m in q})
        if kind == "always":
            return qd, q
        if kind == "probability":
            mix = defaultdict(float)
            for m, v in qd.items():
                mix[m] += k * v
            for m, v in self.base.items():
                mix[m] += (1 - k) * v
            return dict(mix), q
        if kind == "reweight":
            return norm({m: self.base[m] * (k if m in q else 1.0) for m in self.base}), q
        raise ValueError(kind)

    def fallback(self, pointed=True, only=None):
        s8 = {m for m in self.S if m in self.top8}
        if not s8:
            return {min(self.loss, key=self.loss.get): 1.0}, set()
        q8 = {m for m in s8 if self.pt.get(m) and (only is None or only in self.pt[m])} if pointed else set()
        pool = q8 or s8
        return norm({m: math.exp(-self.loss[m] / TAU) for m in pool}), q8


def stats_for(ps: list[Pos], games: int, pick):
    mom = hl = loss = base_loss = base_hl = 0.0
    n = 0
    for x in ps:
        pol, q = pick(x)
        mom += sum(v for m, v in pol.items() if m in q)
        hl += sum(v * x.p.get(m, 0.0) for m, v in pol.items())
        loss += sum(v * x.loss.get(m, 0.0) for m, v in pol.items())
        base_loss += sum(v * x.loss.get(m, 0.0) for m, v in x.base.items())
        base_hl += sum(v * x.p.get(m, 0.0) for m, v in x.base.items())
        n += 1
    return {"moments": mom / games, "hl": hl / n, "baseHl": base_hl / n, "loss": loss / n, "given": (loss - base_loss) / n}


def main():
    main_root = Path(arg("--main", str(ROOT)))
    wd = main_root / ".work" / "coach3"
    pos = json.loads((wd / "positions.json").read_text())
    maia = json.loads((wd / "maia_23m.json").read_text())
    eng = {f"{r['key']}:{r['ply']}": r for r in json.loads((wd / "engine.json").read_text())}
    P = {f"{o['key']}:{o['ply']}": o for o in pos["positions"]}
    keys = [k for k in P if k in eng]
    out = []
    w = out.append
    games_all = {P[k]["key"] for k in keys}
    games_c2 = {P[k]["key"] for k in keys if P[k]["c2"]}
    w(f"# COACH-3 B: the pointed coach on the owner's games (a copy of the newest backup; tools/coach3/)")
    w(f"positions: {len(keys)} (the opponent to move, not book, not decided) in {len(games_all)} games of the sha1 rule "
      f"({pos['games']} games drawn; games with no such position add none); {sum(1 for k in keys if P[k]['c2'])} of them "
      f"COACH-2 B's, in {len(games_c2)} of its 389 games. His side for Maia: Lichess {maia['him']} ({pos['place']['source']}).")
    # ── 1. COACH-2 B reproduced ─────────────────────────────────────────────────────────────────────────────────────
    st = arg("--steering")
    w("")
    w("## 1. COACH-2 B's figure reproduced (without Maia's filter; budget 0.05; any of the three items)")
    if st:
        res = json.loads(Path(st).read_text())
        either = set()
        for r in res:
            for c in r["cands"]:
                if c["loss"] <= 0.05 and points({**c, "threat": c["threat"], "chance": c["chance"]}, ITEMS):
                    either.add((r["key"], r["ply"]))
        w(f"- from COACH-1 B's cache (steering.json, {len(res)} positions): {len(either)} positions, "
          f"{len(either) / 389:.2f} a game, in {len({k for k, _ in either})} of 389 games")
    for label, sel, ng in (("this run's search, COACH-2 B's positions, the engine's 8 only",
                            [k for k in keys if P[k]["c2"]], 389),
                           ("this run's search, COACH-2 B's positions, every move searched",
                            [k for k in keys if P[k]["c2"]], 389),
                           ("this run's search, the newest copy's positions, the engine's 8 only", keys, len(games_all))):
        top8 = "8 only" in label
        hit = set()
        for k in sel:
            for c in eng[k]["cands"]:
                if c["loss"] <= BUDGET and (c.get("top8") or not top8) and points(c, ITEMS):
                    hit.add(k)
        w(f"- {label}: {len(hit)} positions, {len(hit) / ng:.2f} a game, in {len({P[k]['key'] for k in hit})} of {ng} games")
    labels = [int(x) for x in maia["labels"]]
    start = int(arg("--start", 1900))
    mode = arg("--mode", "sound")
    w("")
    w(f"Mode: {mode} ({'every move within the sound set: the base coach is Maia within it' if mode == 'sound' else 'the sound set binds the pointed move only: otherwise the coach plays Maia\u2019s own sample'}).")
    def build(lab, sel, items=ITEMS, budget=BUDGET):
        return [Pos(P[k]["key"], P[k]["ply"], eng[k]["cands"], maia["res"].get(k, {}).get(str(lab), []), items, budget,
                    mode) for k in sel]
    # ── 2. how often a pointed move exists ──────────────────────────────────────────────────────────────────────────
    w("")
    w(f"## 2. How often a pointed move exists, by Maia's cut-off (label {start}, the start for him; budget {BUDGET})")
    w("A position counts when Q_c is not empty. 'Maia's first' is Maia's most likely move pointing; 'Maia samples one'")
    w("is the chance Maia's own sampling (unfiltered) plays a pointed move. Cost: the cheapest pointed move's mean loss.")
    w("")
    w("| cut-off | item | positions | a game | games with one | cheapest's mean loss | Maia's first points | Maia samples one, a game |")
    w("|---|---|---|---|---|---|---|---|")
    xs = build(start, keys)
    G = len(games_all)
    for c in CUTOFFS:
        for only in [None] + [f"{k}:{t}" for k, t, _ in ITEMS]:
            hit = [x for x in xs if x.Q(c, only)]
            cost = statistics.mean(min(x.loss[m] for m in x.Q(c, only)) for x in hit) if hit else 0
            first = sum(1 for x in hit if x.p and max(x.p, key=x.p.get) in x.Q(c, only))
            samp = sum(sum(x.p.get(m, 0) for m in x.Q(c, only)) for x in xs)
            name = "any of the three" if only is None else only
            w(f"| {c:.2f} | {name} | {len(hit)} | {len(hit) / G:.2f} | {len({x.key for x in hit})} of {G} | {cost:.3f} | "
              f"{first} | {samp / G:.2f} |")
    # ── 3. ways to prefer it ────────────────────────────────────────────────────────────────────────────────────────
    w("")
    w(f"## 3. Ways to prefer it, at each label measured (all three items; budget {BUDGET})")
    base_is = ("Maia within the sound set" if mode == "sound"
               else "Maia's own sample over the moves searched")
    w(f"Moments a game; E[p] of the chosen move against the base coach's ({base_is}) and Maia's own")
    w("sampling (sum p^2, unfiltered); evaluation given up a move against the base.")
    w("")
    w("| label | half | cut-off | preference | moments a game | E[p] chosen | E[p] base | E[p] Maia's own | given up a move |")
    w("|---|---|---|---|---|---|---|---|---|")
    table = {}
    for lab in labels:
        for hv in ("A", "B"):
            sel = [k for k in keys if half(P[k]["key"]) == hv]
            g = len({P[k]["key"] for k in sel})
            xs = build(lab, sel)
            own = statistics.mean(sum(v * v for v in x.p.values()) for x in xs)
            for c in CUTOFFS:
                for pref in PREFS:
                    s = stats_for(xs, g, lambda x: x.policy(pref, c))
                    table[(lab, hv, c, pref)] = s
                    if lab in (start - 200, start, start + 200) or (c in (0.0, 0.02, 0.05) and pref[0] == "always"):
                        pn = pref[0] + ("" if pref[1] is None else f" {pref[1]:g}")
                        w(f"| {lab} | {hv} | {c:.2f} | {pn} | {s['moments']:.2f} | {s['hl']:.3f} | {s['baseHl']:.3f} | "
                          f"{own:.3f} | {s['given']:.4f} |")
    # ── the defaults ────────────────────────────────────────────────────────────────────────────────────────────────
    w("")
    w(f"## The defaults by the rule (chosen on half A at label {start}, judged on half B)")
    simple = {("always", None): 0, ("probability", 0.25): 2, ("probability", 0.5): 1, ("reweight", 3.0): 3, ("reweight", 10.0): 4}
    ok = []
    for c in CUTOFFS:
        for pref in PREFS:
            s = table[(start, "A", c, pref)]
            if s["hl"] >= 0.80 * s["baseHl"] and s["given"] <= 0.005:
                ok.append((s["moments"], c, -simple[pref], pref))
    ok.sort(reverse=True)
    if ok:
        m, c, _s, pref = ok[0]
        a, b = table[(start, "A", c, pref)], table[(start, "B", c, pref)]
        w(f"- chosen: cut-off {c:.2f}, preference {pref[0]}{'' if pref[1] is None else ' ' + format(pref[1], 'g')}")
        for hv, s in (("A", a), ("B", b)):
            w(f"  - half {hv}: {s['moments']:.2f} moments a game; E[p] {s['hl']:.3f} against the base's {s['baseHl']:.3f} "
              f"({s['hl'] / s['baseHl']:.2f}); given up {s['given']:.4f} a move; constraints "
              f"{'hold' if s['hl'] >= 0.8 * s['baseHl'] and s['given'] <= 0.005 else 'DO NOT hold'}")
        w("- the next five on half A: " + "; ".join(
            f"c {cc:.2f} {pp[0]}{'' if pp[1] is None else ' ' + format(pp[1], 'g')} {mm:.2f}" for mm, cc, _x, pp in ok[1:6]))
        json.dump({"cutoff": c, "pref": pref, "start": start}, open(wd / f"defaults_{mode}.json", "w"))
        filt = [o for o in ok if o[1] > 0]
        if filt and filt[0] != ok[0]:
            m2, c2, _s2, pref2 = filt[0]
            a2, b2 = table[(start, "A", c2, pref2)], table[(start, "B", c2, pref2)]
            w(f"- the best with Maia's filter (a cut-off above 0): cut-off {c2:.2f}, {pref2[0]}"
              f"{'' if pref2[1] is None else ' ' + format(pref2[1], 'g')}: half A {a2['moments']:.2f} moments a game, E[p] "
              f"{a2['hl']:.3f} ({a2['hl'] / a2['baseHl']:.2f}), given up {a2['given']:.4f}; half B {b2['moments']:.2f}, "
              f"E[p] {b2['hl']:.3f} ({b2['hl'] / b2['baseHl']:.2f}), given up {b2['given']:.4f}")
            json.dump({"cutoff": c2, "pref": pref2, "start": start}, open(wd / f"defaults_{mode}_filtered.json", "w"))
    else:
        w("- no option meets both constraints on half A")
    # ── strength: what the coach loses a move ───────────────────────────────────────────────────────────────────────
    w("")
    w("## Strength: the mean loss a move (win probability, depth 10) on these positions")
    w("His opponents' moves (the move played, searched with the others) against Maia at each label: unfiltered (over the")
    w("probability mass searched, its share given) and the base coach (" + ("Maia within the sound set" if mode == "sound"
      else "Maia's own sample over the moves searched") + "), and the pointed coach")
    w("with the defaults.")
    opp = statistics.mean(next((c["loss"] for c in eng[k]["cands"] if c["move"] == P[k]["played"]), 0.0) for k in keys)
    opp_bl = sum(1 for k in keys if next((c["loss"] for c in eng[k]["cands"] if c["move"] == P[k]["played"]), 0.0) > 0.20)
    w(f"- his opponents: {opp:.4f} a move; a move losing more than 0.20 in {opp_bl} of {len(keys)} positions "
      f"({opp_bl / len(keys):.3f})")
    w("")
    dp = wd / f"defaults_{mode}_filtered.json"
    dp = dp if dp.exists() else wd / f"defaults_{mode}.json"
    dft = json.load(open(dp)) if dp.exists() else None
    w(f"The pointed coach: {dp.name if dft else 'no defaults'}.")
    w("")
    w("| label | Maia unfiltered | mass searched | over 0.20, a position | base coach | pointed coach (defaults) |")
    w("|---|---|---|---|---|---|")
    for lab in labels:
        xs = build(lab, keys)
        mass = statistics.mean(sum(v for m, v in x.p.items() if m in x.loss) for x in xs)
        unf = statistics.mean(sum(v * x.loss[m] for m, v in x.p.items() if m in x.loss) /
                              max(1e-9, sum(v for m, v in x.p.items() if m in x.loss)) for x in xs)
        bl = statistics.mean(sum(v for m, v in x.p.items() if m in x.loss and x.loss[m] > 0.20) for x in xs)
        base = statistics.mean(sum(v * x.loss[m] for m, v in x.base.items()) for x in xs)
        pc = ""
        if dft:
            pref = tuple(dft["pref"])
            pc = f"{statistics.mean(sum(v * x.loss[m] for m, v in x.policy(pref, dft['cutoff'])[0].items()) for x in xs):.4f}"
        w(f"| {lab} | {unf:.4f} | {mass:.3f} | {bl:.3f} | {base:.4f} | {pc} |")
    # ── 4. the fallback ─────────────────────────────────────────────────────────────────────────────────────────────
    w("")
    w(f"## 4. The fallback: Stockfish with controlled randomness (the engine's 8, within the budget, weight exp(-loss/{TAU}))")
    xs = build(start, keys)
    for pointed in (False, True):
        mom = hl = ls = 0.0
        for x in xs:
            pol, q = x.fallback(pointed)
            mom += sum(v for m, v in pol.items() if m in q)
            hl += sum(v * x.p.get(m, 0.0) for m, v in pol.items())
            ls += sum(v * x.loss[m] for m, v in pol.items())
        w(f"- {'pointing (always, when one of its 8 points)' if pointed else 'not pointing'}: {mom / G:.2f} moments a game; "
          f"its moves' mean Maia probability (label {start}) {hl / len(xs):.3f}; mean loss {ls / len(xs):.4f} a move")
    for fp in sorted(wd.glob("fallback_*.json")):
        fb = json.loads(fp.read_text())
        mom = ls = hl = 0.0
        n = 0
        for x in xs:
            k = f"{x.key}:{x.ply}"
            mv = fb["moves"].get(k)
            l_mv = x.loss.get(mv, fb["loss"].get(k, {}).get(mv)) if mv else None
            q8 = [m for m in x.S if m in x.top8 and x.pt.get(m)]
            if q8:
                pick = min(q8, key=lambda m: x.loss[m])
                mom += 1
                ls += x.loss[pick]
                hl += x.p.get(pick, 0.0)
            elif l_mv is not None:
                ls += l_mv
                hl += x.p.get(mv, 0.0)
            n += 1
        lim = [x.loss.get(fb["moves"].get(f"{x.key}:{x.ply}"), fb["loss"].get(f"{x.key}:{x.ply}", {}).get(fb["moves"].get(f"{x.key}:{x.ply}")))
               for x in xs]
        lim = [v for v in lim if v is not None]
        if dft:
            st_ = stats_for(xs, G, lambda x: x.policy(tuple(dft["pref"]), dft["cutoff"]))
            w(f"- beside it, the Maia coach with the defaults (cut-off {dft['cutoff']:.2f}, {dft['pref'][0]}) on the same "
              f"{len(xs)} positions: {st_['moments']:.2f} moments a game, mean loss {st_['loss']:.4f} a move, its moves' "
              f"mean Maia probability {st_['hl']:.3f}")
        w(f"- Stockfish limited (UCI_Elo {fb['elo']}, {fb['ms']} ms a move), the fallback as built: its own move "
          f"{statistics.mean(lim):.4f} a move ({sum(1 for v in lim if v > 0.20)} of {len(lim)} over 0.20); pointing "
          f"(the cheapest pointed move of its 8 when one exists, else its own move): {mom / G:.2f} moments a game, mean loss "
          f"{ls / n:.4f} a move, its moves' mean Maia probability (label {start}) {hl / n:.3f}")
    # ── 79M beside it ───────────────────────────────────────────────────────────────────────────────────────────────
    m79 = wd / "maia_79m.json"
    if m79.exists():
        m = json.loads(m79.read_text())
        w("")
        w(f"## 79M beside 23M on a sample ({len(m['res'])} positions, sha1 order), label {start}")
        ks = [k for k in m["res"] if k in eng]
        x23 = build(start, ks)
        x79 = [Pos(P[k]["key"], P[k]["ply"], eng[k]["cands"], m["res"][k].get(str(start), []), ITEMS) for k in ks]
        g = len({P[k]["key"] for k in ks})
        same = sum(1 for a, b in zip(x23, x79) if a.p and b.p and max(a.p, key=a.p.get) == max(b.p, key=b.p.get))
        w(f"- the same most likely move in {same} of {len(ks)}")
        for c in (0.02, 0.05):
            h23 = sum(1 for x in x23 if x.Q(c)); h79 = sum(1 for x in x79 if x.Q(c))
            w(f"- cut-off {c:.2f}: a pointed move exists in {h23} (23M) and {h79} (79M) of {len(ks)} positions")
    # ── 5. time per move ────────────────────────────────────────────────────────────────────────────────────────────
    tp = wd / "timing.json"
    if tp.exists():
        t = json.loads(tp.read_text())
        w("")
        w("## 5. The coach's time per move (tools/coach3/pointed.py, the app's pipeline, one engine thread)")
        for part in ("maia", "engine", "threat", "total"):
            v = sorted(r[part] for r in t["runs"])
            w(f"- {part}: median {1000 * v[len(v) // 2]:.0f} ms, p95 {1000 * v[int(0.95 * (len(v) - 1))]:.0f} ms, "
              f"longest {1000 * v[-1]:.0f} ms ({len(v)} positions)")
        w(f"- this Mac: {t['machine']}; load average at the start {t['load'][0]:.2f}, at the end {t['loadEnd'][0]:.2f}")
    text = "\n".join(out) + "\n"
    dst = Path(arg("--out", str(ROOT / "review" / "scratch" / "coach3" / f"b_measure_{mode}.out")))
    dst.write_text(text)
    with (dst.parent / "b_positions.set.txt").open("w") as fh:
        fh.write("# COACH-3 B: every position measured, platform game id + stored ply (0-based); c2 = one of COACH-2 B's\n")
        for k in sorted(keys):
            fh.write(f"{P[k]['key']} {P[k]['ply']}{' c2' if P[k]['c2'] else ''}\n")
    print(text)


if __name__ == "__main__":
    main()
