"""WEB-1c C1: the phone Review's summary reads one game's rating change (rpc_game_rating_change), as Games' rows do."""
import chess
import chess.pgn

from zugzwang.core.database import Database
from zugzwang.core import games_list as GL


def _save(db, n, diff_w, diff_b, rated=True):
    g = chess.pgn.Game()
    g.headers.update({"Event": "Rated blitz game" if rated else "Casual blitz game", "White": "player_a", "Black": "player_b",
                      "WhiteElo": "1500", "BlackElo": "1510", "WhiteRatingDiff": diff_w, "BlackRatingDiff": diff_b, "Result": "1-0"})
    g.add_variation(chess.Move.from_uci("e2e4"))
    return db.save_game(played_at=f"2026-11-0{n}T10:00:00+00:00", player_color="white", skill_level=0, result="1-0", termination="",
                        move_count=1, pgn=str(g), final_fen=chess.Board().fen(), source="lichess", external_id=f"t{n:06d}")


def test_game_rating_change_matches_the_games_list(tmp_path):
    db = Database(tmp_path / "z.db")
    a = _save(db, 1, "+8", "-8")
    b = _save(db, 2, "", "")
    rows = GL.load_rows(db._conn)
    ch = GL.rating_changes(rows)
    assert ch.get(a) == {"white": 8, "black": -8}
    assert ch.get(b) is None
    db.close()
