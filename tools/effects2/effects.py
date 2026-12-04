"""EFFECTS-2 B: every move's effects (EFFECTS-1's, fixed, and the new ones) and its combined line (EVAL.md "EFFECTS-2", "B"). No engine.

    python tools/effects2/effects.py build    # half B and his half-A moves: .work/effects2/effects2.pkl (5 workers)
    python tools/effects2/effects.py dfalse > review/scratch/effects2/dfalse.out   # EFFECTS-1 D's 420 items (its 15 false) now
    python tools/effects2/effects.py fixes > review/scratch/effects2/fixes.out      # each switch alone on D's 420 items
    python tools/effects2/effects.py read > review/scratch/effects2/read_items.out  # his EFFECTS-1 read's 20 items now
    python tools/effects2/effects.py rates > review/scratch/effects2/rates.out      # half B: each effect and fix, lines by length

The effects of a move: EFFECTS-1's lasting effects through F1-F22 (`tools/effects1/fixes.py` C_ALL), then G1-G5, W1 and W2
(`board.py`), kept when they pass C's rule as a test per effect (size >= 0.10 pawns, the line delta at least as large); and the new
effects N1-N6 whenever said. Not said twice: N2 beside EFFECTS-1's "develops", N3 beside the attack on their king, N5 beside "saves a
hanging ..." for the same unit, N1 beside "attacks ... with a cheaper one" and "attacks an undefended ..." for the same unit (the units
the move newly put in that state all among N1's targets).

The line (part one's hand-written order): gains first by rank, then by size; a cost only last after "but", at most one; at most three.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import time
from collections import Counter
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.effects1 import common as E1  # noqa: E402
from tools.effects1 import fixes as X  # noqa: E402
from tools.effects2 import board as G  # noqa: E402
from tools.effects2 import common as E  # noqa: E402
from tools.effects2 import wording as W  # noqa: E402
from tools.eval0 import concepts as K  # noqa: E402

from zugzwang.core.move_effects.effects import (  # noqa: E402,F401  EFFECTS-3 B: moved to the core, imported here unchanged
    ALL, B_SWITCHES, MAX_LINE, PART1, PART1_SWITCHES, RANK, SAVES, SIZE, SWITCHES, _join_attack, _merge_saves, combine, move_effects,
    phase_of, say,
)


def _job(args):
    it, old, facts, prev_cap = args
    effs = move_effects(it, old, facts, prev_cap)
    return effs, combine(effs)


def _job2b(args):
    """B's effects (every switch) for one move; on half B also part one's and each B switch alone, as phrase lists (rates_b)."""
    it, old, facts, prev_cap = args
    effs = move_effects(it, old, facts, prev_cap, ALL)
    alone = None
    if it["half"] == 1:
        alone = {"part1": [e["phrase"] for e in move_effects(it, old, facts, prev_cap, PART1)]}
        for s in B_SWITCHES:
            alone[s] = [e["phrase"] for e in move_effects(it, old, facts, prev_cap, PART1 | {s})]
    return effs, combine(effs), alone


def cmd_build2b():
    """Part two's B: every move's effects with B1-B5 (all of EVAL-0's moves: half B, his half A and half A's Lichess moves) into
    .work/effects2/effects2b.pkl; half B's part-one effects and each B switch alone into .work/effects2/alone2b.pkl (rates_b)."""
    t0 = time.time()
    from tools.effects2 import phases as PHS
    ef = X.Effects()
    phases = PHS.load()
    jobs, fell_back = [], 0
    for i in range(len(ef.items)):
        old = [e for e in ef.effects(i, X.C_ALL) if e["lasting"]]
        it = ef.items[i]
        if not it.get("phase"):
            p = PHS.phase(phases, it["key"], it["ply"]) if it["source"] in ("owner", "his") else None
            fell_back += p is None
            it = {**it, "phase": p or it.get("bphase")}
        jobs.append((it, old, ef.facts[i], ef.d["prev_capture_on"][i]))
    t1 = time.time()
    with Pool(E.WORKERS, initializer=os.nice, initargs=(5,)) as pool:
        res = pool.map(_job2b, jobs, chunksize=256)
    E.DATA.mkdir(parents=True, exist_ok=True)
    idx = list(range(len(ef.items)))
    out = {"i": idx, "effects": [r[0] for r in res], "line": [r[1] for r in res], "keys": [ef.d["keys"][i] for i in idx],
           "half": [ef.items[i]["half"] for i in idx], "source": [ef.items[i]["source"] for i in idx],
           "phase": [j[0].get("phase") or j[0].get("bphase") for j in jobs]}
    pickle.dump(out, open(E.DATA / "effects2b.pkl", "wb"), protocol=5)
    pickle.dump({i: r[2] for i, r in enumerate(res) if r[2] is not None}, open(E.DATA / "alone2b.pkl", "wb"), protocol=5)
    print(f"phases: the stored one, else Lichess's divider on his games (phases.py), else the board's phase: {fell_back} moves")
    print(f"EFFECTS-2B effects for {len(idx)} moves (B1-B5 on; half B also part one's and each switch alone); EFFECTS-1's effects "
          f"{t1 - t0:.0f}s in one process, the boards {time.time() - t1:.0f}s ({E.WORKERS} workers); load {E.load_avg()}")


