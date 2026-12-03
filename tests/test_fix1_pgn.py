"""FIX-1 D (APPROVED 2026-12-02): sharing a game as PGN. Round trips through python-chess for each option (none, labels,
explanations, both), on a Friends game and a Spar game (constructed: the headers each source writes, clocks on every move)."""
from __future__ import annotations

import io

import chess
import chess.pgn
import pytest

import sidecar.main as sidecar
from zugzwang.core import pgn_export as P
from zugzwang.core.database import Database, MoveAnalysis

MOVES = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "f3g5", "d7d5"]
CLOCKS = ["0:05:00", "0:04:58", "0:04:55", "0:04:51", "0:04:50", "0:04:40", "0:04:41", "0:04:30"]


def _pgn(white: str, black: str, event: str) -> str:
    g = chess.pgn.Game()
    g.headers.update({"Event": event, "Site": "Zugzwang", "Date": "2026.12.02", "White": white, "Black": black,
                      "Result": "*", "TimeControl": "300+0"})
    node = g
    for u, c in zip(MOVES, CLOCKS):
        node = node.add_variation(chess.Move.from_uci(u))
        node.comment = f"[%clk {c}]"
    return str(g)


FRIENDS = _pgn("me", "a_friend", "Game with a friend")
SPAR = _pgn("me", "Coach", "Spar")
LABELS = {1: "great", 3: "inaccuracy", 5: "mistake", 6: "blunder", 7: "best", 0: "book", 2: "brilliant", 4: "miss"}
NOTES = {6: "Ng5 attacks f7 {twice}.", 2: "A developing move."}


def _read(text: str) -> chess.pgn.Game:
    g = chess.pgn.read_game(io.StringIO(text))
    assert g is not None and not g.errors
    return g


@pytest.mark.parametrize("pgn", [FRIENDS, SPAR], ids=["friends", "spar"])
@pytest.mark.parametrize("labels,notes", [(None, None), (LABELS, None), (None, NOTES), (LABELS, NOTES)],
                         ids=["plain", "labels", "explanations", "both"])
def test_round_trip(pgn, labels, notes):
    out = P.export(pgn, labels, notes)
    a, b = _read(pgn), _read(out)
    assert [m.uci() for m in b.mainline_moves()] == MOVES == [m.uci() for m in a.mainline_moves()]
    assert dict(b.headers) == dict(a.headers)                                  # the headers as stored
    assert [n.clock() for n in b.mainline()] == [n.clock() for n in a.mainline()]   # the clocks as stored
    nodes = list(b.mainline())
    want = {i: P.LABEL_NAGS[lab] for i, lab in (labels or {}).items() if lab in P.LABEL_NAGS}
    assert {i: n.nags for i, n in enumerate(nodes) if n.nags} == {i: {v} for i, v in want.items()}
    for i, n in enumerate(nodes):
        if notes and i in notes:
            assert notes[i].replace("{", "(").replace("}", ")") in n.comment
        else:
            assert n.comment.strip() == f"[%clk {CLOCKS[i]}]"
    if labels is None and notes is None:
        assert out == pgn.strip() + "\n"                                           # the stored text itself
    assert out.split("\n\n")[0] == pgn.split("\n\n")[0]                           # the header lines as stored, no more


def test_headers_as_stored():
    """Checker D, 2: python-chess's export would add the roster's placeholders (Site "?", Date "????.??.??", Round "?")."""
    pgn = '[Event "x"]\n[White "a"]\n[Black "b"]\n[Result "*"]\n\n1. e4 { [%clk 0:05:00] } e5 *\n'
    out = P.export(pgn, {0: "blunder"}, {1: "A reply."})
    assert out.startswith('[Event "x"]\n[White "a"]\n[Black "b"]\n[Result "*"]\n\n1. e4 $4')
    assert "Site" not in out and "Round" not in out
    assert _read(out).mainline_moves() is not None


def test_a_game_with_no_names():
    assert P.filename({"White": "?", "Black": "?"}) == "White vs Black.pgn"


def test_the_symbols():
    out = P.export(SPAR, {6: "blunder", 5: "mistake", 3: "inaccuracy", 2: "brilliant", 1: "great"}, None)
    assert "4. Ng5 $4" in out and "3... Nf6 $2" in out and "2... Nc6 $6" in out and "2. Nf3 $3" in out and "1... e5 $1" in out


