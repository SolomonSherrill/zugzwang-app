"""COST-5 B (EXPLANATIONS.md "COST-5", X4-X9): what his move allowed that was not possible before it. Constructed positions; the searches are canned (no engine)."""
from __future__ import annotations

import chess

from zugzwang.core.cost import allowed as A


def item(fen: str, move: str, after: str, best: str, cp: int = -300, mate: int | None = None, drop: float = 3.0, **kw) -> dict:
    """An item from SAN: his move, the line after it (the opponent first), the stored best move."""
    b = chess.Board(fen)
    u = b.parse_san(move)
    bm = b.parse_san(best)
    b.push(u)
    ucis = []
    for s in after.split():
        m = b.parse_san(s)
        ucis.append(m.uci())
        b.push(m)
    return {"fen": fen, "uci": u.uci(), "best": bm.uci(), "after": ucis, "score_after": [None if mate else cp, mate], "drop": drop,
            "reply": None, "reply_label": None, "reply_best": ucis[0] if ucis else None, **kw}


class Canned:
    """search(board, move): what the test says for (whose board, r or the best move); the board after his move, passed, after the best."""

    def __init__(self, it: dict, after: int, passed, best=None, pv=()):
        b0 = chess.Board(it["fen"])
        b1 = b0.copy()
        b1.push(chess.Move.from_uci(it["uci"]))
        bb = b0.copy()
        bb.push(chess.Move.from_uci(it["best"]))
        self.by = {b1.board_fen(): (after, it["after"]), b0.board_fen(): (passed, pv), bb.board_fen(): (best, pv)}

    def __call__(self, board: chess.Board, move: chess.Move | None = None) -> dict:
        # any other board is COST-6's test of the cause (the change undone): nothing wins there
        cp, pv = self.by.get(board.board_fen(), (0, ()))
        cp = 0 if cp is None else cp
        line = [move.uci()] + [p for p in pv[1:]] if move else list(pv) or [next(iter(board.legal_moves)).uci()]
        return {"cp": cp, "mate": None, "pv": line}


#: the queen on c3 guards d3; from b4 it no longer does, and ...Nd3 forks it with the rook on e1
GUARD = "6k1/5ppp/1p6/2n5/8/2Q5/5PPP/4R1K1 w - - 0 1"


def guard_item(**kw) -> dict:
    return item(GUARD, "Qb4", "Nd3 Qb3 Nxe1", "Qd4", cp=-400, **kw)


def test_a_guard_given_up_and_the_fork_on_the_forking_move():
    """The fork is named on ...Nd3, the move that makes it, and the change on his own move."""
    it = guard_item()
    got = A.judge(it, Canned(it, 400, -300, -300))
    assert got["sentence"] == "1. Qb4 stops guarding d3, which allows 1... Nd3, forking your queen and your rook."
    assert got["verdict"] == "allowed" and got["change"]["kind"] == "defender" and got["tactic"]["i"] == 0


def test_the_same_punishment_with_the_turn_passed_is_silent():
    """X5: the reply scores as well with his move not made: his move did not allow it."""
    it = guard_item()
    got = A.judge(it, Canned(it, 400, 390, -300))
    assert "sentence" not in got and got["silent"] == "already there"


def test_the_same_punishment_after_the_best_move_is_silent():
    it = guard_item()
    got = A.judge(it, Canned(it, 400, -300, 395))
    assert got["silent"] == "also after the best move"


def test_the_margin_is_the_one_half_a_chose():
    assert (A.MARGIN, A.BEST_TOO, A.LATER, A.FAR) == (0.10, False, False, False)


def test_a_piece_put_where_it_is_taken():
    it = item("3qk3/pp3ppp/4p3/8/8/2N5/PPP2PPP/4K3 w - - 0 1", "Nd5", "Qxd5 a3 Kf8", "a3", cp=-900)
    got = A.judge(it, Canned(it, 900, 500, 500))
    assert got["sentence"] == "1. Nd5 puts your knight where 1... Qxd5 wins it."
    assert got["marks"]["red"] == ["d5"]                        # SHIP-2 D: the piece it wins is marked


def test_an_even_trade_is_not_a_loss():
    """Half A's items 13, 30, 33: he takes a knight, they take back: nothing is said."""
    it = item("3qk3/pp1n1ppp/8/1B6/8/8/PPP2PPP/4K3 w - - 0 1", "Bxd7+", "Qxd7 a3 Qd4", "a4", cp=-300)
    assert "sentence" not in A.judge(it, Canned(it, 300, 0, 0))


def test_the_adjacent_ply_check():
    """X9: a reply played and labelled an error, or not the stored best one, says nothing."""
    it = guard_item()
    search = Canned(it, 400, -300, -300)
    for bad in ({"reply": it["after"][0], "reply_label": "mistake"}, {"reply_best": "g7g6"}):
        assert A.judge({**it, **bad}, search)["silent"] == "the adjacent-ply check"


def test_in_check_before_his_move_is_untestable():
    """X4: no turn can be passed out of check, so the verdict is never "allowed"."""
    tr = {"after": {"r": {"cp": 400, "mate": None}}, "pass": None, "best": None}
    assert A.verdict(tr, {"kind": "fork", "i": 0}, None, 3) == "untestable"


def test_the_words_that_do_not_add_up_are_not_said():
    """Half A, round A2: bishop takes a bishop and is retaken: "wins it for a bishop" is an even trade."""
    it = item("3qk3/pp3ppp/3b4/8/5B2/8/PPP2PPP/4K3 w - - 0 1", "Bxd6", "Qxd6 a3 Qh2 a4 Qg1+", "Be3", cp=-900)
    assert "sentence" not in A.judge(it, Canned(it, 900, 0, 0))


def test_the_guard_a_king_gave_up_is_not_named_where_its_new_square_is_the_cause():
    """"24... Kh8 takes a guard away from your pawn on f7" stays unsaid (D): the king walked onto the square the knight checks, which is the cause."""
    it = item("5r2/5pkp/3q2p1/4N3/5Q2/8/5PPP/6K1 b - - 0 24", "Kh8", "Nxf7+ Rxf7 Qxd6", "h6", cp=-700)
    got = A.judge(it, Canned(it, 700, 0, 0))
    assert "guard" not in got["sentence"]
    assert got["sentence"] == "24... Kh8 puts your king on h8, which allows 25. Nxf7+, forking your king and your queen."