def load2b():
    return pickle.load(open(E.DATA / "effects2b.pkl", "rb"))


def cmd_pawnlines():
    """B4, counted on half A first: every rank or file effect of a piece (rook_seventh, rook_open, rook_half_open, either side) said of a
    pawn move (EFFECTS-1's effects after F1-F22 and C's rule per effect), classed (a) a pawn put on the rook's file, (b) one taken off it,
    (c) neither (silent under B4)."""
    t0 = time.time()
    ef = X.Effects()
    cnt, ex = Counter(), {}
    moves = 0
    for i, it in enumerate(ef.items):
        if it["half"] != 0:
            continue
        b = chess.Board(it["fen"])
        y = chess.Move.from_uci(it["uci"])
        if b.piece_type_at(y.from_square) != chess.PAWN:
            continue
        effs = [e for e in ef.effects(i, X.C_ALL) if e["lasting"] and e["concept"] in W.LINES
                and abs(e["ds"]) >= SIZE and abs(e["dl"]) >= SIZE]
        if not effs:
            continue
        moves += 1
        a = b.copy(stack=False)
        a.push(y)
        p0 = X.baseline(b, y)
        for e in effs:
            side = b.turn if e["own"] else not b.turn
            cls, ph, good = W.pawn_line(b, y, a, p0, e["concept"], side)
            if cls != "c" and good != (e["ds"] > 0):
                cls = "c (direction)"
            k = (e["concept"], "own" if e["own"] else "theirs", "up" if e["up"] else "down", e["phrase"], cls)
            cnt[k] += 1
            ex.setdefault(k, f"{it['key']} ply {it['ply']} {it['form']} {it['san']}" + (f" -> {ph}" if ph else ""))
    print("# EFFECTS-2B B4 (2026-12-04): half A, pawn moves with a rank or file effect of a piece (EFFECTS-1's effects after F1-F22 and C's "
          "rule per effect); class (a) the pawn move put a pawn on the rook's file, (b) took one off it, (c) neither: silent under B4")
    print(f"pawn moves with such an effect: {moves}; effects: {sum(cnt.values())}")
    by = Counter()
    for k, n in cnt.items():
        by[k[4]] += n
    print("by class: " + ", ".join(f"{c} {n}" for c, n in sorted(by.items())))
    print("\nconcept, side, direction, EFFECTS-1's phrase, class: effects (an example: platform game id, ply, form, move -> B4's phrase)")
    for k, n in sorted(cnt.items(), key=lambda kv: -kv[1]):
        print(f"  {k[0]:15s} {k[1]:6s} {k[2]:4s} {k[3]!r:45s} {k[4]:14s} {n:6d}   e.g. {ex[k]}")
    print(f"\n{time.time() - t0:.0f}s, one process; load {E.load_avg()}")


def population_indices(ef) -> list[int]:
    """Half B, and his half-A moves (the ticks page's)."""
    return [i for i, it in enumerate(ef.items) if it["half"] == 1 or it["source"] in ("owner", "his")]


