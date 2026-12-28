"""SHIP-3 B: the Report opens whatever the callout says was lost. SHIP-2 let the callout name a lost pawn ("7...bxa2 wins a pawn."), and the
Report's words for a dropped piece had no pawn: `KeyError: 'P'`, and the page stayed empty (four games of the 2,077 the owner had)."""

import chess
import pytest

from tests.test_game_report import LINE, _game, _report
from zugzwang.core import explain_loss as L
from zugzwang.core import game_report as R
from zugzwang.core.explain import stored_ply_row
from zugzwang.core.explain_text import UNKNOWN_SIDE

WORD = {"N": "knight", "B": "bishop", "R": "rook", "Q": "queen"}
FORMS = ("loses", "leaves", "not saved", "mate", "settled", "missed")


def _decided_at_ply_7():
    """3...d5 takes Black into a lost position without a swing of 20 points, and White answers 4.exd5."""
    rows = _game(LINE, [300] * 8 + [500] * 3)
    rows[7].classification = "mistake"
    return rows


@pytest.mark.parametrize("you", ["white", "black", None])
@pytest.mark.parametrize("priced", [False, True])
@pytest.mark.parametrize("letter", ["P", "N", "B", "R", "Q", None])
@pytest.mark.parametrize("form", FORMS)
def test_the_report_builds_for_every_form_and_letter(monkeypatch, form, letter, priced, you):
    """Each form `explain_loss.loss_of` can return, with each letter a lost piece can have, the pawn and none included."""
    def said(rows, ply, side, finals=None):
        if ply != 7:
            return None
        return L.Loss("Black loses something: 4.exd5.", form, reply="e4d5" if letter else None, square="d5", piece=letter, priced=priced)
    monkeypatch.setattr(R, "loss_of", said)
    monkeypatch.setattr(R, "rendered_pairs_stored_ply", lambda *a, **k: [])
    r = _report(_decided_at_ply_7(), player_color=you)
    assert r["decided"]["position"] == 8 and r["lines"]
    if letter in WORD and not priced:
        assert r["decided"]["byPiece"] and r["decided"]["piece"] == WORD[letter]
    else:
        assert not r["decided"]["byPiece"] and r["decided"]["piece"] is None


def test_the_forms_are_the_ones_the_code_returns():
    """A new form of `Loss` must join FORMS, so that the test above reads it."""
    import ast
    import inspect
    calls = [n for n in ast.walk(ast.parse(inspect.getsource(L))) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "Loss"]
    forms = {n.args[1].value for n in calls if isinstance(n.args[1], ast.Constant)}
    assert len(calls) > 10 and forms == set(FORMS)


def _line_game(start, ucis, evals, wrong, lines=None):
    """A game of *ucis* from *start*, its ply *wrong* labelled a mistake; *lines*: ply -> the stored line there, by default the game's own next moves."""
    b, names = chess.Board(start), []
    for u in ucis:
        names.append(b.san(chess.Move.from_uci(u)))
        b.push_uci(u)
    rows = _game(names, evals, start=start)
    rows[wrong].classification = "mistake"
    for i, row in enumerate(rows):
        row.pv_uci = (lines or {}).get(i) or (" ".join(ucis[i:]) if i != wrong else row.best_uci)
        row.best_uci = row.pv_uci.split()[0]
    return rows


# (start, moves, White's scores, the result, the line stored before the move that lost the pawn, the line stored after it): real positions
PAWNS = [
    ("r2qkb1r/pp3pp1/3p1n1p/2p1p3/2BPP3/N3Q2N/PP1P1P1P/R1B1K2b b Qkq - 0 11", "e5d4 e3f4 h1e4 d2d3", [-391, -289, -469, -471, -471], "0-1",
     "e3b3 d8e7 d2d3 d6d5 c4b5 e8d8 c1d2 g7g5 e1c1 h1f3 e4d5 f3d5", "h1e4 d2d3 e4c6 f4g3 d8d7 c1f4 g7g5 f4d2"),
    ("rn2kb1r/pp1b1pp1/3p1n1p/q7/2B1P3/2N2N2/PPP2PPP/R1BQ1RK1 w kq - 0 9", "f1e1 d6d5 e4d5 e8d8", [401, 333, 555, 557, 531], "1-0",
     "b8c6 c3d5 e8c8 c1d2 a5c5 d1e2 f6d5 c4d5 f8e7 d2e3", "e4d5 e8d8 f3e5 f8c5 e5f7 d8c8 c1f4 h8e8 f7d6 c5d6 f4d6 e8e1"),
    ("r2qkbnr/p1pb1ppp/2B5/8/4p3/8/PPPP1PPP/RNBQK2R w KQkq - 1 7", "c6a8 d8g5 a8e4 d7g4", [271, 286, 536, 518, 551], "1-0",
     "d8a8 d2d3 g8f6 b1c3 f8d6 c3e4 f6e4 d3e4 a8e4 d1e2 e4e2 e1e2", "a8e4 g8f6 d2d3 g5h4 d1f3 f6g4"),
]


