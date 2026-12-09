"""LEVEL-1 B (COACH.md "LEVEL-1", P1, P2): Maia-3 23M over every move of the owner's games, at his rating in the game.

    ZUGZWANG_DATA_DIR=<temp folder holding maia/maia3-23m.npz> python tools/level1/maia_pass.py <copy.db> <out.jsonl.gz> [workers]

Reads a COPY of a backup (never the live database). Games: Chess.com bullet, blitz and rapid (daily and classical dropped, as MAIA-0
did), a standard start, both ratings in the PGN, a complete standard run. Each side's rating converted to Lichess by the app's
ChessGoals conversion (`explorer.chesscom_to_lichess`, clamped to the table's ends). Maia runs through the app's own runtime
(`zugzwang.maia.runtime.Runtime`, one thread a process). Writes one line per move of his: the key (platform game id), ply, half,
speed, the ratings fed, the stored best move and its scores, the second line's score, the label, book or not, the clock left and the
time spent, and Maia's p(best), p(played) and top five. No engine. Player names are not copied.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import multiprocessing as mp
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SPEEDS = ("bullet", "blitz", "rapid")
#: --other: the games B1 and B2 drop (daily, classical), for Focus (B3) and the app, each rating converted by the rapid
#: column (the explorer's rule for classical; daily has no column of its own; decided for the owner)
OTHER = {None: "rapid", "classical": "rapid"}


def half(key: str) -> int:
    """P1: 0 = half A (thresholds chosen), 1 = half B (checked)."""
    return hashlib.sha1(("level1:" + key).encode()).digest()[0] & 1


def time_control(tc: str | None) -> tuple[int, int] | None:
    if not tc or tc in ("-", "?") or "/" in tc:
        return None
    base, _, inc = tc.partition("+")
    try:
        return int(base), int(inc or 0)
    except ValueError:
        return None


def games(db: str, other: bool = False) -> list[dict]:
    import chess.pgn
    from zugzwang.core.db.model import standard_run_sql
    from zugzwang.core.explorer import chesscom_to_lichess
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute(f"""SELECT g.id, g.external_id, g.speed, g.player_color, g.pgn, g.played_at,
        (SELECT max(r.id) FROM analysis_runs r WHERE r.game_id = g.id AND r.completed_at IS NOT NULL AND {standard_run_sql('r')})
        FROM games g WHERE g.source = 'chesscom'""").fetchall()
    out, why = [], {}
    for gid, ext, speed, colour, pgn, played_at, run_id in rows:
        def drop(k):
            why[k] = why.get(k, 0) + 1
        if (speed in OTHER) if other else (speed not in SPEEDS):
            conv = OTHER.get(speed, speed) if other else speed
        else:
            drop(f"speed {speed}")
            continue
        if run_id is None:
            drop("no complete standard run")
            continue
        g = chess.pgn.read_game(io.StringIO(pgn))
        h = g.headers
        if h.get("SetUp") == "1" or h.get("Variant", "Standard") not in ("Standard", "Chess"):
            drop("not a standard start")
            continue
        try:
            we, be = int(h.get("WhiteElo", "")), int(h.get("BlackElo", ""))
        except ValueError:
            drop("no ratings")
            continue
        nodes = list(g.mainline())
        moves = [n.move.uci() for n in nodes]
        clocks = [n.clock() for n in nodes]
        plies = con.execute("""SELECT ply, played_uci, best_uci, score_before_cp, score_before_mate, score_after_cp,
            score_after_mate, second_best_uci, second_best_cp, second_best_mate, classification, is_book
            FROM move_analyses WHERE run_id = ? ORDER BY ply""", (run_id,)).fetchall()
        if len(plies) != len(moves) or any(p[1] != moves[p[0]] for p in plies):
            drop("run does not match the PGN")
            continue
        wl, wwhere = chesscom_to_lichess(we, conv)
        bl, bwhere = chesscom_to_lichess(be, conv)
        out.append({"gid": gid, "key": str(ext), "speed": speed, "colour": colour, "played_at": played_at,
                    "run_id": run_id, "we": we, "be": be, "wl": wl, "bl": bl, "off": [wwhere, bwhere],
                    "tc": time_control(h.get("TimeControl")), "moves": moves, "clocks": clocks,
                    "plies": [list(p) for p in plies]})
    return out, why, len(rows)


_RT = None


def _init():
    global _RT
    from zugzwang.maia.runtime import Runtime
    _RT = Runtime(threads=1)


def work(g: dict) -> tuple[list[dict], float, int]:
    from zugzwang.core.game_report import time_spent
    me = 0 if g["colour"] == "white" else 1
    mine = [p for p in g["plies"] if p[0] % 2 == me]
    if not mine:                      # a game over before his first move: nothing to predict
        return [], 0.0, 0
    t0 = time.perf_counter()
    res = _RT.predict_sync(timeout=600, moves=g["moves"], plies=[p[0] for p in mine],
                           white_elo=g["wl"], black_elo=g["bl"], top=None)
    dt = time.perf_counter() - t0
    tc = g["tc"]
    spent = time_spent(g["clocks"], tc[0], tc[1]) if tc and all(c is not None for c in g["clocks"]) else None
    rows = []
    for p, r in zip(mine, res):
        ply, played, best, sbc, sbm, sac, sam, sec, secc, secm, cls, book = p
        probs = dict((u, pr) for u, pr in r["moves"])
        rows.append({"key": g["key"], "ply": ply, "half": half(g["key"]), "speed": g["speed"], "played_at": g["played_at"],
                     "gid": g["gid"], "run_id": g["run_id"],
                     "elo": g["wl"] if me == 0 else g["bl"], "opp_elo": g["bl"] if me == 0 else g["wl"],
                     "raw_elo": g["we"] if me == 0 else g["be"], "off": g["off"][me],
                     "played": played, "best": best, "sb": [sbc, sbm], "sa": [sac, sam], "second": sec, "ss": [secc, secm],
                     "cls": cls, "book": bool(book), "tc": tc,
                     "clock_before": (g["clocks"][ply - 2] if ply >= 2 else (tc[0] if tc else None)) if g["clocks"][ply] is not None else None,
                     "clock_after": g["clocks"][ply], "spent": spent[ply] if spent else None,
                     "p_best": probs.get(best) if best else None, "p_played": probs.get(played),
                     "top": [[u, round(pr, 5)] for u, pr in r["moves"][:5]], "n_legal": len(r["moves"])})
    return rows, dt, len(mine)


def main() -> int:
    db, out = sys.argv[1], sys.argv[2]
    args = [a for a in sys.argv[3:] if not a.startswith("--")]
    workers = int(args[0]) if args else 5
    gs, why, total = games(db, other="--other" in sys.argv)
    print(f"{total:,} Chess.com games; kept {len(gs):,}; " + "; ".join(f"{k}: {v:,}" for k, v in sorted(why.items())), flush=True)
    t0 = time.perf_counter()
    times, n_pos = [], 0
    with gzip.open(out, "wt") as fo, mp.get_context("spawn").Pool(workers, initializer=_init) as pool:
        for rows, dt, n in pool.imap_unordered(work, gs, chunksize=4):
            for r in rows:
                fo.write(json.dumps(r, separators=(",", ":")) + "\n")
            times.append((dt, n))
            n_pos += n
    wall = time.perf_counter() - t0
    load = os.getloadavg()
    per = sorted(dt / n for dt, n in times if n)
    pg = sorted(dt for dt, _ in times)
    print(f"positions {n_pos:,} in {len(times):,} games; wall {wall:.1f} s with {workers} processes of one thread; "
          f"per position median {per[len(per)//2]*1000:.2f} ms; per game median {pg[len(pg)//2]:.2f} s, "
          f"90th percentile {pg[int(len(pg)*0.9)]:.2f} s; load average at the end {load[0]:.2f} {load[1]:.2f} {load[2]:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
