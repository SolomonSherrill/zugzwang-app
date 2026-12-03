"""EFFECTS-1 C: which effects are worth saying (EVAL.md "EFFECTS-1", "C: worth saying"). No engine.

    python tools/effects1/worth.py features   # every half-A and half-B lasting effect after F1-F22, with C's measures: .work/effects1/worth_effects.pkl
    python tools/effects1/worth.py features --draw   # the same with F1-F10 (the fixes in the code when half A was drawn, before F11 and
                                              # F12): .work/effects1/worth_effects_draw.pkl, the draw's population
    python tools/effects1/worth.py draw       # half A's labelled sample (36 a family, 12 a size band) from worth_effects_draw.pkl:
                                              # .work/effects1/worth_marks.key.jsonl, worth_marks.set.txt
    python tools/effects1/worth.py choose     # every candidate rule on half A, the choice, its figures on half B (worth.out)
    python tools/effects1/worth.py cfixes     # C's fixes F13-F22 on the marked effects and on half B (cfixes.out)
    python tools/effects1/worth.py drawcheck  # half A drawn again from F1-F10's and F1-F12's populations, against the key (draw_check.out)
    (features prints one line: features.out, features_draw.out)

The line's shape (fixed in the plan): the largest effect that passes the rule; a second only when it makes a trade-off with the first (a
gain and a cost), passes the rule and is at least half the first's size ("{gain} but {cost}"); never two gains, never two costs.
"""
from __future__ import annotations

import itertools
import json
import os
import pickle
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402
import numpy as np  # noqa: E402

from tools.effects1 import common as E  # noqa: E402
from tools.effects1 import fixes as X  # noqa: E402
from tools.effects1 import marks as MK  # noqa: E402
from zugzwang.positional import features as F  # noqa: E402

BANDS = ((0.05, 0.10), (0.10, 0.20), (0.20, float("inf")))
PER_FAMILY = 36
PER_BAND = 12
SIZES = (0.05, 0.10, 0.15, 0.20, 0.30)
LASTING = ("sign", "size")
FREEDOM = ("off", "on")
FORCED = ("off", "only+recapture", "only+recapture+check")
CARD = ("off", "on")
COVERAGE_MIN = 0.20
PER_FAMILY_MIN = 6
SECOND_RATIO = 0.5
FREEDOM_CONCEPTS = {"knight_mob": (chess.KNIGHT,), "bishop_mob": (chess.BISHOP,), "bishop_scope": (chess.BISHOP,),
                    "rook_mob": (chess.ROOK,), "rook_open": (chess.ROOK,), "rook_half_open": (chess.ROOK,),
                    "queen_mob": (chess.QUEEN,), "restricted": (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)}


def band(size: float) -> int:
    return next(k for k, (lo, hi) in enumerate(BANDS) if lo <= size < hi)


def freedom(p0: chess.Board, a: chess.Board, y: chess.Move, colour: bool, kinds) -> str | None:
    """'freed' when a piece of the side with at most 1 safe move before has at least 3 after; 'cut' for the reverse (the moved piece
    followed to its new square; a piece gone after is not counted)."""
    out = None
    for s in chess.scan_forward(sum(p0.pieces_mask(k, colour) for k in kinds)):
        t = y.to_square if s == y.from_square else s
        pa = a.piece_at(t)
        if pa is None or pa.color != colour or pa.piece_type != p0.piece_type_at(s):
            continue
        n0, n1 = len(F.safe_moves(p0, s)), len(F.safe_moves(a, t))
        if n0 <= 1 and n1 >= 3:
            return "freed"
        if n0 >= 3 and n1 <= 1:
            out = "cut"
    return out


def _features(args):
    """C's measures for one move's lasting effects after B's fixes."""
    it, effs, facts, prev_cap = args
    b = chess.Board(it["fen"])
    y = chess.Move.from_uci(it["uci"])
    p0 = X.baseline(b, y)
    a = b.copy(stack=False)
    a.push(y)
    recapture = facts["capture"] and prev_cap == chess.square_name(y.to_square)
    out = []
    for r, e in enumerate(effs):
        fr = None
        if e["concept"] in FREEDOM_CONCEPTS:
            colour = b.turn if e["own"] else not b.turn
            fr = freedom(p0, a, y, colour, FREEDOM_CONCEPTS[e["concept"]])
        out.append({**e, "size": abs(e["ds"]), "ratio": e["dl"] / e["ds"] if e["ds"] else 0.0, "freedom": fr, "rank": r})
    return out, {"only": facts["legal"] == 1, "recapture": bool(recapture), "check": facts["in_check"]}


