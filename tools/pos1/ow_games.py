"""POS-1: the owner's games from a copy, in positions.py's game shape (POSITIONAL.md "The owner's set (OW)"). No engine.

Each Chess.com game's newest complete standard run: the moves played, White's win probability at every position from the
stored scores (the mover's view, depth 14; the final position from the last ply's score after the move), the ratings, the
clocks and the time control from the game's PGN headers and comments, the result. The owner's side is "owner", the other
"opp" (no account names leave the copy).
"""
from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core.classification import win_prob  # noqa: E402
from zugzwang.core.database import standard_run_sql  # noqa: E402
from zugzwang.positional import context as Cx  # noqa: E402

CLK = re.compile(r"\[%clk (\d+):(\d+):(\d+(?:\.\d+)?)\]")
HDR = re.compile(r'^\[(\w+) "([^"]*)"\]', re.M)
CLAMP = 1000


def _cp(cp, mate) -> int | None:
    if mate is not None:
        return CLAMP if mate >= 0 else -CLAMP
    if cp is None:
        return None
    return max(-CLAMP, min(CLAMP, cp))


def ow_games(path: str) -> Iterator[dict]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    games = con.execute(f"""SELECT g.external_id, g.player_color, g.pgn, g.opening_eco, r.id
        FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE g.source = 'chesscom' AND g.external_id IS NOT NULL AND r.completed_at IS NOT NULL
          AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')})
        ORDER BY g.external_id""").fetchall()
    for ext, colour, pgn, eco, run in games:
        rows = con.execute("""SELECT ply, played_uci, score_before_cp, score_before_mate, score_after_cp, score_after_mate,
            fen_before FROM move_analyses WHERE run_id = ? ORDER BY ply""", (run,)).fetchall()
        if not rows or rows[0][0] != 0 or rows[0][6].split()[0] != chess.STARTING_BOARD_FEN:
            continue
        if [r[0] for r in rows] != list(range(len(rows))):
            continue
        moves = [chess.Move.from_uci(r[1]) for r in rows]
        n = len(moves)
        wp, cp = [None] * (n + 1), [None] * (n + 1)
        for i, r in enumerate(rows):
            white = i % 2 == 0
            if r[2] is None and r[3] is None:
                continue
            p = win_prob(r[2], r[3])
            c = _cp(r[2], r[3])
            wp[i] = p if white else 1 - p
            cp[i] = c if white else -c
        last = rows[-1]
        if last[4] is not None or last[5] is not None:
            p = win_prob(last[4], last[5])           # the last mover's view after the move
            c = _cp(last[4], last[5])
            white = (n - 1) % 2 == 0
            wp[n] = p if white else 1 - p
            cp[n] = c if white else -c
        h = dict(HDR.findall(pgn))
        res = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(h.get("Result"))
        tc = h.get("TimeControl", "")
        base = None
        tc_li = ""
        if tc and "/" not in tc:
            parts = tc.split("+")
            try:
                base = int(parts[0])
                tc_li = f"{base}+{int(parts[1]) if len(parts) > 1 else 0}"
            except ValueError:
                base = None
        body = pgn[pgn.rfind("]") + 1:]
        clk = [int(a) * 3600 + int(b) * 60 + float(c) for a, b, c in CLK.findall(body)]
        if len(clk) != n:
            clk = []
        def elo(k):
            v = h.get(k, "")
            return int(v) if v.isdigit() else None
        owner_white = colour == "white"
        yield {"key": str(ext), "set": "ow", "moves": moves, "wp_white": wp, "cp_white": cp, "we": elo("WhiteElo"),
               "be": elo("BlackElo"), "w": "owner" if owner_white else "opp", "b": "opp" if owner_white else "owner",
               "speed": Cx.speed(tc_li) if tc_li else "?", "eco": eco or h.get("ECO"), "result": res, "clk": clk,
               "base": base}
    con.close()
