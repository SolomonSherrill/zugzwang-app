"""CAUSE-0 U1, U7b: the items and the control moves. No engine.

    python tools/cause0/items.py            # .work/xp/CAUSE-0/items.jsonl, review/scratch/cause0/items.out and items.set.txt

Sets: main (his quiet mistakes and blunders of half A, filled to 400 with Lichess's), inacc (his inaccuracies), wide (his mistakes and
blunders outside the strict definition that the app leaves silent), good (quiet moves that lost at most 0.02: the controls, each with its mistake).
"""
from __future__ import annotations

import json
import sys
from collections import Counter

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import common as C  # noqa: E402

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
WINDOW, HOLD = 12, 6
N_MAIN, N_INACC, N_WIDE, N_GOOD = 400, 100, 150, 200
SERIOUS = ("mistake", "blunder")


def balance(b: chess.Board, c: bool) -> int:
    return sum(v * (chess.popcount(b.pieces_mask(pt, c)) - chess.popcount(b.pieces_mask(pt, not c))) for pt, v in VAL.items())


def two_points(fen: str, line: list[str]) -> bool:
    """Two points of material won or lost within twelve plies, kept for six plies or to the window's end."""
    b = chess.Board(fen)
    me, start, run = b.turn, balance(b, b.turn), 0
    n = 0
    for u in line[:WINDOW]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        n += 1
        d = balance(b, me) - start
        run = run + 1 if abs(d) >= 2 else 0
        if run >= HOLD:
            return True
    return run >= 2                                  # still two up or down when the line or the window ends (one ply is a trade half done)


def quiet(b: chess.Board, u: str) -> bool:
    m = chess.Move.from_uci(u)
    return not b.is_capture(m) and not m.promotion and not b.gives_check(m)


def slim(r: dict, st: str, corpus: str) -> dict:
    return {"set": st, "corpus": corpus, "key": r["key"], "ply": r["ply"], "fen": r["fen"], "played": r["b"][0], "best": r["a"][0], "phase": r["phase"],
            "label": r["label"], "y": r["y"], "la": r["a"], "lb": r["b"], "half": r["half"]}


def stored() -> tuple[dict, dict]:
    """The stored twelve-ply lines: his by (key, ply) from SHIP-2's dump, and that dump's silent mistakes."""
    lines, wide = {}, {}
    for r in C.rows(C.XP / "SHIP-2" / "b13.jsonl"):
        if r["corpus"] != "his" or r["whose"] != "his":
            continue
        lines[(r["key"], r["ply"])] = (r["pv"] or [], [r["played"], *(r["after"] or [])])
        if r["label"] in SERIOUS and not r["card"] and C.half_of(r["key"]) == 0:
            wide[(r["key"], r["ply"])] = r
    return lines, wide