def population(fixes, ef=None) -> dict:
    """Every move's lasting effects through the fixes, with C's measures (the population C draws from and the rules read)."""
    from multiprocessing import Pool
    ef = ef or X.Effects()
    jobs, idx = [], []
    for i, it in enumerate(ef.items):
        effs = [e for e in ef.effects(i, fixes) if e["lasting"]]
        idx.append(i)
        jobs.append((it, effs, ef.facts[i], ef.d["prev_capture_on"][i]))
    with Pool(E.WORKERS, initializer=os.nice, initargs=(5,)) as pool:
        res = pool.map(_features, jobs, chunksize=512)
    return {"i": idx, "effects": [r[0] for r in res], "move": [r[1] for r in res], "card": [ef.d["card"][i] is not None for i in idx],
            "half": [ef.items[i]["half"] for i in idx], "keys": [ef.d["keys"][i] for i in idx], "source": [ef.items[i]["source"] for i in idx]}


def cmd_features(draw: bool = False):
    t0 = time.time()
    fixes, path = (X.REMARK_FIXES, "worth_effects_draw.pkl") if draw else (X.C_ALL, "worth_effects.pkl")
    out = population(fixes)
    res = out["effects"]
    idx = out["i"]
    pickle.dump(out, open(E.DATA / path, "wb"), protocol=5)
    print(f"C's measures for {len(idx)} moves, {sum(len(r) for r in res)} lasting effects after "
          f"{'F1-F10 (the draw)' if draw else 'B and C fixes (F1-F22)'}; "
          f"{time.time() - t0:.0f}s ({E.WORKERS} workers), load {E.load_avg()}")


# ---------------------------------------------------------------- the rule

def passes(e: dict, rule: tuple, mv: dict, card: bool) -> bool:
    s, lasting, free, forced, card_rule = rule
    if card_rule == "on" and card:
        return False
    if forced != "off" and (mv["only"] or mv["recapture"] or (forced.endswith("check") and mv["check"])):
        return False
    if free == "on" and e.get("freedom"):
        return True
    if e["size"] < s:
        return False
    if lasting == "size" and abs(e["dl"]) < s:
        return False
    return True


def line(effs: list[dict], rule: tuple, mv: dict, card: bool) -> list[dict]:
    """The named effects: the largest that passes; a second only when it makes a trade-off with it (one a gain, the other a cost), passes
    too, and is at least half the first's size; the gain is said first."""
    ok = [e for e in effs if passes(e, rule, mv, card)]
    if not ok:
        return []
    first = ok[0]
    for e in ok[1:]:
        if (e["ds"] > 0) != (first["ds"] > 0) and e["size"] >= SECOND_RATIO * first["size"]:
            return [first, e] if first["ds"] > 0 else [e, first]          # said "{gain} but {cost}"
    return [first]


def say(san: str, named: list[dict]) -> str:
    if len(named) == 2:
        return f"{san} {named[0]['phrase']} but {named[1]['phrase']}."
    return f"{san} {named[0]['phrase']}."


RULES = list(itertools.product(SIZES, LASTING, FREEDOM, FORCED, CARD))


def cmd_draw():
    d = pickle.load(open(E.DATA / "worth_effects_draw.pkl", "rb"))
    rows = draw_rows(d, X.Effects())
    with open(E.DATA / "worth_marks.key.jsonl", "w") as f:
        for s in rows:
            f.write(json.dumps(s) + "\n")
    E.SCRATCH.mkdir(parents=True, exist_ok=True)
    (E.SCRATCH / "worth_marks.set.txt").write_text("# id\tplatform game id\tply\tform\tmove\tfamily\tconcept\tside\tsize band\n" + "".join(
        f"{s['id']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\t{s['family']}\t{s['concept']}\t{'own' if s['own'] else 'their'}\t{s['band']}\n"
        for s in rows))
    print(f"drawn {len(rows)} half-A effects (one per game)")


