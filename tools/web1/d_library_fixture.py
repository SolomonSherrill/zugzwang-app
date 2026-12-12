"""WEB-1 D's browser check (tools/web1/d_browser.mjs): a small library to import, and the counts of a library file.

    python tools/web1/d_library_fixture.py make <path>      # 12 made-up games (ids d000001…), 5 with a standard review, 3 Practice items
    python tools/web1/d_library_fixture.py count <path>     # {"games", "standardRuns", "plies", "practice", "attempts"} as JSON

Made-up games only (two invented players, ids of our own): nothing of anyone's."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402
import chess.pgn  # noqa: E402

from zugzwang.core.database import Database  # noqa: E402
from zugzwang.core.db.model import standard_run_sql  # noqa: E402

OPENINGS = [["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"], ["d4", "d5", "c4", "e6", "Nc3", "Nf6"], ["e4", "c5", "Nf3", "d6", "d4", "cxd4"],
            ["c4", "e5", "Nc3", "Nf6", "g3", "d5"]]


def make(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    for f in path.parent.glob(path.name + "*"):
        f.unlink()
    db = Database(path)
    for n in range(12):
        board = chess.Board()
        game = chess.pgn.Game()
        game.headers.update({"Event": "Rated blitz game", "Site": "https://lichess.org/d%06d" % (n + 1), "White": "player_a",
                             "Black": "player_b", "Result": "*", "UTCDate": f"2026.11.{n + 1:02d}", "UTCTime": "10:00:00"})
        node = game
        for san in OPENINGS[n % 4]:
            node = node.add_variation(board.parse_san(san))
            board.push_san(san)
        gid = db.save_game(played_at=f"2026-11-{n + 1:02d}T10:00:00+00:00", player_color="white", skill_level=0, result="*",
                           termination="", move_count=len(OPENINGS[n % 4]), pgn=str(game), final_fen=board.fen(),
                           source="lichess", external_id="d%06d" % (n + 1))
        if n < 5:
            rid = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
            b = chess.Board()
            for p, san in enumerate(OPENINGS[n % 4]):
                mv = b.parse_san(san)
                db._conn.execute("INSERT INTO move_analyses (run_id, ply, fen_before, played_uci, pv_uci, classification) "
                                 "VALUES (?, ?, ?, ?, ?, 'best')", (rid, p, b.fen(), mv.uci(), mv.uci()))
                b.push(mv)
            db._conn.execute("UPDATE analysis_runs SET completed_at = created_at WHERE id = ?", (rid,))
        if n < 3:
            cur = db._conn.execute(
                "INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key, ply, created_at) "
                "VALUES ('game', 'find', 'fork', 'chance:fork', ?, 'e2e4', ?, ?, 2, '2026-11-20T10:00:00+00:00')",
                (chess.STARTING_FEN, gid, "d%06d" % (n + 1)))
            db._conn.execute("INSERT INTO practice_attempts (item_id, kind, source, at, answer_uci, correct) "
                             "VALUES (?, 'find', 'game', '2026-11-21T10:00:00+00:00', 'e2e4', 1)", (cur.lastrowid,))
    db._conn.commit()
    db.close()


def count(path: Path) -> dict:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    q = lambda s: c.execute(s).fetchone()[0]  # noqa: E731
    out = {"games": q("SELECT COUNT(*) FROM games"),
           "standardRuns": q(f"SELECT COUNT(*) FROM analysis_runs r WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')}"),
           "plies": q("SELECT COUNT(*) FROM move_analyses"),
           "practice": q("SELECT COUNT(*) FROM practice_items"), "attempts": q("SELECT COUNT(*) FROM practice_attempts"),
           "integrity": q("PRAGMA integrity_check")}
    c.close()
    return out


if __name__ == "__main__":
    what, p = sys.argv[1], Path(sys.argv[2])
    if what == "make":
        make(p)
        print(json.dumps(count(p)))
    else:
        print(json.dumps(count(p)))
