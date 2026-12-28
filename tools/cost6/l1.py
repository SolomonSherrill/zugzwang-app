"""COST-6 D (Z5), L1: a fresh marker's check of each new detector's claim. No engine.

    python tools/cost6/l1.py build ROUND KIND ...    # 30 items a kind: 24 the detector's, 6 with a planted error; .work/xp/COST-6/marks/l1.rN.md
    python tools/cost6/l1.py tally ROUND             # review/scratch/cost6/l1.rN.out (printed)

The items are half A's bad middlegame moves (his and the fixed Lichess sample, inaccuracies too; and October's looked-at mistakes of the same half, the mate threats
being few) where the detector names what no other tactic does. The marker is told what
the detector claims, never which claims are planted. A line: n, right|wrong, why.
"""
from __future__ import annotations

import itertools
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost5.marks import sans  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6.control import _num, boards, one_per_game  # noqa: E402

FIRE, PLANT = 24, 6
SEED = 20261226


def fires(x: dict) -> dict | None:
    """The detector's own claim on the item: its kind and what it says, or None."""
    from zugzwang.core.cost import allowed as A
    from zugzwang.core.cost import events1 as EV1
    if not x.get("after"):
        return None
    _b0, _u, b1, _r = boards(x)
    line = EV1.make_line(b1.fen(), x["after"], b1.turn)
    if not line.moves:
        return None
    pu = A.punishment(x)                             # as the app reaches it: where no other tactic names the gain
    t, g = pu.get("tactic"), pu.get("gain")
    if t is None or not t.get("new"):
        return None
    w = A.won(line, t, g)
    return {"kind": t["new"], "form": t["kind"], "square": t["square"], "piece": w["type"], "j": w["j"], "net": int(g["net"]), "mate": t.get("mate"),
            "took": list(g["took"]), "gave": list(g["gave"])}


def words(x: dict, c: dict) -> str:
    _b0, _u, b1, r = boards(x)
    sq, p = chess.square_name(c["square"]), chess.piece_name(c["piece"])
    b = b1.copy()
    for m in x["after"][:c["j"]]:
        b.push(chess.Move.from_uci(m))
    take = _num(b, chess.Move.from_uci(x["after"][c["j"]]))
    if c["kind"] == "mate threat":
        return (f"After {_num(b1, r)} the side that played it threatens mate in one on {chess.square_name(c['mate'])} (if the other side passed), "
                f"and in the line it takes the {p} on {sq} with {take}.")
    if c["form"] == "hanging":
        return f"{_num(b1, r)} takes the {p} on {sq}, and the captures on {sq} (cheapest piece first, either side may stop) come out ahead for the side that takes."
    return (f"{_num(b1, r)} makes the captures on {sq} come out ahead for the side that played it, which they did not before (cheapest piece first, either side may stop); "
            f"the {p} there is then taken with {take}.")


def plant(rng: random.Random, x: dict, c: dict) -> dict:
    """The same claim with one thing wrong: another square of the same kind of piece, another piece, or another mating square."""
    _b0, _u, b1, r = boards(x)
    b2 = b1.copy()
    b2.push(r)
    c = dict(c)
    if c["kind"] == "mate threat" and rng.random() < 0.5:
        n = b2.copy(stack=False)
        n.push(chess.Move.null())
        mates = set()
        for m in n.legal_moves:
            n.push(m)
            if n.is_checkmate():
                mates.add(m.to_square)
            n.pop()
        near = [s for s in chess.SquareSet(chess.BB_KING_ATTACKS[b2.king(b2.turn)]) if s not in mates]
        c["mate"] = rng.choice(near)
    elif c["form"] == "hanging" or rng.random() < 0.5:
        c["piece"] = rng.choice([p for p in (1, 2, 3, 4, 5) if p != c["piece"]])
    else:
        owned = [s for s in chess.SquareSet(b2.occupied_co[b2.turn]) if s != c["square"] and b2.piece_type_at(s) != chess.KING]
        c["square"] = rng.choice(owned)
    return c