def draw_rows(d: dict, ef, quiet: bool = False) -> list[dict]:
    pool = defaultdict(list)          # (family, band) -> [(order, n, r)]
    for n, i in enumerate(d["i"]):
        if d["half"][n] != 0:
            continue
        key, ply, form = d["keys"][n]
        for r, e in enumerate(d["effects"][n]):
            side = "own" if e["own"] else "their"
            o = E.sha(f"effects1-worth:{key}:{ply}:{form}:{e['concept']}:{side}")
            pool[(e["family"], band(e["size"]))].append((o, n, r))
    for v in pool.values():
        v.sort()
    used, chosen = set(), []
    for fam in X.SIX:
        got = Counter()
        want = {k: PER_BAND for k in range(len(BANDS))}
        # a band with fewer than 12: the rest from the next band up, then down
        avail = {k: len({d["keys"][n][0] for _, n, _ in pool[(fam, k)]}) for k in range(len(BANDS))}
        for k in range(len(BANDS)):
            short = max(0, want[k] - avail[k])
            want[k] -= short
            for j in list(range(k + 1, len(BANDS))) + list(range(k - 1, -1, -1)):   # the next band up, then down
                extra = min(short, avail[j] - want[j])
                if extra > 0:
                    want[j] += extra
                    short -= extra
        for k in range(len(BANDS)):
            for o, n, r in pool[(fam, k)]:
                if got[k] >= want[k]:
                    break
                key = d["keys"][n][0]
                if key in used:
                    continue
                used.add(key)
                got[k] += 1
                chosen.append((fam, k, n, r))
        if not quiet:
            print(f"{X.FAMILY_NAMES[fam]}: drawn per band {[got[k] for k in range(len(BANDS))]}; available effects per band "
                  f"{[len(pool[(fam, k)]) for k in range(len(BANDS))]}")
    rows = []
    for m, (fam, k, n, r) in enumerate(chosen, 1):
        i = d["i"][n]
        it = ef.items[i]
        e = d["effects"][n][r]
        rows.append({"id": f"W{m:03d}", "key": it["key"], "ply": it["ply"], "form": it["form"], "source": it["source"], "fen": it["fen"],
                     "uci": it["uci"], "san": it["san"], "sentence": f"{it['san']} {e['phrase']}.", "family": fam, "band": k,
                     "concept": e["concept"], "own": e["own"], "up": e["up"], "n": n, "r": r, "stored_after": it["stored_after"]})
    # the parts are shuffled by the item's own order so a part mixes families
    rows.sort(key=lambda s: E.sha(f"effects1-worth-part:{s['key']}:{s['ply']}:{s['form']}"))
    for m, s in enumerate(rows, 1):
        s["id"] = f"W{m:03d}"
    return rows


def population_weights(d):
    """Half A's effects per (family, band): the labelled ones stand for them (inverse draw probability)."""
    cnt = Counter()
    for n in range(len(d["i"])):
        if d["half"][n] == 0:
            for e in d["effects"][n]:
                cnt[(e["family"], band(e["size"]))] += 1
    return cnt