@pytest.mark.parametrize("you", ["white", "black", None])
@pytest.mark.parametrize("case", PAWNS, ids=["12.Qxf4", "9...d5", "7...Qg5"])
def test_a_pawn_lost_into_a_lost_position(case, you):
    """The callout names the pawn; the Report says when the game was decided and names no piece for it, as before SHIP-2."""
    start, moves, evals, result, before, after = case
    wrong = 1
    rows = _line_game(start, moves.split(), evals, wrong, {1: before, 2: after})
    stored = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": [], "hard_only_move": None} for m in rows}
    said = L.loss_of(stored, wrong, you or UNKNOWN_SIDE)
    assert said is not None and said.piece == "P", said
    r = _report(rows, result=result, player_color=you)
    assert r["decided"]["position"] == wrong + 1
    assert not r["decided"]["byPiece"] and r["decided"]["piece"] is None
    assert any("no single move decided it" in line for line in r["lines"])


# a piece put where the rook on d1 takes it, for nothing
DROPS = {
    "Q": ("6k1/5ppp/8/4q3/8/8/5PPP/3R2K1 w - - 0 20", "h2h3 e5d4 d1d4 g7g6"),
    "R": ("6k1/5ppp/8/4r3/8/8/5PPP/1N1R2K1 w - - 0 20", "h2h3 e5d5 d1d5 g7g6"),
    "B": ("6k1/5ppp/8/4b3/8/8/5PPP/1N1R2K1 w - - 0 20", "h2h3 e5d4 d1d4 g7g6"),
    "N": ("6k1/5ppp/4n3/8/8/8/5PPP/1N1R2K1 w - - 0 20", "h2h3 e6d4 d1d4 g7g6"),
}


@pytest.mark.parametrize("you", ["white", "black", None])
@pytest.mark.parametrize("letter", sorted(DROPS))
def test_a_piece_lost_into_a_lost_position(letter, you):
    """The same for each piece, on a board: the Report builds and names it."""
    start, moves = DROPS[letter]
    r = _report(_line_game(start, moves.split(), [300, 300, 500, 500, 500], 1), player_color=you)
    assert r["decided"]["byPiece"] and r["decided"]["piece"] == WORD[letter], r["decided"]


# ── the checker's three (review/scratch/ship3/check-B.md) ──

FORKED = "r1b2rk1/2b2ppp/ppq5/8/8/P4N2/2PP1PPP/R1BQK2R w KQ - 0 16"


@pytest.mark.parametrize("you", ["white", "black", None])
def test_the_move_after_the_one_that_lost_the_piece_does_not_decide_it(you):
    """16.Ng5's callout already says the rook falls next, so 17.d3, on which it is taken, did not drop it (GR2-2's previous-move rule)."""
    rows = _line_game(FORKED, "f3g5 c6g2 d2d3 g2h1 e1e2 h1g2".split(), [-100, -300, -300, -500, -500, -500, -500], 0,
                      {0: "e1g1 c8b7 d2d4 b6b5 c1d2 a6a5 f1e1 c6d6 e1e5", 1: "c6g2 d2d4 g2h1 e1d2 c7f4 d2c3 h1c6 c3b2 c6b5 b2c3 b5g5 c1f4 g5f4", 2: "d1f3 g2f3 g5f3 c8b7 f3d4 f8e8", 3: "g2h1 e1e2 h1g2 e2e1 h7h6 g5f3"})
    rows[2].classification = "mistake"
    stored = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": [], "hard_only_move": None} for m in rows}
    said = L.loss_of(stored, 0, you or UNKNOWN_SIDE)
    assert said is not None and said.piece == "P" and "rook falls next" in said.text, said
    r = _report(rows, result="0-1", player_color=you)
    assert r["decided"]["position"] == 3
    assert r["decided"]["byPly"] is None and any("no single move decided it" in line for line in r["lines"])


@pytest.mark.parametrize("fen, line, best, side, words", [
    ("r1bqkbnr/ppp2ppp/2np4/3Pp3/4P3/5N2/PPP2PPP/RNBQKB1R b KQkq - 0 4", "c6d4 f3d4 e5d4 d1d4", "c6e7 c2c4 g7g6 b1c3", "black", "wins a pawn"),
])
def test_a_piece_paid_for_is_not_dropped(fen, line, best, side, words):
    """"5.Nxd4 wins a pawn": the knight taken is given back, so the loss is priced and the Report names no dropped knight."""
    rows = _line_game(fen, line.split(), [250, 500, 500, 500, 500], 0, {0: best, 1: " ".join(line.split()[1:] + ["d8f6", "d4f6", "g8f6", "f2f3"])})
    stored = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": [], "hard_only_move": None} for m in rows}
    said = L.loss_of(stored, 0, side)
    assert said is not None and words in said.text and said.priced, said
    r = _report(rows, player_color=side)
    assert r["decided"]["position"] == 1 and r["decided"]["piece"] is None and not r["decided"]["byPiece"]
