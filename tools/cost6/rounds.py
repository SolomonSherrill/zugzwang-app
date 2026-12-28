"""COST-6 E and F (Z6, Z7): the markers' rounds, their dossiers and tallies. No engine.

    python tools/cost6/rounds.py setaside [CELL]           # (a cell: two of its items, before its round 1)
                                                           # Z8: six M5 items for his read, before any round: .work/xp/COST-6/marks.read.jsonl
    python tools/cost6/rounds.py sample NAME [N]           # NAME "m5.1" … or "Mo.1", "Lm.2" (a cell and its round): the set, the dossiers of 20
    python tools/cost6/rounds.py third NAME                # the items the two markers split on
    python tools/cost6/rounds.py tally NAME                # the majority, the bars, the notes (printed)

A marker's line is COST-5's: n, true|partly|false, the real reason, on its move, the nearest cause, a note (tools/cost5/calibrate.py).
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost5 import marks as M5  # noqa: E402
from tools.cost5.calibrate import read  # noqa: E402
from tools.cost6 import cells as F  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6.control import _num, one_per_game, order, said  # noqa: E402

BATCH = 20
NEW_MIN = 12
#: Z6, Z7: (true, the real reason) of the items
BARS = {"m5": (40, 36, 32), "cell": (30, 27, 24)}


def new_kinds() -> tuple:
    from zugzwang.core.cost import allowed as A
    return A.NEW_KINDS


def m5_pool() -> list[dict]:
    gone = C.seen()
    his = [x for x in said("his.B") if (x["key"], x["ply"]) not in gone]
    return sorted(his, key=order) + [x for x in said("oct") if (x["key"], x["ply"]) not in gone]


def m5_sample(n: int, new_min: int) -> list[dict]:
    pool = m5_pool()
    new = [x for x in pool if x["r"]["named"] in new_kinds()]
    print(f"  {len(pool)} unseen M5 sentences ({sum(x['source'] == 'his' for x in pool)} his half B's), {len(new)} of the new kinds: {dict(Counter(x['r']['named'] for x in pool))}")
    xs = one_per_game(new, new_min)
    return sorted(one_per_game(pool, n, xs), key=order)


def cell_sample(cell: str, n: int) -> list[dict]:
    from zugzwang.core.cost import item  # noqa: F401
    gone = C.seen()
    rows = {(x["key"], x["ply"]): x for x in C.rows(F.SAID)}
    pool = sorted((x for x in rows.values() if cell in x["cells"] and F.text(x, cell) and (x["key"], x["ply"]) not in gone), key=lambda x: (x["source"] != "his", F.order(x)))
    print(f"  {cell}: {len(pool)} unseen texts")
    return [{**x, "sentence": F.text(x, cell), "cell": cell} for x in one_per_game(pool, n)]


def reads(lj: dict) -> str:
    v = lj.get("sc")
    if v is None:
        return "not read"
    side = "White" if lj["x"] == "white" else "Black"
    return f"mate {'for' if v > 0 else 'against'} {side}" if abs(v) >= 1e8 else f"{v:+.2f} for {side}"


def cell_block(n: int, x: dict) -> str:
    it = x["it"]
    b0, u = chess.Board(it["fen"]), chess.Move.from_uci(it["uci"])
    out = [f"## Item {n}", "", f"He plays {'White' if b0.turn else 'Black'}. His move: {_num(b0, u)} (labelled a {it['label']}, in the {it['phase']}; his score "
           f"{M5.neg(it['score_before'])} before it, {M5.neg(it['score_after'])} after it, in pawns).", "", f"The board before his move: {b0.fen()}", "", "```", str(b0), "```", ""]
    for role, words in (("punish", "The engine's best line after his move"), ("missed", "The engine's best line had he played its best move")):
        lj = it["lines"].get(role)
        if lj and lj["ucis"]:
            out += [f"{words}: {M5.sans(lj['root'], lj['ucis'], 14)} (its end, searched deeper: {reads(lj)})", ""]
    out += [f"Today's card: {it.get('today') or '(no card)'}", "", f'The sentence to judge: "{x["sentence"]}"', ""]
    return "\n".join(out)


def path(name: str):
    return C.DATA / f"marks.{name}.jsonl"


def dossier(name: str, xs: list[dict]) -> None:
    block = M5.block if name.startswith(("m5", "read")) else cell_block
    for i in range(0, len(xs), BATCH):
        (C.MARKS / f"{name}.b{i // BATCH + 1}.md").write_text("\n".join(block(i + j + 1, x) for j, x in enumerate(xs[i:i + BATCH])))


def save(name: str, xs: list[dict], head: str) -> None:
    with open(path(name), "w") as f:
        f.writelines(json.dumps(x) + "\n" for x in xs)
    (C.SCRATCH / f"marks.{name}.set.txt").write_text(f"# COST-6 {head} (n, platform game id, ply)\n" + "\n".join(f"{i} {x['key']} ply {x['ply']}" for i, x in enumerate(xs, 1)) + "\n")
    print(f"{name}: {len(xs)} items from {len({x['key'] for x in xs})} games ({sum(x['source'] == 'his' for x in xs)} his), {C.now()}")


def answers(name: str, m: int) -> dict:
    out = {}
    for p in sorted(C.MARKS.glob(f"{name}.b*.m{m}.tsv")):
        out.update(read(p))
    return out


def tally(name: str) -> None:
    """*name* "Mo.3+Mo.3b": a round and the items that completed it to its number (same rules, same instruction), numbered on."""
    xs, a, b, c = [], {}, {}, {}
    for part in name.split("+"):
        for got, m in ((a, 1), (b, 2), (c, 3)):
            got.update({len(xs) + k: v for k, v in answers(part, m).items()})
        xs += list(C.rows(path(part)))
    rs = []
    for n, x in enumerate(xs, 1):
        if n not in a or n not in b or (M5.split(a[n], b[n]) and n not in c):
            print(f"  item {n}: an answer is missing")
            continue
        v = [a[n], b[n]] + ([c[n]] if M5.split(a[n], b[n]) else [])
        rs.append((n, x, *M5.result(v), v))
    m5 = name.startswith("m5")
    n0, t0, y0 = BARS["m5" if m5 else "cell"]
    t, y = sum(r[2] == "true" for r in rs), sum(r[3] for r in rs)
    print(f"COST-6 {'E' if m5 else 'F'}, {name}: {len(rs)} of {len(xs)} items marked, {sum(len(r[4]) == 3 for r in rs)} with a third marker, {C.now()}")
    print(f"  {M5.rate(rs)}")
    print(f"  the bars ({t0} true, {y0} the real reason, of {n0}): {'MET' if len(rs) == n0 and t >= t0 and y >= y0 else 'NOT MET'}")
    if m5:
        for lab, f in (("by change", lambda x: x["r"]["change"]["kind"]), ("by what is named", lambda x: x["r"]["named"]), ("by source", lambda x: x["source"])):
            print(f"  {lab}:")
            for g in sorted({f(r[1]) for r in rs}):
                print(f"    {g:14} {M5.rate([r for r in rs if f(r[1]) == g])}")
    print("  not true, or not the real reason:")
    for n, x, tr, yr, v in rs:
        if tr != "true" or not yr:
            print(f"    {n} {x['key']} ply {x['ply']} {tr}, the real reason {'yes' if yr else 'no'}: {x['r']['sentence'] if m5 else x['sentence']}")
            for q in v:
                print(f"        {'/'.join(q[:4])}: {q[4]}")


def main() -> int:
    cmd, name = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "read"
    C.MARKS.mkdir(parents=True, exist_ok=True)
    if cmd == "setaside":
        if len(sys.argv) > 2:                                   # a cell: two items, before its round 1 (the four he reads come from the cells that pass)
            if path(f"read.{name}").exists():
                raise SystemExit("set aside already")
            save(f"read.{name}", cell_sample(name, 2), f"G: his read's {name} items, set aside before its round 1")
            return 0
        if path("read").exists():
            raise SystemExit("set aside already")
        xs = m5_sample(6, 3)
        save("read", xs, "G: his read's M5 items, set aside before round 1")
    elif cmd == "sample":
        if name.startswith("m5"):
            xs = m5_sample(int(sys.argv[3]) if len(sys.argv) > 3 else 40, NEW_MIN)
        else:
            xs = cell_sample(name.split(".")[0], int(sys.argv[3]) if len(sys.argv) > 3 else 30)
        save(name, xs, f"round {name}")
        dossier(name, xs)
    elif cmd == "third":
        xs, a, b = list(C.rows(path(name))), answers(name, 1), answers(name, 2)
        sp = sorted(n for n in a if n in b and M5.split(a[n], b[n]))
        block = M5.block if name.startswith("m5") else cell_block
        (C.MARKS / f"{name}.third.md").write_text("\n".join(block(n, xs[n - 1]) for n in sp))
        print(f"{name}: {len(sp)} split: {sp}; missing {[n for n in range(1, len(xs) + 1) if n not in a or n not in b]}")
    else:
        tally(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