def cmd_choose():
    t0 = time.time()
    d = pickle.load(open(E.DATA / "worth_effects.pkl", "rb"))
    key = [json.loads(l) for l in open(E.DATA / "worth_marks.key.jsonl")]
    marks = MK.read_marks("worth_marks")
    lab, gone = [], []
    for s in key:
        v = MK.verdicts(marks[s["id"]]) if s["id"] in marks else None
        if v is None or v["n"] < 3:
            continue
        # the labelled effect as the fixes now give it (F1-F22): silent ones drop out; a reworded one keeps its label
        now = [e for e in d["effects"][s["n"]] if e["concept"] == s["concept"] and e["own"] == s["own"]]
        if not now:
            gone.append(s["id"])
            continue
        s = {**s, "r": now[0]["rank"], "phrase_now": now[0]["phrase"]}
        lab.append((s, v))
    pop = population_weights(d)
    drawn = Counter((s["family"], s["band"]) for s, _ in lab)
    w = {k: pop[k] / drawn[k] for k in drawn}
    A = [n for n in range(len(d["i"])) if d["half"][n] == 0]
    B = [n for n in range(len(d["i"])) if d["half"][n] == 1]
    print(f"# EFFECTS-1 C (2026-12-03): the worth-saying rule, chosen on half A ({len(A)} moves) from {len(RULES)} candidates, "
          f"judged on half B ({len(B)} moves)")
    print(f"labelled half-A effects: {len(lab)} of {len(key)} (three markers each); worth score = mean of yes 1, partly 1/2, no 0")
    print(f"silent after the fixes, so not used ({len(gone)}): {' '.join(gone)}")
    rew = [s["id"] for s, _ in lab if s["sentence"] != f"{s['san']} {s['phrase_now']}."]
    print(f"reworded by C's fixes, label kept ({len(rew)}): {' '.join(rew)}")
    print("labels by family: " + "; ".join(
        f"{X.FAMILY_NAMES[f]} n {sum(1 for s, _ in lab if s['family'] == f)}, true {sum(v['true'] for s, v in lab if s['family'] == f)}, "
        f"worth yes {sum(v['worth'] for s, v in lab if s['family'] == f)}, yes or partly {sum(v['worth_yp'] for s, v in lab if s['family'] == f)}, "
        f"mean score {np.mean([v['worth_score'] for s, v in lab if s['family'] == f]):.3f}" for f in X.SIX))
    print("labels by size band (all families): " + "; ".join(
        f"{BANDS[k][0]}-{BANDS[k][1]} n {sum(1 for s, _ in lab if s['band'] == k)}, mean score "
        f"{np.mean([v['worth_score'] for s, v in lab if s['band'] == k]):.3f}" for k in range(len(BANDS))))
    res = []
    for rule in RULES:
        cov = sum(1 for n in A if line(d["effects"][n], rule, d["move"][n], d["card"][n])) / len(A)
        kept, fam_kept = [], Counter()
        for s, v in lab:
            n = s["n"]
            named = line(d["effects"][n], rule, d["move"][n], d["card"][n])
            if any(e["concept"] == s["concept"] and e["own"] == s["own"] and e["rank"] == s["r"] for e in named):
                kept.append((s, v))
                fam_kept[s["family"]] += 1
        wt = sum(w[(s["family"], s["band"])] for s, _ in kept)
        score = sum(w[(s["family"], s["band"])] * v["worth_score"] for s, v in kept) / wt if wt else 0.0
        true = sum(w[(s["family"], s["band"])] * v["true"] for s, v in kept) / wt if wt else 0.0
        ok = cov >= COVERAGE_MIN and all(fam_kept[f] >= PER_FAMILY_MIN for f in X.SIX)
        res.append((rule, cov, score, true, len(kept), min(fam_kept[f] for f in X.SIX), ok))
    print(f"\nevery rule (size, lasting, freedom, forced, card): coverage = share of half-A moves with a line; score and true over the "
          f"labelled effects it names (weighted to half A); eligible = coverage >= {COVERAGE_MIN} and >= {PER_FAMILY_MIN} labelled effects "
          f"named in each family")
    for rule, cov, score, true, k, mn, ok in sorted(res, key=lambda r: -r[2]):
        print(f"  {rule}: coverage {cov:.3f}, worth score {score:.3f}, true {true:.3f}, labelled named {k} (fewest in a family {mn})"
              f"{'' if ok else '  [not eligible]'}")
    elig = [r for r in res if r[6]]
    best = max(r[2] for r in elig)
    tied = [r for r in elig if r[2] >= best - 0.01]
    choice = max(tied, key=lambda r: r[1])
    rule = choice[0]
    print(f"\nCHOSEN: {rule} (worth score {choice[2]:.3f}, coverage {choice[1]:.3f}, true {choice[3]:.3f}); "
          f"{len(tied)} eligible rules within 0.01 of the best score {best:.3f}, the one with the most coverage taken")
    base = next(r for r in res if r[0] == (0.05, "sign", "off", "off", "off"))
    print(f"beside it, no rule (every lasting effect, the line's shape): coverage {base[1]:.3f}, worth score {base[2]:.3f}, true {base[3]:.3f}")
    json.dump({"rule": list(rule)}, open(E.DATA / "worth_rule.json", "w"))
    for name, idx in (("half A", A), ("half B", B)):
        lines = [line(d["effects"][n], rule, d["move"][n], d["card"][n]) for n in idx]
        has = [l for l in lines if l]
        form = Counter("trade-off" if len(l) == 2 else "one" for l in has)
        fam = Counter(l[0]["family"] for l in has)
        src = Counter(d["source"][n] for n, l in zip(idx, lines) if l)
        print(f"{name}: moves with a line {len(has)} of {len(idx)} ({len(has) / len(idx):.3f}); effects per line "
              f"{np.mean([len(l) for l in has]):.2f}; forms {dict(form)}; by the first effect's family: "
              + ", ".join(f"{X.FAMILY_NAMES[f]} {fam[f]}" for f in X.SIX)
              + "; by source: " + ", ".join(f"{k} {v}" for k, v in src.most_common()))
    print(f"\n{time.time() - t0:.0f}s, load {E.load_avg()}")


