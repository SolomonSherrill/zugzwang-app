"""POINTS-0 B: every move of his gets its points lost (N3) and its category in every cut (N5), from the stored analysis. No engine.

    python tools/points0/measure.py [--limit N]     # .work/points0/moves.jsonl.gz and games.jsonl.gz

Per game: the latest complete standard run (N2), the coach's stored moments (K3, K4), the PGN's clocks (K2), the book flags (K1, the
opening's where), the phases (divider), the deciding move of a game he did not win (N5.6). Per move: L, phase, kind (both
assignments), the position before, Maia's p(best) at his rating (LEVEL-1's rows, N1), the concepts' boards for the quiet share.
"""
from __future__ import annotations

import gzip
import io
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.points0 import common as C  # noqa: E402

TIME_FLOOR = 10.0          # K2: his clock before the move at most max(10 s, 0.10 x base)
TIME_SHARE = 0.10
HUNG_MIN = 1.0             # K5 (as amended, K5'): the reply's static exchange less what his move took, at least 1 pawn
VALUES = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
WINNING, LOSING = 0.70, 0.30   # N5.3
FINDABLE, HARD = 0.50, 0.15    # N5.4


def loss(sb: tuple, sa: tuple) -> float | None:
    """N3: max(0, win_prob(before) - win_prob(after)), both stored from the mover's view; None without both scores."""
    from zugzwang.core.classification import win_prob
    if (sb[0] is None and sb[1] is None) or (sa[0] is None and sa[1] is None):
        return None
    return max(0.0, win_prob(*sb) - win_prob(*sa))


def time_low(clock_before: float | None, base: int | None) -> bool | None:
    """K2's rule; None where the game is not clocked."""
    if clock_before is None or base is None:
        return None
    return clock_before <= max(TIME_FLOOR, TIME_SHARE * base)


def kind(f: dict, with_time_and_opening: bool = True) -> str:
    """N5.2: the first that holds, in order. *f*: book, time_low, allowed, missed, hung, phase, forcing."""
    if f["book"]:
        return "book"
    if with_time_and_opening and f.get("time_low"):
        return "time"
    if f["allowed"]:
        return "allowed"
    if f["missed"]:
        return "missed"
    if f["hung"]:
        return "hung"
    if with_time_and_opening and f["phase"] == "opening":
        return "opening"
    if f["forcing"]:
        return "forcing"
    return "quiet"


def clock_before_move(clocks: list, ply: int, base: int) -> float | None:
    """K2: his clock before the move at *ply*: after his previous move (two plies back), or the base before his first."""
    return float(base) if ply < 2 else clocks[ply - 2]


def hung_net(fen_before: str, played: str, reply: str) -> bool:
    """K5': on the board after his move, the reply is a capture whose static exchange less what his move captured (pawn 1, minor 3,
    rook 5, queen 9; en passant 1) is at least HUNG_MIN."""
    import chess

    from zugzwang.core.explain import see
    b = chess.Board(fen_before)
    after = b.copy()
    after.push_uci(played)
    try:
        mv = chess.Move.from_uci(reply)
    except ValueError:
        return False
    if mv not in after.legal_moves or not after.is_capture(mv):
        return False
    pm = chess.Move.from_uci(played)
    took = 1 if b.is_en_passant(pm) else (VALUES[b.piece_at(pm.to_square).piece_type] if b.piece_at(pm.to_square) else 0)
    return see(after, mv) - took >= HUNG_MIN


def position(wp: float | None) -> str | None:
    if wp is None:
        return None
    return "winning" if wp >= WINNING else "losing" if wp < LOSING else "level"


def findability(p: float | None) -> str:
    if p is None:
        return "no Maia row"
    return "findable" if p >= FINDABLE else "hard" if p < HARD else "between"


def result_for(result: str, colour: str) -> str:
    if result == "1/2-1/2":
        return "draw"
    won = (result == "1-0") == (colour == "white")
    return "win" if won else "loss"


_DB = None
_MAIA: dict | None = None


def _init():
    global _DB, _MAIA
    from zugzwang.core.database import Database
    C.refuse_live(C.COPY)
    _DB = Database(C.COPY, read_only=True)
    _MAIA = {}
    for p in C.MAIA:
        with gzip.open(C.DATA / p.name, "rt") as f:
            for line in f:
                r = json.loads(line)
                _MAIA[(r["key"], r["ply"])] = (r["played"], r["p_best"])


