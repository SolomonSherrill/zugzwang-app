"""EXPLAIN-MAP E8, as changed once after round 1 (24 of 30): tactical or quiet, from said.jsonl's rows. No engine.

    python tools/xmap/tactic.py [--workers N]      # -> .work/xmap/tactic2.jsonl: corpus, key, ply, why ([] = quiet)

What changed, and the misses that showed it:
  - the balance is measured from before the capture being answered: where the best line's first move takes back on the square the previous
    move captured on, both lines are read against the board before that capture (a recapture that completes an even trade is quiet);
  - a proven win counts only with a pawn or more changed against that balance, or a mate (the far half of an even trade is no win);
  - the horizons are 2, 4, 6 and 8 half-moves; a stored mate counts at any distance.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

SWING = 2.0
TRADE = 1.0            # a proven win has to change at least this much
HORIZONS = (2, 4, 6, 8)


def swings(r: dict, prev: dict | None) -> dict:
    """{best, played: the largest change of the settled balance on that line, in pawns, + for the mover} (0.0 with no line)."""
    import chess

    from zugzwang.core import pv_reading as P
    from zugzwang.core.explain_text import _walk
    want = r["fen"].split()[1] == "w"
    ref = P.balance(chess.Board(r["fen"]), want)
    if prev and r["pv"]:
        pb, pm = chess.Board(prev["fen"]), chess.Move.from_uci(prev["played"])
        if pb.is_capture(pm) and not pb.is_en_passant(pm) and chess.Move.from_uci(r["pv"][0]).to_square == pm.to_square:
            ref = P.balance(pb, want)
    out = {}
    for name, line in (("best", r["pv"]), ("played", [r["played"], *r["after"]] if r["after"] else [])):
        w = _walk(r["fen"], line, want)
        out[name] = max((w.settled[h] - ref for h in HORIZONS if line and h <= w.length), key=abs, default=0.0)
    return out


def why_tactical(r: dict, prev: dict | None) -> list[str]:
    why = ["mate"] if any(s[1] is not None for s in (r["sb"], r["sa"])) else []
    for name, d in swings(r, prev).items():
        d = abs(d)
        if d >= SWING:
            why.append(f"{name}: material")
        elif d >= TRADE and f"{name}: a proven win" in r["tac"]:
            why.append(f"{name}: a proven win")
    return why


def game(rs: list[dict]) -> list[dict]:
    by = {r["ply"]: r for r in rs}
    return [{"corpus": r["corpus"], "key": r["key"], "ply": r["ply"], "why": why_tactical(r, by.get(r["ply"] - 1))} for r in rs]


def games():
    keep = ("corpus", "key", "ply", "fen", "played", "pv", "after", "sb", "sa", "tac")
    for _k, g in groupby(C.rows(C.SAID), key=lambda r: (r["corpus"], r["key"])):
        yield [{k: r[k] for k in keep} for r in g]


def main() -> int:
    t0, n, t, changed = time.time(), 0, 0, 0
    w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 4
    old = {(r["corpus"], r["key"], r["ply"]): bool(r["tac"]) for r in C.rows(C.SAID)}
    with ProcessPoolExecutor(w) as ex, open(C.TACTIC, "w") as f:
        for out in ex.map(game, games(), chunksize=16):
            for x in out:
                n += 1
                t += bool(x["why"])
                changed += bool(x["why"]) != old[(x["corpus"], x["key"], x["ply"])]
                f.write(json.dumps(x) + "\n")
    s = f"== EXPLAIN-MAP E8, the changed definition: {n} moves, {t} tactical; {changed} differ from the first definition ({time.time() - t0:.0f} s, no engine)"
    print(s)
    (C.SCRATCH / "b_tactic2.out").write_text(s + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
