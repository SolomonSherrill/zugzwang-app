"""STORY-1 C: what a game's stored rows say about its character, as numbers a rule can use (U6). A study's table; the rules kept are in core/story.py. No engine.

    python tools/story1/measure.py all            # both corpora: .work/xp/STORY-1/measures.jsonl
    python tools/story1/measure.py show B         # the sixty beside the markers' codes
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story1 import common as S  # noqa: E402

import chess  # noqa: E402

from zugzwang.core import story as ST  # noqa: E402
from zugzwang.core.divider import divide  # noqa: E402
from zugzwang.core.move_effects import features as F  # noqa: E402

VALUE = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}


def mat(b: chess.Board) -> int:
    return sum(v * (len(b.pieces(p, True)) - len(b.pieces(p, False))) for p, v in VALUE.items())


def stretches(v: ST.View, floor: float, held: int = 2) -> list[tuple[str, int, int]]:
    """The runs of positions where one side's lowest estimate is *floor* or more, held for *held* positions; two of one side with none of the other's between are one."""
    out: list[list] = []
    j = 0
    while j <= v.n:
        s = next((s for s in ("white", "black") if (x := v.low(s, j)) is not None and x >= floor), None)
        k = j
        while s and k + 1 <= v.n and (x := v.low(s, k + 1)) is not None and x >= floor:
            k += 1
        if s and (k - j + 1 >= held or k == v.n):
            if out and out[-1][0] == s:
                out[-1][2] = k
            else:
                out.append([s, j, k])
        j = k + 1
    return [tuple(x) for x in out]


def measure(g: S.Game) -> dict:
    v = ST.View(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination)
    n = v.n
    boards = [chess.Board(p.fen) for p in v.p] + ([v.final] if v.final else [])
    mid = [0.5 if not e else sum(e) / len(e) for e in v.est]
    middle, end = divide([b.board_fen() for b in boards])
    r: dict = {"corpus": g.corpus, "key": g.key, "half": g.half, "n": n, "moves": v.number(n - 1), "term": v.termination, "res": g.result, "winner": v.winner, "pnr": v.pnr, "middle": middle, "end": end,
               "off": v.off_the_board}
    r["wild"] = round(sum(abs(a - b) for a, b in zip(mid, mid[1:])) / max(1, n), 4)
    b60, b70, b80 = stretches(v, 0.60), stretches(v, 0.70), stretches(v, 0.80)
    r["runs60"], r["runs70"], r["runs80"] = b60, b70, b80
    r["max_dev"] = round(max(sorted(abs(x - 0.5) for x in mid)[:-2] or [0]), 3)
    r["level_to"] = next((j for j in range(n) if all(abs(mid[k] - 0.5) > 0.2 for k in (j, min(n, j + 1)))), n)      # how long it stayed within 0.30 to 0.70
    r["level_to15"] = next((j for j in range(n) if all(abs(mid[k] - 0.5) > 0.15 for k in (j, min(n, j + 1)))), n)
    caps = [b.is_capture(chess.Move.from_uci(p.played)) for b, p in zip(boards, v.p)]
    chk = [b.is_check() for b in boards]
    r["caps"], r["checks"] = sum(caps), sum(chk)
    live = [i for i in range(n) if not v.dead(i)]
    r["live"] = len(live)
    r["wild_live"] = round(sum(abs(mid[i + 1] - mid[i]) for i in live) / max(1, len(live)), 4)
    r["big_live"] = sum(v.loss(i) >= 0.10 for i in live)
    peak = {s: [v.low(s, j) or 0 for j in range(n + 1)] for s in ("white", "black")}
    for t in (60, 65, 70, 75, 80):                                    # how often the side that stood at t or more changed, one position enough
        seq = [s for j in range(n + 1) for s in ("white", "black") if peak[s][j] >= t / 100]
        r[f"alt{t}"] = sum(a != b for a, b in zip(seq, seq[1:]))
    r["peaks"] = [round(max(peak[s]), 3) for s in ("white", "black")]
    e0 = end if end is not None else n
    r["live_end"] = sum(i >= e0 for i in live)
    r["open_end"] = sum(abs(mid[j] - 0.5) < 0.3 for j in range(e0, n + 1))
    piece = lambda b, c: sum(k * len(b.pieces(p, c)) for p, k in VALUE.items() if p != 1)      # noqa: E731
    hunts = {}
    for c in (True, False):                                            # each king: its moves in reply to a check, how far it was driven, the attackers' most
        z = [j for j in range(n) if boards[j].turn == c and chk[j]]
        hunts["white" if c else "black"] = [len(z), sum(boards[j].piece_type_at(chess.Move.from_uci(v.p[j].played).from_square) == 6 for j in z), max(F.rel_rank(b.king(c), c) for b in boards),
                                            max(len(F.king_attackers(b, c)) for b in boards), len(boards[-1].pieces(5, not c)) + 0, piece(boards[-1], not c)]
    r["hunts"] = hunts
    w, l = v.winner, v.loser
    if w:
        wc = w == "white"
        tip = r_tip = max([j for j in range(n + 1) if (v.high(w, j) or 0) < 0.60], default=-1) + 1
        r["tip"] = min(n, r_tip)
        before = mid[: max(1, min(n, tip))]
        r["dev_before"] = round(max(sorted(abs(x - 0.5) for x in before)[: -2 if len(before) > 4 else None] or [0]), 3)
        r["wild_before"] = round(sum(abs(a - b) for a, b in zip(before, before[1:])) / max(1, len(before) - 1), 4)
        r["big_before"] = sum(v.loss(i) >= 0.10 for i in range(min(n, tip) - 2))
        r["checks_before"] = sum(chk[: min(n, tip)])
        q = v.pnr if v.pnr is not None else n
        r["wpiece_pnr"] = [(1 if wc else -1) * mat(boards[j]) for j in range(q, min(n, q + 9) + 1)]
        r["mate_lead"] = (1 if wc else -1) * mat(boards[-2]) if n > 1 else 0
        pr = [i for i in range(n) if v.mover(i) == w and len(v.p[i].played) == 5]
        r["promo_lead"] = piece(boards[pr[0]], wc) - piece(boards[pr[0]], not wc) if pr else None
        r["l_king_home"] = F.rel_rank(boards[min(q, n)].king(not wc), not wc) == 0 and chess.square_file(boards[min(q, n)].king(not wc)) in (3, 4)
        r["dev_gap"] = len(F.minors_developed(boards[min(q, n)], wc)) - len(F.minors_developed(boards[min(q, n)], not wc))
        r["lq12"] = sum(boards[j].piece_type_at(chess.Move.from_uci(v.p[j].played).from_square) == 5 for j in range(min(24, n)) if v.mover(j) == l)
        not_top = [j for j in range(n + 1) if (v.high(w, j) or 0) < 0.60]
        r["top_from"] = (max(not_top) + 1) if not_top else 0           # from here the winner was always better
        not_even = [j for j in range(n + 1) if (v.high(w, j) or 0) < 0.45]
        r["never_worse_from"] = (max(not_even) + 1) if not_even else 0
        a, z = ST._balance(v) or 0, v.pnr if v.pnr is not None else n
        lost = [(round(v.loss(i), 3), i) for i in range(a, z) if v.mover(i) == l and not v.dead(i)]
        r["bal"], r["lost"] = a, sorted(lost, reverse=True)[:6]
        r["lost_total"] = round(sum(x for x, _ in lost), 3)
        r["lost_small"] = round(sum(x for x, _ in lost if x < 0.10), 3)
        r["lost_n"] = sum(x >= 0.02 for x, _ in lost)
        r["span"] = len(lost)
        r["best_loser"] = round(max((min(v.low(l, j) or 0, v.low(l, j + 1) or 0) for j in range(n)), default=0), 3)     # the loser's best standing held for two positions
        lk = l == "white"
        sq = [b.king(lk) for b in boards]
        dz = v.pnr if v.pnr is not None else n
        r["king_moves"] = sum(x != y for x, y in zip(sq, sq[1:]))
        r["king_out"] = max(F.rel_rank(x, lk) for x in sq)
        r["w_checks"] = sum(c and b.turn == lk for c, b in zip(chk, boards))
        r["w_checks_near"] = sum(chk[j] and boards[j].turn == lk for j in range(max(0, dz - 6), min(n, dz + 14) + 1))
        r["att_pnr"] = max((len(F.king_attackers(boards[j], lk)) for j in range(max(0, dz - 4), min(n, dz + 6) + 1)), default=0)
        r["att_end"] = len(F.king_attackers(boards[-1], lk))
        r["wmat"] = [(1 if w == "white" else -1) * mat(b) for b in (boards[min(n, dz)], boards[-1])]
        r["pieces_end"] = sum(len(boards[-1].pieces(p, not lk)) for p in (2, 3, 4, 5))
        r["queens_pnr"] = len(boards[min(n, dz)].pieces(5, True)) + len(boards[min(n, dz)].pieces(5, False))
        r["castled"] = any(boards[j].is_castling(chess.Move.from_uci(v.p[j].played)) for j in range(min(dz, n)) if v.mover(j) == l)
        r["undeveloped"] = 4 - len(F.minors_developed(boards[min(dz, n)], lk)) - (4 - sum(len(boards[min(dz, n)].pieces(p, lk)) for p in (2, 3)))
        r["queen_moves"] = sum(boards[j].piece_type_at(chess.Move.from_uci(v.p[j].played).from_square) == 5 for j in range(min(dz, n)) if v.mover(j) == l)
        r["w_minors"] = len(F.minors_developed(boards[min(dz, n)], not lk))
        r["promo"] = [i for i in range(n) if v.mover(i) == w and len(v.p[i].played) == 5]
        r["wpassed"] = max([F.rel_rank(x, not lk) for x in F.passed(boards[-1], not lk)] or [0])
        r["pawns_end"] = (1 if w == "white" else -1) * (len(boards[-1].pieces(1, True)) - len(boards[-1].pieces(1, False)))
    c = [x for x in g.clocks]
    if c and any(x is not None for x in c):
        first = next(x for x in c if x is not None)
        r["clock0"] = first
        r["clock_end"] = [next((c[j] for j in range(len(c) - 1, -1, -1) if j % 2 == s and c[j] is not None), None) for s in (0, 1)]
        if r.get("lost"):
            i = r["lost"][0][1]
            r["clock_blow"] = c[i] if i < len(c) else None
    r["tc"] = g.tc
    return r


def _his(row):
    g = S.his(row)
    return measure(g) if g and g.plies else None


def main() -> None:
    with ProcessPoolExecutor(5) as ex:
        out = [r for r in ex.map(_his, S.runs(), chunksize=16) if r] + list(ex.map(measure, S.lichess(), chunksize=4))
    with open(S.DATA / "measures.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in out)
    print(len(out), "games")


def table() -> dict:
    return {(r["corpus"], r["key"]): r for r in map(json.loads, open(S.DATA / "measures.jsonl"))}


def marked(name: str) -> list[tuple[dict, Counter]]:
    """(the game's measures, code -> how many of three markers)"""
    T = table()
    C = json.loads((S.MARKS / f"{name}.codes.json").read_text())
    return [(T[k["corpus"], k["key"]] | {"i": k["i"]}, Counter(x for m in C[str(k["i"])].values() for x in m)) for k in json.loads((S.MARKS / f"{name}.key.json").read_text())]


def show(name: str) -> None:
    for r, c in marked(name):
        print(r["i"], r["key"], r["res"], r["term"], "mv", r["moves"], "pnr", r["pnr"], "end", r["end"], "wild", r["wild"], r["wild_live"], "lev", r["level_to15"], r["level_to"], "/", r["n"], "dev", r["max_dev"], "top", r.get("top_from"), "bestL", r.get("best_loser"),
              "r80", [(a[0], b, z) for a, b, z in r["runs80"]], "lost", r.get("lost", [])[:3], "tot", r.get("lost_total"), "small", r.get("lost_small"), "k", r.get("king_moves"), r.get("king_out"), "chk", r.get("w_checks"), r.get("w_checks_near"),
              "att", r.get("att_pnr"), r.get("att_end"), "mat", r.get("wmat"), "und", r.get("undeveloped"), "cas", r.get("castled"), "qm", r.get("queen_moves"), "pro", len(r.get("promo", [])), "clk", r.get("clock_end"), r.get("clock_blow"), r.get("clock0"),
              "|", " ".join(f"{x}{k}" for x, k in c.most_common()))


if __name__ == "__main__":
    main() if sys.argv[1] == "all" else show(sys.argv[2])