def cmd_build():
    t0 = time.time()
    from tools.effects2 import phases as PHS
    ef = X.Effects()
    idx = population_indices(ef)
    phases = PHS.load()
    jobs, fell_back = [], 0
    for i in idx:
        old = [e for e in ef.effects(i, X.C_ALL) if e["lasting"]]
        it = ef.items[i]
        if not it.get("phase"):                  # his moves: Lichess's divider on the game (phases.py), else the board's phase
            p = PHS.phase(phases, it["key"], it["ply"])
            fell_back += p is None
            it = {**it, "phase": p or it.get("bphase")}
        jobs.append((it, old, ef.facts[i], ef.d["prev_capture_on"][i]))
    t1 = time.time()
    with Pool(E.WORKERS, initializer=os.nice, initargs=(5,)) as pool:
        res = pool.map(_job, jobs, chunksize=256)
    E.DATA.mkdir(parents=True, exist_ok=True)
    out = {"i": idx, "effects": [r[0] for r in res], "line": [r[1] for r in res], "keys": [ef.d["keys"][i] for i in idx],
           "half": [ef.items[i]["half"] for i in idx], "source": [ef.items[i]["source"] for i in idx]}
    pickle.dump(out, open(E.DATA / "effects2.pkl", "wb"), protocol=5)
    print(f"phases: the stored one, else Lichess's divider on the game (phases.py), else the board's phase: {fell_back} moves")
    print(f"EFFECTS-2 effects for {len(idx)} moves (half B and his half-A moves); EFFECTS-1's effects {t1 - t0:.0f}s in one process, "
          f"the boards {time.time() - t1:.0f}s ({E.WORKERS} workers); load {E.load_avg()}")


def load():
    return pickle.load(open(E.DATA / "effects2.pkl", "rb"))


def cmd_dfalse():
    """EFFECTS-1 D's 420 judged items: each named effect now (the same, changed, silent) and the move's new line."""
    from tools.effects1 import marks as MK
    d = load()
    pos = {k: n for n, k in enumerate(d["keys"])}
    key = [json.loads(l) for l in open(E1.DATA / "judge.key.jsonl")]
    marks = MK.read_marks("judge")
    print("# EFFECTS-2 B (2026-12-03): EFFECTS-1 D's 420 judged items through B (F1-F22, G1-G5, W1, W2, C's rule per effect, N1-N6); "
          "each named effect now: the same phrase, changed (the new phrase), or silent; and the move's new line")
    cls = {False: Counter(), True: Counter()}
    rows = []
    for s in key:
        v = MK.verdicts(marks[s["id"]])
        n = pos[(s["key"], s["ply"], s["form"])]
        effs = d["effects"][n]
        old_now = {(e.get("concept"), e.get("own"), e.get("up")): e for e in effs if not e["tag"].startswith("N")}
        states = []
        for c, own, up, ds, ph in s["named"]:
            e = old_now.get((c, own, up))
            states.append("silent" if e is None else ("same" if e["phrase"] == ph else "changed: " + e["phrase"]))
        kind = ("silent" if all(x == "silent" for x in states) else "same" if all(x == "same" for x in states) else "changed")
        cls[v["true"]][kind] += 1
        rows.append((s, v, states, kind, say(d["line"][n]), [e["tag"] + (":" + "/".join(e["classes"]) if e["classes"] else "") for e in effs]))
    for t in (False, True):
        c = cls[t]
        print(f"D's {'true' if t else 'false'} items ({sum(c.values())}): every named effect silent {c['silent']}, all the same {c['same']}, "
              f"changed (a part silent or reworded) {c['changed']}")
    print("\nD's 15 false items, one by one (the old sentence; each named effect now; the new line):")
    for s, v, states, kind, new, tags in rows:
        if not v["true"]:
            print(f"  {s['id']} [{s['set']}] {s['sentence']}\n      now: {kind}: {'; '.join(states)}\n      new line: {s['san']} {new or '(silent)'}."
                  f"   effects: {' '.join(tags)}")
    print("\nD's true items whose named effects changed (silent or reworded):")
    for s, v, states, kind, new, tags in rows:
        if v["true"] and kind != "same":
            print(f"  {s['id']} [{s['set']}] {s['sentence']}  ->  {kind}: {'; '.join(states)}")


