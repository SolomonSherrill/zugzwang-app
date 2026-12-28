"""CHAIN-1 B: today's text on every mistake and blunder, and the silent ones (EXPLANATIONS.md "CHAIN-1", H1).

    python tools/chain1/study.py cards [--workers 6]          # Lichess (QUIET-1's games): today's card, both sides' errors -> cards.li.jsonl; no engine
    python tools/chain1/study.py cards co | carded his|li      # E's fresh items from round 2 on: CONCEPTS-0's games; half B's moves with a card
    python tools/chain1/study.py cost his|li|co --shard K/2      # the cost's texts where there is no card -> silent.his.K.jsonl; the app's engine, one process a shard

His cards are SHIP-2's last study (b13, main's code since: checked by `git diff` in the report); the cost's texts on his half B are SHIP-2's c8.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.chain1 import common as K  # noqa: E402

C = K.C
MIST = ("mistake", "blunder")


def _init() -> None:
    from tools.xmap import say as S
    S._init()


def _plies(d: dict) -> list:
    from zugzwang.core.database import MoveAnalysis
    names = set(MoveAnalysis.__dataclass_fields__)
    return [MoveAnalysis(**{k: v for k, v in p.items() if k in names}) for p in d["plies"]]


def lichess(line: str) -> list[dict]:
    from tools.xfix.say import reason
    from tools.xmap import say as S
    from zugzwang.core import coach as CO
    from zugzwang.core import timeline as TL
    from zugzwang.core.explain import stored_ply_row
    from zugzwang.core.review_extras import phase_of_plies
    d = json.loads(line)
    if "error" in d:
        return []
    plies = _plies(d)
    recs = {}
    for colour in ("white", "black"):
        # (QUIET-1 stored no coach pass: the moments without their null-move searches, so no threat is read as caught)
        recs[colour] = TL.compute_run(plies, d["final_lines"], run=0, depth=d["depth"], moments=CO.moments_for_run(plies, d["final_lines"], colour), null_results=None)
    by_ply = {m.ply: m for m in plies}
    rows = {p: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": m.hard_only_move} for p, m in by_ply.items()}
    phase = dict(zip(sorted(by_ply), phase_of_plies([by_ply[p].fen_before for p in sorted(by_ply)])))
    out = []
    for ply, m in by_ply.items():
        if m.classification not in MIST:
            continue
        side = "white" if " w " in m.fen_before else "black"
        card = S.explain(by_ply, rows, ply, side, recs[side], d["final_lines"], d["depth"])["card"]
        out.append({**row(by_ply, ply, d["final_lines"]), "corpus": "lichess", "key": d["id"], "half": "AB"[C.half(d["id"])], "side": side, "phase": phase[ply], "loss": S.loss(m),
                    "card": card["sentence"] if card else None, "source": card["source"] if card else None,
                    "silencer": None if card else str(reason(rows, ply, side, d["final_lines"]))})
    return out


def row(by_ply: dict, ply: int, final_lines) -> dict:
    from zugzwang.core.move_effects.line import stored_after
    m, prev, nxt, own = by_ply[ply], by_ply.get(ply - 1), by_ply.get(ply + 1), by_ply.get(ply + 2)
    return {"ply": ply, "label": m.classification, "fen": m.fen_before, "uci": m.played_uci, "best": m.best_uci, "pv": (m.pv_uci or "").split(),
            "after": list(stored_after(by_ply, ply, final_lines) or []), "sb": [m.score_before_cp, m.score_before_mate], "sa": [m.score_after_cp, m.score_after_mate],
            "prev": [prev.fen_before, prev.played_uci] if prev else None, "reply": nxt.played_uci if nxt else None, "reply_label": nxt.classification if nxt else None,
            "reply_best": nxt.best_uci if nxt else None, "next": own.played_uci if own else None}


def cards(which: str, workers: int) -> None:
    t0, n = time.time(), Counter()
    lines = open(K.GAMES[which]).read().splitlines()
    with ProcessPoolExecutor(workers, initializer=_init) as ex, open(K.DATA / f"cards.{which}.jsonl", "w") as f:
        for got in ex.map(lichess, lines, chunksize=4):
            for r in got:
                n[r["label"], "card" if r["card"] else "no card"] += 1
                f.write(json.dumps(r) + "\n")
    print(f"cards.{which}, {time.strftime('%F %T')}: {len(lines)} games, {dict(n)}, {time.time() - t0:.0f} s, {workers} processes, no engine")


def carded(which: str) -> None:
    """E, from round 2 on: half B's mistakes that have a card today and a chain among their drafts (the app never asks there): more fresh chains to judge the
    sentence by, kept apart in every count. silent.card<which>.0.jsonl; no engine."""
    C.as_packaged()
    from tools.why0 import common as WC
    from zugzwang.core.chain import item as IT
    n, want = Counter(), {}
    src = (r for r in map(json.loads, open(K.DATA / "b13.jsonl")) if r["corpus"] == "his" and r["whose"] == "his") if which == "his" else iter(K.rows(f"cards.{which}"))
    for r in src:
        if r["label"] in MIST and r["card"] and (r["half"] == "B" or which in ("co", "oct")):
            want.setdefault(str(r["key"]), {})[r["ply"]] = {q: r[q] for q in ("corpus", "half", "side", "phase", "loss", "silencer", "card")}

    def games():
        if which == "his":
            for r in WC.owner_runs(C.COPY):
                if str(r[2]) in want:
                    g = WC.owner_game(r, C.COPY)
                    yield str(g.key), {m.ply: m for m in g.plies}, g.final_lines
        else:
            for ln in open(K.GAMES[which]):
                d = json.loads(ln)
                if d["id"] in want and "error" not in d:
                    yield d["id"], {m.ply: m for m in _plies(d)}, d["final_lines"]
    with open(K.DATA / f"silent.card{which}.0.jsonl", "w") as f:
        for key, by_ply, final in games():
            for ply, b in sorted(want[key].items()):
                n["with a card"] += 1
                r = row(by_ply, ply, final)
                if any(d["span"] == "chain" for d in IT.drafts(r)):
                    n["with a chain draft"] += 1
                    f.write(json.dumps({**r, **b, "key": key, "cost_silent": None, "sets": [], "column": K.column(r["fen"], r["uci"], r["after"], r["pv"])}) + "\n")
    print(f"carded.{which}, {time.strftime('%F %T')}: {dict(n)}")


def cost(which: str, shard: str) -> None:
    C.as_packaged()
    from tools.cost6 import common as C6
    from tools.why0 import common as WC
    from zugzwang.core.cost import item as IT
    C6.check_copy()
    k, n = map(int, shard.split("/"))
    eng, c, t0 = K.Engine(f"cost.{which}.{k}"), Counter(), time.time()

    def games():
        if which == "his":
            for i, r in enumerate(sorted(WC.owner_runs(C.COPY), key=lambda r: str(r[2]))):
                if i % n == k:
                    g = WC.owner_game(r, C.COPY)
                    if g.player in ("white", "black"):
                        yield str(g.key), {m.ply: m for m in g.plies}, g.final_lines, his.get(str(g.key), {})
        else:
            for i, ln in enumerate(open(K.GAMES[which])):
                if i % n == k:
                    d = json.loads(ln)
                    if "error" not in d:
                        yield d["id"], {m.ply: m for m in _plies(d)}, d["final_lines"], li.get(d["id"], {})
    his: dict = {}
    li: dict = {}
    if which == "his":
        c8 = {(r["key"], r["ply"]): bool(r["sentence"] or r["line"]) for i in (0, 1) for r in K.rows(f"c8.{i}")}
        for r in map(json.loads, open(K.DATA / "b13.jsonl")):
            if r["corpus"] == "his" and r["whose"] == "his" and r["label"] in MIST and not r["card"]:
                his.setdefault(r["key"], {})[r["ply"]] = {q: r[q] for q in ("corpus", "half", "side", "phase", "loss", "silencer")}
    else:
        for r in K.rows(f"cards.{which}"):
            if not r["card"]:
                li.setdefault(r["key"], {})[r["ply"]] = {q: r[q] for q in ("corpus", "half", "side", "phase", "loss", "silencer")}
    with open(K.DATA / f"silent.{which}.{k}.jsonl", "w") as f:
        for key, by_ply, final, want in games():
            for ply, b in sorted(want.items()):
                c["no card"] += 1
                why = None
                if which == "his" and b["half"] == "B":
                    if c8.get((key, ply)):
                        c["the cost speaks"] += 1
                        continue
                r = row(by_ply, ply, final)
                col = K.column(r["fen"], r["uci"], r["after"], r["pv"])
                if which != "his" and col == K.COLUMNS[4]:
                    c["no material goes: not searched"] += 1
                    continue
                it = IT.read_item(by_ply, ply, final, b["side"], None, None)
                if it is not None:
                    s = IT.say(IT.fill(it, eng.end, None, eng.test))
                    if s["sentence"] or s["line"]:
                        c["the cost speaks"] += 1
                        continue
                    why = (it.get("m5_said") or it.get("m5_draft") or {}).get("silent") or s["form"]
                c["silent"] += 1
                r = {**r, **b, "key": key, "cost_silent": why, "sets": it["sets"] if it else [], "column": col}
                f.write(json.dumps(r) + "\n")
    eng.close()
    print(f"silent.{which} {shard}, {time.strftime('%F %T')}: {dict(c)}; {eng.n} searches, {eng.seconds:.0f} s of engine, {time.time() - t0:.0f} s in all")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "cards":
        cards(a[1] if len(a) > 1 and a[1] in K.GAMES else "li", int(a[a.index("--workers") + 1]) if "--workers" in a else 6)
    elif a[0] == "carded":
        carded(a[1])
    else:
        cost(a[1], a[a.index("--shard") + 1])
