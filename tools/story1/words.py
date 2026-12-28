"""STORY-1 B: the packs the blind markers describe (U2, U3), and the counts over their coded words (U4). No engine.

    python tools/story1/words.py wild             # .work/xp/STORY-1/wild.json: each game's length and wildness
    python tools/story1/words.py pack             # .work/xp/STORY-1/marks/B.p1.txt ... and review/scratch/story1/B.set.txt
    python tools/story1/words.py shuffle          # the markers' sentences without game or marker: marks/B.words.txt, its key apart
    python tools/story1/words.py count            # review/scratch/story1/words.out
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story1 import common as S  # noqa: E402
from tools.story0 import marks_moments as M  # noqa: E402
from tools.story0 import picks as P  # noqa: E402

import chess  # noqa: E402

from zugzwang.core import story as ST  # noqa: E402

PACK = 20
VALUE = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}


def wild(g: S.Game) -> tuple:
    """Its length in half-moves and the mean change of White's expected points per half-move."""
    v = ST.View(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination)
    e = [x[-1] for x in v.est if x]
    return g.corpus, g.key, v.n, round(sum(abs(a - b) for a, b in zip(e, e[1:])) / max(1, len(e) - 1), 5)


def _his(row):
    g = S.his(row)
    return wild(g) if g and g.plies else None


def main_wild() -> None:
    S.check_copy()
    with ProcessPoolExecutor(5) as ex:
        out = [r for r in ex.map(_his, S.runs(), chunksize=16) if r] + list(ex.map(wild, S.lichess(), chunksize=4))
    (S.DATA / "wild.json").write_text(json.dumps(out))
    print(len(out), "games")


def left(b: chess.Board) -> str:
    """What is on the board and the material balance, in the usual values."""
    def men(c):
        return "".join(f"{len(b.pieces(p, c)) if len(b.pieces(p, c)) > 1 else ''}{chess.piece_symbol(p).upper()} " for p in (5, 4, 3, 2, 1) if b.pieces(p, c)).strip() or "king only"
    d = sum(v * (len(b.pieces(p, True)) - len(b.pieces(p, False))) for p, v in VALUE.items())
    return f"[White {men(True)} | Black {men(False)} | {'material level' if not d else ('White' if d > 0 else 'Black') + f' {abs(d)} up'}]"


def clock(s: float | None) -> str:
    return "" if s is None else f"; {int(s) // 60}:{int(s) % 60:02d}"


def moves_text(g: S.Game) -> str:
    """Four moves a line, each with the stored evaluation after it (White's view) and the mover's clock where stored; then what is on the board."""
    out, line = [], []
    for i, m in enumerate(g.plies):
        b = chess.Board(m.fen_before)
        san = b.san(chess.Move.from_uci(m.played_uci))
        n = f"{b.fullmove_number}{'.' if b.turn else '...'}"
        b.push_uci(m.played_uci)
        t = clock(g.clocks[i]) if i < len(g.clocks) else ""
        score = "" if b.is_game_over() else M.ev(m.score_after_cp, m.score_after_mate, not b.turn)
        line.append(f"{n}{san}" + (f" ({score}{t})" if score or t else ""))
        if b.turn and (b.fullmove_number - 1) % 4 == 0 or i == len(g.plies) - 1:
            out.append("  ".join(line) + "   " + left(b))
            line = []
    return "\n".join(out)


def tc(g: S.Game) -> str:
    return f" Time control {g.tc} (seconds, plus seconds a move)." if g.tc and re.fullmatch(r"\d+(\+\d+)?", str(g.tc)) else ""