def main() -> int:
    n = Counter()
    lines, wide = stored()
    his = [r for r in C.rows(C.XP / "CONCEPTS-0" / "pairs_his.jsonl") if r["his"] and r["kind"] == "bp" and r["half"] == 0]
    li = [r for r in C.rows(C.XP / "QUIET-1" / "items_lichess.jsonl") if r["kind"] == "bp" and r["half"] == 0]

    def order(rs):
        return sorted(rs, key=lambda r: C.sha(f"cause0-item:{r['key']}:{r['ply']}"))

    def full(r):
        a, b = lines.get((r["key"], r["ply"]), (None, None))
        if a and b and a[0] == r["a"][0] and b[0] == r["b"][0]:
            r = {**r, "a": a, "b": b}
            n["his, whole stored lines"] += 1
        return r

    out = []
    quiet_his = {(r["key"], r["ply"]) for r in his}
    a = [slim(full(r), "main", "his") for r in order(his) if r["label"] in SERIOUS]
    keep = [r for r in a if not two_points(r["fen"], r["la"]) and not two_points(r["fen"], r["lb"])]
    n["main, his: two points within twelve plies, left out"] = len(a) - len(keep)
    out += keep[:N_MAIN]
    pick = [r for r in order(li) if r["label"] in SERIOUS]
    need = {r["key"] for r in pick}
    g = {}
    for r in C.rows(C.XP / "QUIET-1" / "lichess_analysed.jsonl"):
        if r["id"] in need:
            g[r["id"]] = {m["ply"]: m for m in r["plies"]}
    k = []
    for r in pick:
        p, q = g[r["key"]].get(r["ply"]), g[r["key"]].get(r["ply"] + 1)
        la, lb = (p["pv_uci"] or "").split(), [r["b"][0], *((q["pv_uci"] or "").split() if q else [])]
        s = slim({**r, "a": la or r["a"], "b": lb if len(lb) > 1 else r["b"]}, "main", "lichess")
        if two_points(s["fen"], s["la"]) or two_points(s["fen"], s["lb"]):
            n["main, Lichess: two points within twelve plies, left out"] += 1
            continue
        k.append(s)
    out += k[:N_MAIN - len(out)]
    x = [slim(full(r), "inacc", "his") for r in order(his) if r["label"] == "inaccuracy"]
    out += [r for r in x if not two_points(r["fen"], r["la"]) and not two_points(r["fen"], r["lb"])][:N_INACC]
    w = []
    for (key, ply), r in sorted(wide.items(), key=lambda t: C.sha(f"cause0-item:{t[0][0]}:{t[0][1]}")):
        b = chess.Board(r["fen"])
        if (key, ply) in quiet_his or b.is_check() or not r["pv"] or not r["after"] or not quiet(b, r["played"]) or not quiet(b, r["pv"][0]) or r["played"] == r["pv"][0]:
            continue
        s = slim({**r, "a": r["pv"], "b": [r["played"], *r["after"]], "y": r["loss"], "half": 0}, "wide", "his")
        n["wide: quiet moves"] += 1
        if two_points(s["fen"], s["la"]) or two_points(s["fen"], s["lb"]):
            continue
        n["wide: and no two points"] += 1
        w.append(s)
    out += w[:N_WIDE]
    # U7b: moves that were not mistakes, one to one on corpus and phase with the first mistakes by hash
    pool = {"his": [slim(r, "good", "his") for r in order(his) if r["y"] <= 0.02],
            "lichess": [slim(r, "good", "lichess") for r in order([r for r in C.rows(C.XP / "CONCEPTS-0" / "pairs_lichess.jsonl")
                                                                 if r["kind"] == "bp" and r["half"] == 0 and r["y"] <= 0.02])]}
    used = Counter()
    main_ = sorted((r for r in out if r["set"] == "main"), key=lambda r: C.sha(f"cause0-good:{r['key']}:{r['ply']}"))
    for i, r in enumerate(out):
        r["id"] = f"c{i + 1:04d}"
    for r in main_[:N_GOOD]:
        q = [x for x in pool[r["corpus"]] if x["phase"] == r["phase"]]
        c = q[used[(r["corpus"], r["phase"])]]
        used[(r["corpus"], r["phase"])] += 1
        out.append({**c, "id": "g" + r["id"][1:], "donor": r["id"]})
    for r in out:
        r["fold"] = int(C.sha("cause0-fold:" + r["key"]), 16) & 1
        n[f"{r['set']}, {r['corpus']}, {r['phase']}"] += 1
        n[f"{r['set']}, {r['corpus']}, {r['label']}"] += 1
        n[f"{r['set']}, total"] += 1
    with open(C.DATA / "items.jsonl", "w") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in out)
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    text = f"CAUSE-0 items: {len(out)}\n" + "\n".join(f"  {k}: {v}" for k, v in sorted(n.items()))
    print(text)
    (C.SCRATCH / "items.out").write_text(text + "\n")
    (C.SCRATCH / "items.set.txt").write_text("".join(f"{r['id']}\t{r['key']}\t{r['ply']}\t{r['corpus']}\t{r['set']}\t{r['phase']}\n" for r in out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