def item_effects(ef, i: int, switches) -> list[dict]:
    old = [e for e in ef.effects(i, X.C_ALL) if e["lasting"]]
    return move_effects(ef.items[i], old, ef.facts[i], ef.d["prev_capture_on"][i], switches)


def cmd_fixes():
    """Each of B's switches alone (beside EFFECTS-1's F1-F22 and C's rule per effect) on D's 420 items: how many of its named effects
    each removes or rewords, on the false and the true items; and all together."""
    from tools.effects1 import marks as MK
    ef = X.Effects()
    key = [json.loads(l) for l in open(E1.DATA / "judge.key.jsonl")]
    marks = MK.read_marks("judge")
    print("# EFFECTS-2 B (2026-12-03): each switch alone on EFFECTS-1 D's 420 items (F1-F22 and C's rule per effect always on); per item: "
          "every named effect kept with its phrase (same), any reworded (changed), any not said (silent: removed by the switch, or said "
          "by a new effect instead: N2 for 'develops', N3 for the attack on their king, N5 / N1 for the same unit)")
    sets = [("none", frozenset())] + [(s, frozenset([s])) for s in SWITCHES] + [("G1-G5, W1, W2 (no new effect)", ALL - {f"N{k}" for k in range(1, 7)}), ("all", ALL)]
    rows = []
    for s in key:
        i = ef.index[(s["key"], s["ply"], s["form"])]
        rows.append((s, MK.verdicts(marks[s["id"]])["true"], i))
    for name, sw in sets:
        cnt = {False: Counter(), True: Counter()}
        for s, true, i in rows:
            effs = item_effects(ef, i, sw)
            now = {(e.get("concept"), e.get("own"), e.get("up")): e["phrase"] for e in effs if not e["tag"].startswith("N")}
            st = set()
            for c, own, up, ds, ph in s["named"]:
                p = now.get((c, own, up))
                st.add("silent" if p is None else "same" if p == ph else "changed")
            cnt[true]["silent" if "silent" in st else "changed" if "changed" in st else "same"] += 1
        f, t = cnt[False], cnt[True]
        print(f"  {name:32s} false (15): a named effect silent {f['silent']}, reworded {f['changed']}, all the same {f['same']};   "
              f"true (405): a named effect silent {t['silent']}, reworded {t['changed']}, all the same {t['same']}")
    print(f"load {E.load_avg()}")


def cmd_read():
    d = load()
    pos = {k: n for n, k in enumerate(d["keys"])}
    ef_items = {}
    for l in open(E1.EVAL0 / "moves.jsonl"):
        it = json.loads(l)
        ef_items[(it["key"], it["ply"], it["form"])] = it
    tsv = {r.split("\t")[0]: r.rstrip("\n").split("\t") for r in open(E1.MAIN / ".work" / "design" / "reads" / "EFFECTS-1-owner-read.tsv")}
    print("# EFFECTS-2 B (2026-12-03): his EFFECTS-1 read's 20 items through B: his verdict and note, EFFECTS-1's line, every effect now, "
          "the new line (part one's order)")
    for l in open(E1.ROOT / "review" / "scratch" / "effects1" / "read.set.txt"):
        if l.startswith("#"):
            continue
        f = l.rstrip("\n").split("\t")
        k = (f[2], int(f[3]), f[4])
        n = pos[k]
        it = ef_items[k]
        r = tsv[f[0]]
        note = f'"{r[3]}"' if len(r) > 3 and r[3] else ""
        print(f"{f[0]} {it['san']}: his {r[1]}/{r[2]} {note}\n"
              f"    effects: {' | '.join(e['tag'] + ' ' + e['phrase'] for e in d['effects'][n]) or '(none)'}\n"
              f"    line: {it['san']} {say(d['line'][n]) or '(silent)'}.")


