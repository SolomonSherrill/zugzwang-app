"""WHY-0 B: the Lichess sample analysed with the app's own pipeline (WHY.md "Data"). Engine: Stockfish 18, one thread.

    python tools/why0/analyse_lichess.py <out.jsonl> [n=400] [workers=4]

Of .work/why0/fresh_2026-0{8,9}.jsonl (tools/why0/extract_fresh.py), the first <n> games in the order of sha1("why0-pick:" + id)
are analysed as the app analyses a game (`analysis.analyze_game_plies` at ANALYSIS_STANDARD_DEPTH with the book in use, read only as
the tests read it, `tests/bookfile.real_book_path`; the engine configured by `configure_engine_for_analysis`, one thread), then the
coach's null searches and moments once per colour (as `sidecar/features/review.py` `_coach_row` computes them for a player of that
colour: one engine game identity per run's searches). One JSON line per game: the rows (MoveAnalysis as a dict), the final lines, per
colour the moments and the null payload, and the seconds taken. Never a database.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import chess  # noqa: E402
import chess.engine  # noqa: E402
import chess.pgn  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core import coach as CO  # noqa: E402
from zugzwang.core import labelling  # noqa: E402
from zugzwang.core import timeline as TL  # noqa: E402
from zugzwang.core.analysis import analyze_game_plies, configure_engine_for_analysis  # noqa: E402
from zugzwang.core.openings import OpeningsBook  # noqa: E402

from tools.why0 import common as CM  # noqa: E402

MAIN = Path.home() / "zugzwang"
FRESH = [MAIN / ".work" / "why0" / f"fresh_2026-0{m}.jsonl" for m in (8, 9)]
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"

ENGINE = None
BOOK = None


def pick_order(gid: str) -> str:
    return hashlib.sha1(("why0-pick:" + gid).encode()).hexdigest()


def games(n: int) -> list[dict]:
    gs = []
    for p in FRESH:
        with open(p) as f:
            gs += [json.loads(line) for line in f]
    gs.sort(key=lambda g: pick_order(g["id"]))
    return gs[:n]


def pgn_of(g: dict) -> str:
    b = chess.Board()
    game = chess.pgn.Game()
    game.headers["Event"] = "Rated game"
    game.headers["Site"] = "lichess"
    game.headers["White"] = "White"
    game.headers["Black"] = "Black"
    game.headers["WhiteElo"] = str(g["we"])
    game.headers["BlackElo"] = str(g["be"])
    game.headers["TimeControl"] = g["tc"]
    game.headers["Result"] = g.get("res") or "*"
    node = game
    for san in g["san"]:
        m = b.parse_san(san)
        node = node.add_variation(m)
        b.push(m)
    return str(game)


def _init() -> None:
    global ENGINE, BOOK
    from bookfile import real_book_path
    ENGINE = chess.engine.SimpleEngine.popen_uci(str(STOCKFISH))
    configure_engine_for_analysis(ENGINE)
    ENGINE.configure({"Threads": 1})
    BOOK = OpeningsBook(real_book_path())


def one(g: dict) -> str:
    t0 = time.monotonic()
    pgn = pgn_of(g)
    plies, final = [], []
    for ev in analyze_game_plies(ENGINE, pgn, C.ANALYSIS_STANDARD_DEPTH, openings=BOOK,
                                 ratings=labelling.game_ratings("lichess", pgn)):
        if ev[0] == "ply":
            if ev[3].ply < len(plies):
                plies[ev[3].ply] = ev[3]
            else:
                plies.append(ev[3])
        elif ev[0] == "done":
            final = ev[2]
        elif ev[0] in ("error", "engine_died"):
            return json.dumps({"id": g["id"], "error": str(ev[1:])})
    t1 = time.monotonic()
    coach = {}
    for colour in ("white", "black"):
        this_run = object()
        null_lines, kept = {}, {}
        for i in CO.user_plies(plies, colour):
            fen = CO.needs_null_search(plies, i)
            if fen is None:
                continue
            res = ENGINE.analyse(chess.Board(fen), chess.engine.Limit(depth=C.ANALYSIS_STANDARD_DEPTH), game=this_run)
            null_lines[i] = [m.uci() for m in res.get("pv", [])]
            kept[plies[i].ply] = TL.null_result(res, null_lines[i])
        moments = CO.moments_for_run(plies, final, colour, null_lines)
        coach[colour] = {"moments": json.dumps([m.to_dict() for m in moments]),
                         "null": TL.null_payload(C.ANALYSIS_STANDARD_DEPTH, kept)}
    return json.dumps({"id": g["id"], "half": g["half"], "month": g["month"], "we": g["we"], "be": g["be"], "tc": g["tc"],
                       "pgn": pgn, "depth": C.ANALYSIS_STANDARD_DEPTH,
                       "plies": [dataclasses.asdict(m) for m in plies], "final_lines": final, "coach": coach,
                       "seconds": {"analysis": round(t1 - t0, 2), "coach": round(time.monotonic() - t1, 2)}})


def main() -> int:
    out = Path(sys.argv[1])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    gs = games(n)
    done = set()
    if out.exists():
        with open(out) as f:
            done = {json.loads(line)["id"] for line in f}
    todo = [g for g in gs if g["id"] not in done]
    print(f"{len(gs)} games picked, {len(done)} already done, {len(todo)} to analyse; {workers} workers, one thread each, "
          f"depth {C.ANALYSIS_STANDARD_DEPTH}", flush=True)
    t0 = time.monotonic()
    ex = ProcessPoolExecutor(workers, initializer=_init)
    with open(out, "a") as f:
        for k, line in enumerate(ex.map(one, todo, chunksize=1), 1):
            f.write(line + "\n")
            f.flush()
            if k % 25 == 0:
                print(f"  {k}/{len(todo)} games, {time.monotonic() - t0:.0f} s", flush=True)
    print(f"wall {time.monotonic() - t0:.0f} s", flush=True)
    CM.finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