def runs() -> list[tuple]:
    from zugzwang.core.database import standard_run_sql
    C.refuse_live(C.COPY)
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    rows = con.execute(f"""SELECT r.id, g.id, COALESCE(g.external_id, 'local-' || g.id), g.source, g.player_color, g.result,
            g.speed, g.played_at, g.opening_name, g.pgn,
            (SELECT moments_json FROM coach_moments c WHERE c.run_id = r.id)
        FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')})
        ORDER BY r.id""").fetchall()
    every = con.execute("SELECT count(*), sum(player_color IN ('white', 'black')) FROM games").fetchone()
    con.close()
    return rows, every


def _reply(plies, final_lines, i) -> list[str] | None:
    from zugzwang.core.coach import _refutation
    return _refutation(plies, final_lines, i)


def game(row) -> dict:
    try:
        return _game(row)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        return {"error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-1200:], "key": str(row[2])}


def _game(row) -> dict:
    import chess
    import chess.pgn

    from zugzwang.core import coach as CO
    from zugzwang.core import game_report as GR
    from zugzwang.core.classification import win_prob
    from zugzwang.core.divider import divide, phase_at
    from zugzwang.core.insights_v2 import family
    from zugzwang.core.pv_reading import read_line

    run_id, gid, ext, source, colour, result, speed, played_at, opening, pgn, moments_json = row
    key = f"friends:{ext}" if source == "friends" else str(ext)
    base = {"key": key, "gid": gid, "run_id": run_id, "source": source, "half": C.half(key)}
    if colour not in ("white", "black"):
        return {**base, "drop": "no side"}
    pg = chess.pgn.read_game(io.StringIO(pgn or ""))
    if pg is None:
        return {**base, "drop": "no PGN"}
    if pg.headers.get("SetUp") == "1" or pg.headers.get("Variant", "Standard") not in ("Standard", "Chess"):
        return {**base, "drop": "not a standard start"}
    plies = _DB.load_move_analyses(run_id)
    if not plies:
        return {**base, "drop": "no plies"}
    run = _DB.load_review_run(gid, run_id)
    final_lines = run.final_lines or []
    want = chess.WHITE if colour == "white" else chess.BLACK
    nodes = list(pg.mainline())
    moves = [n.move.uci() for n in nodes]
    clocks = [n.clock() for n in nodes]
    tc = GR.parse_time_control(pg.headers.get("TimeControl"))
    matches = len(moves) == len(plies) and all(m.played_uci == moves[m.ply] for m in plies if m.ply < len(moves))
    clocked = bool(tc) and matches and bool(clocks) and all(c is not None for c in clocks)
    # K3, K4 as amended (K3'): the coach's missed moments computed by today's code (COACH_VERSION 4) from the stored rows; the
    # copy's stored rows are version 3 (the backup predates FIX-1 B), whose missed moments are the same rule: compared, counted.
    moments = CO.moments_for_run(plies, final_lines, colour, None)
    allowed = {m.ply for m in moments if m.kind == "threat" and m.outcome == "missed"}
    missed = {m.ply for m in moments if m.kind == "chance" and m.outcome == "missed"}
    stored = CO.moments_from_json(moments_json) if moments_json else None
    stored_same = None
    if stored is not None:
        s_allowed = {m.ply for m in stored if m.kind == "threat" and m.outcome == "missed"}
        s_missed = {m.ply for m in stored if m.kind == "chance" and m.outcome == "missed"}
        stored_same = s_allowed == allowed and s_missed == missed
    middle, end = divide([m.fen_before.split(" ", 1)[0] for m in plies])
    phases = [phase_at(i, middle, end) for i in range(len(plies))]
    exit_ply = next((i for i, m in enumerate(plies) if not m.is_book), None)
    exit_side = None
    if exit_ply is not None:
        exit_side = "him" if chess.Board(plies[exit_ply].fen_before).turn == want else "opponent"
    res = result_for(result, colour)
    fam = family(opening)
    out_moves = []
    his_since_exit = 0
    no_score = 0
    for i, m in enumerate(plies):
        b = chess.Board(m.fen_before)
        if b.turn != want:
            continue
        if exit_ply is not None and i >= exit_ply and not m.is_book:
            his_since_exit += 1
        L = loss((m.score_before_cp, m.score_before_mate), (m.score_after_cp, m.score_after_mate))
        if L is None:
            no_score += 1
            continue
        wp = win_prob(m.score_before_cp, m.score_before_mate)
        clock_before = clock_before_move(clocks, m.ply, tc[0]) if clocked else None
        tl = time_low(clock_before, tc[0] if clocked else None)
        ref = _reply(plies, final_lines, i)
        after = b.copy()
        after.push_uci(m.played_uci)
        hung = False
        if ref and (i + 1 >= len(plies) or plies[i + 1].fen_before.split()[:4] == after.fen().split()[:4]):
            hung = hung_net(m.fen_before, m.played_uci, ref[0])
        forcing = False
        pv = [u for u in (m.pv_uci or "").split() if u]
        if pv:
            forcing = CO.proven(read_line(m.fen_before, pv, want, 0))
        if not forcing and ref:
            forcing = CO.proven(read_line(m.fen_before, [m.played_uci, *ref], want, 1))
        f = {"book": bool(m.is_book), "time_low": tl, "allowed": m.ply in allowed, "missed": m.ply in missed, "hung": hung,
             "phase": phases[i], "forcing": forcing}
        mr = _MAIA.get((key, m.ply))
        p_best, maia = None, "none"
        if mr is not None:
            if mr[0] == m.played_uci:
                p_best, maia = mr[1], "ok"
            else:
                maia = "mismatch"
        out_moves.append({
            "key": key, "ply": m.ply, "L": round(L, 6), "phase": phases[i], "kind": kind(f), "kind2": kind(f, False),
            "time_low": tl, "position": position(wp), "wp": round(wp, 6), "p_best": p_best, "maia": maia,
            "find": findability(p_best), "label": m.classification, "played": m.played_uci, "best": m.best_uci,
            "fen": m.fen_before, "pv": pv[:8], "reply": (ref or [])[:8], "book": bool(m.is_book),
            "since_exit": his_since_exit if (exit_ply is not None and i >= exit_ply and not m.is_book) else None,
            "clock_before": clock_before})
    # N5.6: the deciding move of a game he did not win
    deciding = None
    if res != "win" and out_moves:
        rp = GR._plies(plies)
        final = chess.Board(plies[-1].fen_before)
        final.push_uci(plies[-1].played_uci)
        v = GR.verdicts(GR.white_estimates(rp, final))
        pnr = GR.point_of_no_return(v)
        how = "largest loss"
        if pnr is not None and pnr[1] != colour and pnr[0] > 0:
            his = [mv["ply"] for mv in out_moves if mv["ply"] <= pnr[0] - 1]
            if his:
                deciding, how = max(his), "point of no return"
        if deciding is None:
            deciding = max(out_moves, key=lambda mv: (mv["L"], -mv["ply"]))["ply"]
        deciding = {"ply": deciding, "how": how}
    return {**base, "colour": colour, "result": res, "speed": speed or "none", "played_at": played_at,
            "month": (played_at or "")[:7], "family": fam, "clocked": clocked, "tc": tc, "matches": matches,
            "exit_ply": exit_ply, "exit_side": exit_side, "no_score": no_score, "deciding": deciding, "stored_same": stored_same,
            "n_allowed": len(allowed), "n_missed": len(missed),
            "moves": out_moves}


def main() -> int:
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    rows, every = runs()
    if limit:
        rows = rows[:limit]
    t0 = time.time()
    print(f"measure: {len(rows)} runs ({every[0]} games in the copy, {every[1]} with his side), {C.WORKERS} workers, "
          f"load {C.load_avg()}", flush=True)
    n = Counter()
    with gzip.open(C.MOVES, "wt") as fm, gzip.open(C.GAMES, "wt") as fg, \
            ProcessPoolExecutor(C.WORKERS, initializer=_init) as ex:
        for g in ex.map(game, rows, chunksize=8):
            if "error" in g:
                n["error"] += 1
                fg.write(json.dumps(g) + "\n")
                continue
            if "drop" in g:
                n["drop: " + g["drop"]] += 1
                fg.write(json.dumps(g) + "\n")
                continue
            moves = g.pop("moves")
            g["n_moves"] = len(moves)
            n["games"] += 1
            n["moves"] += len(moves)
            n["no score"] += g["no_score"]
            n["stored moments " + {True: "same", False: "differ", None: "absent"}[g["stored_same"]]] += 1
            for mv in moves:
                n["maia " + mv["maia"]] += 1
                fm.write(json.dumps(mv) + "\n")
            fg.write(json.dumps(g) + "\n")
    print(f"done in {time.time() - t0:.0f} s, load {C.load_avg()}: {dict(sorted(n.items()))}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