def cmd_cfixes():
    """C's fixes (F13-F22), each alone on top of B's (F1-F12) and all together: on C's 216 marked effects (by the markers' majority on
    true) and on half B's moves (moves with a lasting effect)."""
    t0 = time.time()
    ef = X.Effects()
    key = [json.loads(l) for l in open(E.DATA / "worth_marks.key.jsonl")]
    marks = MK.read_marks("worth_marks")
    sets = [(f, X.ALL | {f}) for f in X.C_FIXES] + [("all of C's", X.C_ALL)]

    def find(i, s, fixes):
        for e in ef.effects(i, fixes):
            if e["concept"] == s["concept"] and e["own"] == s["own"] and e["lasting"]:
                return e["phrase"]
        return None

    print(f"# EFFECTS-1 C (2026-12-03): C's fixes on C's {len(key)} marked half-A effects and on half B (no engine)")
    base = {s["id"]: find(s["n"], s, X.ALL) for s in key}
    true = {s["id"]: MK.verdicts(marks[s["id"]])["true"] for s in key}
    print(f"marked effects already silent with B's F1-F12 (the draw was made with F1-F10, before F11 and F12 were in the code): "
          f"{sum(v is None for v in base.values())} (false by the markers {sum(1 for k, v in base.items() if v is None and not true[k])})")
    print("fix: marked false -> silent / reworded / same; marked true -> same / reworded / silent (of those said with F1-F12)")
    for name, fixes in sets:
        c = Counter()
        for s in key:
            old = base[s["id"]]
            if old is None:
                continue
            new = find(s["n"], s, fixes)
            c[(true[s["id"]], "silent" if new is None else "same" if new == old else "reworded")] += 1
        print(f"  {name}: {c[(False, 'silent')]} / {c[(False, 'reworded')]} / {c[(False, 'same')]}; "
              f"{c[(True, 'same')]} / {c[(True, 'reworded')]} / {c[(True, 'silent')]}")
    B = [i for i, it in enumerate(ef.items) if it["half"] == 1]

    def moves_with(fixes):
        return sum(1 for i in B if any(e["lasting"] for e in ef.effects(i, fixes)))

    nb = moves_with(X.ALL)
    print(f"\nhalf B ({len(B)} moves): with a lasting effect after F1-F12 {nb} ({nb / len(B):.3f})")
    for name, fixes in sets:
        n = moves_with(fixes)
        print(f"  {name}: {n} ({n / len(B):.3f}), {n - nb:+d}")
    print(f"\n{time.time() - t0:.0f}s (one process), load {E.load_avg()}")


def cmd_drawcheck():
    """Decided item 8: the draw made again from the population built with F1-F10 and with F1-F12, each against the marked key."""
    ef = X.Effects()
    key = [json.loads(l) for l in open(E.DATA / "worth_marks.key.jsonl")]

    def ident(s):
        return (s["key"], s["ply"], s["form"], s["concept"], s["own"], s["sentence"])

    print(f"# EFFECTS-1 C (2026-12-03): half A drawn again from each population, against the marked key ({len(key)} items; "
          f"compared by content: game, ply, form, concept, side, sentence; and by id)")
    marked = {ident(s) for s in key}
    for tag, fixes in (("F1-F10", X.REMARK_FIXES), ("F1-F12", X.ALL)):
        rows = draw_rows(population(fixes, ef), ef, quiet=True)
        drawn = {ident(s) for s in rows}
        same_ids = len(rows) == len(key) and all(a["id"] == b["id"] and ident(a) == ident(b) for a, b in zip(rows, key))
        print(f"  {tag}: drawn {len(rows)}; marked items not drawn {len(marked - drawn)}, drawn items not marked {len(drawn - marked)}; "
              f"{'the same items under the same ids' if same_ids else 'ids differ'}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "features":
        cmd_features(draw="--draw" in a)
    else:
        {"draw": cmd_draw, "choose": cmd_choose, "cfixes": cmd_cfixes, "drawcheck": cmd_drawcheck}[a[0]]()
