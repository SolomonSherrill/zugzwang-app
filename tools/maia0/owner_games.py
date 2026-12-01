"""MAIA-0 C: the owner's Chess.com games as Maia inputs (MAIA.md "The owner's games (transfer)"). No engine.

    python tools/maia0/owner_games.py <copy.db> <out.jsonl>

Reads a COPY of a backup (never the live database). Keeps Chess.com games with both ratings in the PGN, speed bullet,
blitz or rapid (Chess.com's own time class as stored; daily dropped), a standard start, at least 10 plies. Each rating is
converted to the Lichess rating of the same speed with the ChessGoals table the app ships (common.chesscom_to_lichess);
a side whose rating is off the table is marked and its plies are not counted. Writes one line per game: key
("cc:" + Chess.com game id), speed, the raw and converted ratings, the owner's colour, the moves (UCI), and per side the
cell (speed, converted band) or null. Prints what it kept and dropped. Player names are not copied.
"""
from __future__ import annotations

import io
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import chess
import chess.pgn

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import CHESSCOM_TO_LICHESS, _table, band200, chesscom_to_lichess, half  # noqa: E402


def clamped(rating: int, speed: str) -> int:
    src = CHESSCOM_TO_LICHESS[speed][0]
    xs = sorted(r[src] for r in _table() if r.get(src) is not None)
    return chesscom_to_lichess(min(max(rating, xs[0]), xs[-1]), speed)


def main() -> int:
    db, out = sys.argv[1], sys.argv[2]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("SELECT external_id, speed, player_color, pgn FROM games WHERE source = 'chesscom'").fetchall()
    why: Counter = Counter()
    kept = 0
    with open(out, "w") as fo:
        for ext, speed, colour, pgn in rows:
            if speed not in ("bullet", "blitz", "rapid"):
                why["speed " + str(speed)] += 1
                continue
            g = chess.pgn.read_game(io.StringIO(pgn))
            if g is None:
                why["unreadable"] += 1
                continue
            h = g.headers
            if h.get("SetUp") == "1" or h.get("Variant", "Standard") not in ("Standard", "Chess"):
                why["not a standard start"] += 1
                continue
            try:
                we, be = int(h.get("WhiteElo", "")), int(h.get("BlackElo", ""))
            except ValueError:
                why["no ratings"] += 1
                continue
            moves = [m.uci() for m in g.mainline_moves()]
            if len(moves) < 10:
                why["under 10 plies"] += 1
                continue
            wl, bl = chesscom_to_lichess(we, speed), chesscom_to_lichess(be, speed)
            # Maia's inputs need a number for both sides: an off-table side is fed the table's nearest end
            # (its own plies are not counted; only as the opponent's rating does it matter).
            wi, bi = clamped(we, speed), clamped(be, speed)
            cells = {"w": None if wl is None else {"speed": speed, "band": band200(wl)},
                     "b": None if bl is None else {"speed": speed, "band": band200(bl)}}
            why["off-table side"] += (wl is None) + (bl is None)
            fo.write(json.dumps({"id": "cc:" + str(ext), "speed": speed, "we_raw": we, "be_raw": be,
                                 "we": wl, "be": bl, "we_in": wi, "be_in": bi, "owner": "w" if colour == "white" else "b",
                                 "uci": moves, "cells": cells, "half": half("cc:" + str(ext))},
                                separators=(",", ":")) + "\n")
            kept += 1
    print(f"{db}: {len(rows):,} Chess.com games; kept {kept:,}; " + "; ".join(f"{k}: {v:,}" for k, v in sorted(why.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
