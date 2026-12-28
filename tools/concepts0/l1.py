"""CONCEPTS-0 B, L1: the markers' check of the new detectors (EXPLANATIONS.md "CONCEPTS-0", L1). No engine.

    python tools/concepts0/l1.py build <round> [detector ...]     # the items (all new detectors when none is named)
    python tools/concepts0/l1.py tally <round>                    # review/scratch/concepts0/l1/r<round>.out

30 seeded half-A items per detector (24 firing, 6 zero, filled from the other kind when short) and 3 with a planted error, shuffled, from his
half-A games: one position per game and ply sampled by hash. The markers see the definition, the board and the claim, never which are planted.
"""
from __future__ import annotations

import json
import random
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import detectors as D  # noqa: E402

DIR = C.SCRATCH / "l1"
WORK = C.DATA / "l1"
POOL = 12000
NZ, Z, PLANT = 24, 6, 3
PART = 100


def pool(rnd: int) -> list[tuple[str, int, str]]:
    from zugzwang.core.db.model import standard_run_sql
    C.refuse_live(C.COPY)
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    rows = con.execute(f"""SELECT COALESCE(g.external_id, 'local-' || g.id), m.ply, m.fen_before FROM games g JOIN analysis_runs r ON r.game_id = g.id
        JOIN move_analyses m ON m.run_id = r.id WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')} AND m.ply >= 8""").fetchall()
    rows = [(str(k), p, f) for k, p, f in rows if C.half(str(k)) == 0]
    rows.sort(key=lambda t: C.sha(f"concepts0-l1:{rnd}:{t[0]}:{t[1]}"))
    return rows[:POOL]


def plant(rng: random.Random, name: str, v: float, items: list) -> tuple[float, list]:
    """A wrong claim: one item dropped or one added, the value to match; a value no list carries is moved by one."""
    if name == "king_active":
        return (v - 1 if v > 1 else v + 1), items
    if name == "rooks_connected":
        return 1 - v, []
    if name == "overloaded":
        return v + 1, items
    if v > 0 and rng.random() < 0.5:
        return v - 1, items[:-1]
    if name == "majority":
        extra = [w for w, _ in D.WINGS if w not in items]
    elif name == "battery":
        extra = [f for f in range(8) if f not in items]
    elif isinstance(items[0], tuple):
        extra = [(items[0][0], s) for s in chess.SQUARES if (items[0][0], s) not in items and s != items[0][0]]
    else:
        extra = [s for s in chess.SQUARES if s not in items]
    return (v + 1, items + [rng.choice(extra)]) if extra else (v - 1, items[:-1])


def board_text(b: chess.Board) -> str:
    return "\n".join(f"{r + 1} " + " ".join(str(b.piece_at(chess.square(f, r)) or ".") for f in range(8)) for r in range(7, -1, -1)) + "\n  a b c d e f g h"


def build(rnd: int, names: list[str]) -> None:
    ps = pool(rnd)
    rng = random.Random(C.SEED + rnd)
    out = []
    short = []
    for name in names:
        order = sorted(((k, p, f, s) for k, p, f in ps for s in "wb"), key=lambda t: C.sha(f"concepts0-l1:{rnd}:{name}:{t[0]}:{t[1]}:{t[3]}"))
        nz, z, seen = [], [], set()
        for k, p, f, s in order:
            if k in seen or (len(nz) >= 30 + PLANT and len(z) >= 30):
                continue
            v, it = D.FUNCS[name](chess.Board(f), s == "w")
            box = nz if v else z
            if len(box) < 30 + PLANT:
                box.append((k, p, f, s, v, it))
                seen.add(k)
        planted, nz = nz[:PLANT], nz[PLANT:]
        a = nz[:NZ]
        chosen = a + z[:30 - len(a)]
        chosen += nz[NZ:NZ + 30 - len(chosen)]
        if len(a) < NZ or len(chosen) < 30 or len(planted) < PLANT:
            short.append(f"{name}: {len(a)} firing, {len(chosen)} in all, {len(planted)} planted")
        out += [dict(name=name, key=k, ply=p, fen=f, side=s, value=v, items=D.describe(name, it), planted=False) for k, p, f, s, v, it in chosen]
        for k, p, f, s, v, it in planted:
            pv, pit = plant(rng, name, v, list(it))
            out.append(dict(name=name, key=k, ply=p, fen=f, side=s, value=pv, items=D.describe(name, pit), planted=True, true=v))
    rng.shuffle(out)
    for i, it in enumerate(out, 1):
        it["id"] = f"D{rnd}{i:03d}"
    WORK.mkdir(parents=True, exist_ok=True)
    DIR.mkdir(parents=True, exist_ok=True)
    (WORK / f"r{rnd}.key.json").write_text(json.dumps(out))
    (DIR / f"r{rnd}.set.txt").write_text("".join(f"{i['id']}\t{i['key']}\t{i['ply']}\t{i['side']}\t{i['name']}\n" for i in out))
    n = -(-len(out) // PART)
    for q in range(n):
        txt = []
        for it in out[q::n]:
            _, unit, text = D.NEW[it["name"]]
            txt.append(f"=== {it['id']}\nFEN: {it['fen']}\n{board_text(chess.Board(it['fen']))}\nConcept: {it['name']}, for {'White' if it['side'] == 'w' else 'Black'}.\n"
                       f"Definition: {text}.\nClaimed value: {it['value']:g}. Claimed list ({unit}): {it['items']}\n")
        (WORK / f"r{rnd}.part{q + 1}.txt").write_text("\n".join(txt))
    print(f"round {rnd}: {len(out)} items, {len(names)} detectors, {sum(i['planted'] for i in out)} planted, {n} parts; short: {short or 'none'}")


def tally(rnd: int) -> None:
    key = {i["id"]: i for i in json.loads((WORK / f"r{rnd}.key.json").read_text())}
    marks = {}
    for p in sorted(DIR.glob(f"r{rnd}.m*.tsv")):
        for line in open(p):
            t = line.rstrip("\n").split("\t")
            if t[0] in key and len(t) > 1:
                marks[t[0]] = (t[1].strip().lower(), t[2] if len(t) > 2 else "")
    ok, plants = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    notes = []
    for i, it in key.items():
        m = marks.get(i)
        if m is None:
            continue
        box = plants if it["planted"] else ok
        good = (m[0] == "no") if it["planted"] else (m[0] == "yes")
        box[it["name"]][0] += good
        box[it["name"]][1] += 1
        if not good:
            notes.append(f"  {i} {it['name']} {it['key']} ply {it['ply']} {it['side']} {'PLANTED, missed' if it['planted'] else 'marked no'}: {m[1]}")
    lines = [f"CONCEPTS-0 L1, round {rnd}: {len(marks)} of {len(key)} marked. Pass: 29 or 30 of 30 and every planted error caught."]
    for n in dict.fromkeys(i["name"] for i in sorted(key.values(), key=lambda i: D.NAMES.index(i["name"]))):
        (a, b), (c, d) = ok[n], plants[n]
        lines.append(f"  {n:20s} {C.rate(a, b)}  planted {c}/{d}  {'PASS' if b == 30 and a >= 29 and c == d else 'FAIL'}")
    text = "\n".join(lines + ["disagreements:"] + (notes or ["  none"]))
    print(text)
    (DIR / f"r{rnd}.out").write_text(text + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(int(sys.argv[2]), sys.argv[3:] or list(D.NEW))
    else:
        tally(int(sys.argv[2]))