def block(n: int, x: dict) -> str:
    _b0, _u, b1, r = boards(x)
    b2 = b1.copy()
    b2.push(r)
    return "\n".join([f"## Item {n}", "", f"The board before the reply: {b1.fen()}", "", "```", str(b1), "```", "", f"The line: {sans(b1.fen(), x['after'], 10)}", "", f"Claim: {x['claim']}", ""])


def build(rnd: int, kinds: list[str]) -> None:
    gone = {(x["key"], x["ply"]) for r in range(1, rnd) for x in C.rows(C.DATA / f"l1.r{r}.jsonl")}
    pool = []
    look = ({**it, "key": g["id"], "ply": it["ply"], "half": 0, "source": "october"} for g in C.rows(C.LOOK) if C.half(g["id"]) == 0 for it in g["items"])
    for x in itertools.chain(C.rows(C.C5.POP), look):
        if x["half"] != 0 or not x.get("fen") or (x["key"], x["ply"]) in gone:
            continue
        c = fires(x)
        if c is not None:
            pool.append({**x, "c": c})
    pool.sort(key=lambda x: C.sha(f"cost6-l1:{rnd}:{x['key']}:{x['ply']}"))
    rng = random.Random(SEED + rnd)
    out = []
    for k in kinds:
        mine = [x for x in pool if x["c"]["kind"] == k]
        got = one_per_game(mine, FIRE + PLANT)
        print(f"  {k}: fires on {len(mine)} of half A's moves, {len(got)} drawn")
        for i, x in enumerate(got):
            c = plant(rng, x, x["c"]) if i >= len(got) - PLANT else x["c"]
            out.append({**x, "claim": words({**x}, {**c, "j": x["c"]["j"]}), "planted": i >= len(got) - PLANT})
    rng.shuffle(out)
    with open(C.DATA / f"l1.r{rnd}.jsonl", "w") as f:
        f.writelines(json.dumps(x) + "\n" for x in out)
    (C.SCRATCH / f"l1.r{rnd}.set.txt").write_text(f"# COST-6 D, L1 round {rnd} (n, platform game id, ply, the kind)\n"
                                                  + "\n".join(f"{i} {x['key']} ply {x['ply']} {x['c']['kind']}" for i, x in enumerate(out, 1)) + "\n")
    (C.MARKS / f"l1.r{rnd}.md").write_text("\n".join(block(i, x) for i, x in enumerate(out, 1)))
    print(f"L1 round {rnd}: {len(out)} items, {sum(x['planted'] for x in out)} planted, {C.now()}")


def tally(rnd: int) -> None:
    xs = list(C.rows(C.DATA / f"l1.r{rnd}.jsonl"))
    a = {}
    for ln in (C.MARKS / f"l1.r{rnd}.tsv").read_text().splitlines():
        v = ln.split("\t")
        if len(v) >= 2 and v[0].strip().isdigit():
            a[int(v[0])] = (v[1].strip().lower(), v[2] if len(v) > 2 else "")
    print(f"COST-6 D, L1 round {rnd}: {len(a)} of {len(xs)} answered, {C.now()}. Pass: 29 or 30 of 30 answered right, every planted error caught.")
    for k in sorted({x["c"]["kind"] for x in xs}):
        sub = [(n, x) for n, x in enumerate(xs, 1) if x["c"]["kind"] == k]
        right = [n for n, x in sub if a.get(n, ("",))[0] == ("wrong" if x["planted"] else "right")]
        caught = sum(x["planted"] and n in right for n, x in sub)
        plants = sum(x["planted"] for _n, x in sub)
        print(f"  {k}: {len(right)}/{len(sub)} right, planted {caught}/{plants}: {'PASS' if len(sub) == 30 and len(right) >= 29 and caught == plants else 'FAIL'}")
        for n, x in sub:
            if n not in right:
                print(f"    {n} {x['key']} ply {x['ply']} {'PLANTED, missed' if x['planted'] else 'marked wrong'}: {x['claim']} | {a.get(n, ('', 'no answer'))[1]}")


if __name__ == "__main__":
    build(int(sys.argv[2]), sys.argv[3:]) if sys.argv[1] == "build" else tally(int(sys.argv[2]))