def choose() -> list[dict]:
    K, W = S.kinds(), {(c, k): (n, w) for c, k, n, w in json.loads((S.DATA / "wild.json").read_text())}
    R = [{**r, "size": W[c, k][0], "wild": W[c, k][1]} for (c, k), r in K.items() if r["half"] == "A" and not r["error"] and r["kind"] != P.KINDS[0] and (c, k) in W]
    F = S.fresh(R, wide=True)
    print("fresh, half A:", dict(Counter((r["corpus"], r["kind"]) for r in F)))
    got: list[dict] = []
    for i, kd in enumerate(P.KINDS[1:]):
        for corpus, cells in (("his", [(0, 0), (0, 1), (1, 0), (1, 1)]), ("lichess", [(0, 0), (1, 1)] if i % 2 else [(0, 1), (1, 0)])):
            C = [r for r in R if r["corpus"] == corpus and r["kind"] == kd]
            a, w = statistics.median(r["size"] for r in C), statistics.median(r["wild"] for r in C)
            pool = sorted((r for r in F if r["corpus"] == corpus and r["kind"] == kd), key=lambda r: S.sha("B", r["key"]))
            take = []
            for lo, wi in cells:
                x = next((r for r in pool if r not in take and (r["size"] > a) == bool(lo) and (r["wild"] > w) == bool(wi)), None)
                take += [x] if x else []
            take += [r for r in pool if r not in take][: len(cells) - len(take)]
            got += take
    for corpus, n in (("his", 40), ("lichess", 20)):
        have = [r for r in got if r["corpus"] == corpus]
        big = Counter(r["kind"] for r in F if r["corpus"] == corpus).most_common(1)[0][0]
        got += sorted((r for r in F if r["corpus"] == corpus and r["kind"] == big and r not in have), key=lambda r: S.sha("B", r["key"]))[: n - len(have)]
    return sorted(got, key=lambda r: S.sha("order", "B", r["key"]))


def game_text(i: int, g: S.Game) -> str:
    return f"### GAME {i}\nResult: {g.result}. {M.how(g)}{tc(g)}\n{moves_text(g)}\n"


def write_packs(name: str, rows: list[dict], size: int = PACK) -> None:
    S.MARKS.mkdir(parents=True, exist_ok=True)
    S.SCRATCH.mkdir(parents=True, exist_ok=True)
    G = S.games([(r["corpus"], r["key"]) for r in rows])
    out: dict = defaultdict(list)
    key = []
    for i, r in enumerate(rows, 1):
        p = 1 + (i - 1) // size
        out[p].append(game_text(i, G[r["corpus"], r["key"]]))
        key.append({"i": i, "pack": p, **{k: r.get(k) for k in ("corpus", "key", "kind", "size", "wild", "why")}})
    for p, v in out.items():
        (S.MARKS / f"{name}.p{p}.txt").write_text("\n".join(v))
    (S.MARKS / f"{name}.key.json").write_text(json.dumps(key, indent=1))
    (S.SCRATCH / f"{name}.set.txt").write_text("".join(f"{k['i']}\t{k['corpus']}\t{k['key']}\t{k['kind']}\n" for k in key))
    S.draw([(r["key"], q) for r in rows for q in sorted({i for w in r["ways"].values() for i in w} or {0})])
    print(name, len(key), dict(Counter((k["corpus"], k["kind"]) for k in key)))


def answers(name: str) -> dict[int, dict[str, tuple[str, str]]]:
    """game -> marker -> (what kind of game, how it was decided)"""
    out: dict = defaultdict(dict)
    for f in sorted(S.MARKS.glob(f"{name}.m?.p*.txt")):
        for line in f.read_text().splitlines():
            if m := re.match(r"\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(.+)", line):
                out[int(m[1])][f.name.split(".")[1]] = (m[2], m[3])
    return out


def shuffle(name: str = "B") -> None:
    A = answers(name)
    rows = sorted(((i, w, *t) for i, m in A.items() for w, t in m.items()), key=lambda r: S.sha("words", r[0], r[1]))
    (S.MARKS / f"{name}.words.txt").write_text("".join(f"{n} | KIND: {a} | DECIDED: {b}\n" for n, (_i, _w, a, b) in enumerate(rows, 1)))
    (S.MARKS / f"{name}.words.key.json").write_text(json.dumps([[n, i, w] for n, (i, w, _a, _b) in enumerate(rows, 1)]))
    print(len(rows), "pairs; games with three:", sum(len(m) == 3 for m in A.values()))


if __name__ == "__main__":
    {"wild": main_wild, "pack": lambda: write_packs("B", choose()), "shuffle": shuffle}[sys.argv[1]]()