def cmd_rates():
    d = load()
    B = [n for n in range(len(d["i"])) if d["half"][n] == 1]
    print(f"# EFFECTS-2 B (2026-12-03): half B ({len(B)} moves) through B; an effect counted once per move")
    tag, cls, phr, n_eff, lens = Counter(), Counter(), Counter(), [], Counter()
    for n in B:
        effs = d["effects"][n]
        n_eff.append(len(effs))
        lens[len(d["line"][n])] += 1
        for t in {e["tag"] for e in effs}:
            tag[t] += 1
        for c in {c for e in effs for c in e["classes"]}:
            cls[c] += 1
        for e in effs:
            if e["tag"].startswith("N") or e["classes"]:
                phr[(e["tag"], e["phrase"] if e["tag"] != "N4" else e["detail"]["kind"])] += 1
    has = sum(1 for x in n_eff if x)
    print(f"moves with an effect {has} ({has / len(B):.3f}); effects per move {sum(n_eff) / len(B):.2f}; per move with one "
          f"{sum(n_eff) / max(has, 1):.2f}")
    print("lines by length: " + ", ".join(f"{k} effects {lens[k]}" for k in sorted(lens)))
    print("moves where each is said: " + ", ".join(f"{t} {tag[t]}" for t in sorted(tag, key=lambda t: (t[0] != "N", t))))
    print("moves with an effect in each fixed class's scope: " + ", ".join(f"{c} {cls[c]}" for c in sorted(cls)))
    print("\nthe new effects' and fixed classes' phrases (N4 by kind), moves:")
    for (t, p), k in sorted(phr.items(), key=lambda kv: (kv[0][0], -kv[1]))[:400]:
        if k >= 20 or t.startswith("N"):
            print(f"  {t:3s} {k:7d}  {p}")



def cmd_rates2b():
    """Half B: each B switch alone against part one (moves whose effects' phrases change), and all together (effects2b.pkl)."""
    d = load2b()
    alone = pickle.load(open(E.DATA / "alone2b.pkl", "rb"))
    B = [n for n in range(len(d["i"])) if d["half"][n] == 1]
    print(f"# EFFECTS-2B B (2026-12-04): half B ({len(B)} moves); each B switch alone beside part one's switches, against part one")
    for s in B_SWITCHES:
        ch = sum(1 for n in B if alone[n][s] != alone[n]["part1"])
        print(f"  {s} alone: moves whose effects change {ch}")
    ch = sum(1 for n in B if [e["phrase"] for e in d["effects"][n]] != alone[n]["part1"])
    print(f"  all together: moves whose effects change {ch}")
    tag, cls, phr, n_eff, lens = Counter(), Counter(), Counter(), [], Counter()
    for n in B:
        effs = d["effects"][n]
        n_eff.append(len(effs))
        lens[len(d["line"][n])] += 1
        for t in {e["tag"] for e in effs}:
            tag[t] += 1
        for c in {c for e in effs for c in e["classes"] if c.startswith("B")}:
            cls[c] += 1
        for e in effs:
            if any(c.startswith("B") for c in e["classes"]):
                phr[(",".join(c for c in e["classes"] if c.startswith("B")), e["phrase"])] += 1
    has = sum(1 for x in n_eff if x)
    print(f"\nwith B: moves with an effect {has} ({has / len(B):.3f}); effects per move {sum(n_eff) / len(B):.2f}; per move with one "
          f"{sum(n_eff) / max(has, 1):.2f}")
    print("lines by length: " + ", ".join(f"{k} effects {lens[k]}" for k in sorted(lens)))
    print("moves where each is said: " + ", ".join(f"{t} {tag[t]}" for t in sorted(tag, key=lambda t: (t[0] not in "MN", t))))
    print("moves with an effect B changed or added, by switch: " + ", ".join(f"{c} {cls[c]}" for c in sorted(cls)))
    print("\nB's phrases (moves; the 60 commonest, and every phrase said 20 times or more):")
    for k, (c, p) in enumerate(sorted(phr, key=lambda x: -phr[x])):
        if k < 60 or phr[(c, p)] >= 20:
            print(f"  {c:6s} {phr[(c, p)]:7d}  {p}")


if __name__ == "__main__":
    {"build": cmd_build, "dfalse": cmd_dfalse, "fixes": cmd_fixes, "read": cmd_read, "rates": cmd_rates, "build2b": cmd_build2b,
     "pawnlines": cmd_pawnlines, "rates2b": cmd_rates2b}[sys.argv[1]]()