def test_the_file_name():
    assert P.filename(_read(SPAR).headers) == "me vs Coach, 2026.12.02.pgn"
    assert P.filename({"White": "a/b", "Black": "c:d"}) == "ab vs cd.pgn"


def _store(db: Database, pgn: str, source: str) -> int:
    gid = db.save_game(played_at="2026-12-02T10:00:00", player_color="white", skill_level=0, result="*",
                       termination="unterminated", move_count=len(MOVES), pgn=pgn, final_fen=chess.STARTING_FEN,
                       source=source)
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    b = chess.Board()
    plies = []
    for i, mv in enumerate(MOVES):
        plies.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=mv, pv_uci=mv, score_before_cp=20, score_before_mate=None,
            score_after_cp=-20, score_after_mate=None, second_best_uci=None, second_best_cp=None, second_best_mate=None,
            classification="blunder" if i == 6 else "best", is_book=False, lines=[]))
        b.push_uci(mv)
    db.complete_analysis_run(run, {}, white_accuracy=None, black_accuracy=None, plies=plies)
    return gid


@pytest.mark.parametrize("pgn,source", [(FRIENDS, "friends"), (SPAR, "coach")], ids=["friends", "spar"])
def test_the_rpcs(tmp_path, pgn, source):
    db = Database(tmp_path / "s.db")
    gid = _store(db, pgn, source)
    srv = object.__new__(sidecar.Server)
    srv._db = db
    plain = srv.rpc_game_pgn(gid)
    assert plain["pgn"] == pgn.strip() + "\n" and plain["filename"].endswith(".pgn")
    lab = _read(srv.rpc_game_pgn(gid, labels=True)["pgn"])
    assert [n.nags for n in lab.mainline()][6] == {chess.pgn.NAG_BLUNDER}
    both = srv.rpc_game_pgn(gid, labels=True, explanations=True)["pgn"]
    assert [m.uci() for m in _read(both).mainline_moves()] == MOVES
    saved = srv.rpc_save_game_pgn(gid, str(tmp_path / "shared"), labels=True)
    assert saved["path"].endswith("shared.pgn")
    assert _read(open(saved["path"], encoding="utf-8").read()).headers["Black"] == _read(pgn).headers["Black"]
    # checker D, 5: the dialog's file as it is; no extension gets .pgn unless that file is there; a folder refused
    assert srv.rpc_save_game_pgn(gid, str(tmp_path / "out.txt"))["path"] == str(tmp_path / "out.txt")
    with pytest.raises(ValueError):
        srv.rpc_save_game_pgn(gid, str(tmp_path / "shared"))
    with pytest.raises(ValueError):
        srv.rpc_save_game_pgn(gid, str(tmp_path))
    with pytest.raises(ValueError):
        srv.rpc_save_game_pgn(gid, "")


def test_the_run_review_shows(tmp_path):
    """Checker D, 1: the labels of the run Review shows (its depth switch), not always the deepest."""
    db = Database(tmp_path / "s.db")
    gid = _store(db, SPAR, "coach")                                   # depth 14: ply 6 a blunder
    shallow = db.load_review_run(gid, None).id
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=18)
    b = chess.Board()
    plies = []
    for i, mv in enumerate(MOVES):
        plies.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=mv, pv_uci=mv, score_before_cp=20, score_before_mate=None,
            score_after_cp=-20, score_after_mate=None, second_best_uci=None, second_best_cp=None, second_best_mate=None,
            classification="mistake" if i == 6 else "best", is_book=False, lines=[]))
        b.push_uci(mv)
    db.complete_analysis_run(run, {}, white_accuracy=None, black_accuracy=None, plies=plies)
    srv = object.__new__(sidecar.Server)
    srv._db = db
    deep = _read(srv.rpc_game_pgn(gid, labels=True)["pgn"])
    shown = _read(srv.rpc_game_pgn(gid, labels=True, run_id=shallow)["pgn"])
    assert list(deep.mainline())[6].nags == {chess.pgn.NAG_MISTAKE}
    assert list(shown.mainline())[6].nags == {chess.pgn.NAG_BLUNDER}
