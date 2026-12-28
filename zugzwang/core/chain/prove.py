"""CHAIN-1 H4, H5: is the piece really lost, and is it his move that lost it? The searches are the caller's.

*many*(board, n) -> the n best moves at DEPTH, [{"cp", "mate", "pv"}] (the side to move's view); *test*(board, move=None) -> COST-5's depth-14 search.
"""
from __future__ import annotations

from typing import Callable

import chess

from zugzwang.core.chain import board as BD
from zugzwang.core.cost import events as CE
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.why_now import sentence as SE
from zugzwang.core.why_now import verdict as V

Many = Callable[[chess.Board, int], list]
#: fixed in A, before any result
DEPTH, ANSWERS = 16, 3
#: a search's cap, as the tools had it
SECONDS = 30.0
#: H5's margin in win probability (H7: chosen on half A, 2026-12-27, of 0.05 and 0.10)
MARGIN = 0.05
#: a piece won is read as kept over this many half-moves of the search's line, its last exchange played out: a longer line's tail is cut where the search stopped, often in
#: the middle of a trade (half A's 15...Qxa1, a rook up for eighteen half-moves and "lost" at the twenty-third)
HOLD = 12
#: a capture of the piece named stands for the best move where it scores within this of it
NEAR_BEST = 0.05


def settled(b: chess.Board, ucis: list[str], x: bool) -> int:
    """x's balance at the end of the line, the exchange on its last capture's square played out."""
    return EV1.balance(EV1.settled(EV1.make_line(b.fen(), ucis, x)), x)


class Proof:
    def __init__(self, x: bool, base: int, many: Many) -> None:
        self.x, self.base, self.many = x, base, many
        self.fell: set[int] = set()
        self.branches: list[list[str]] = []
        self.why: str | None = None

    def held(self, b: chess.Board, ucis: list[str], need: int) -> bool:
        """The piece taken with the first move of the line: x is up *need* (`board.need`) when the exchange there is over and at the line's end."""
        return min(settled(b, ucis[:1], self.x), settled(b, ucis[:HOLD], self.x)) - self.base >= need

    def kept(self, b: chess.Board, need: int) -> bool:
        """The piece is taken already (the other side to move): so it stays, after each of the best answers."""
        if b.is_game_over():
            return b.is_checkmate()
        for a in self.many(b, ANSWERS):
            if a["mate"] is not None and a["mate"] < 0:
                continue
            if settled(b, a["pv"][:HOLD], self.x) - self.base < need:
                self.why = f"it comes back after {b.san(chess.Move.from_uci(a['pv'][0]))}"
                return False
        return True

    def falls(self, b: chess.Board, targets: dict[int, int], left: int, path: tuple = ()) -> bool:
        """The other side to move: after each of its best answers x takes one of *targets* (unit: its square) within *left* moves."""
        if b.is_game_over():
            return b.is_checkmate()
        for a in self.many(b, ANSWERS):
            d = chess.Move.from_uci(a["pv"][0])
            c = b.copy(stack=False)
            c.push(d)
            now = {u: (d.to_square if s == d.from_square else s) for u, s in targets.items()}
            if not self.takes(c, now, left, (*path, d.uci())):
                self.why = self.why or f"{b.san(d)} saves it"
                return False
        return True

    def takes(self, c: chess.Board, targets: dict[int, int], left: int, path: tuple) -> bool:
        if c.is_game_over():
            return False
        best = self.many(c, 1)[0]
        if best["mate"] is not None and best["mate"] > 0:
            self.branches.append([*path, "mate"])
            return True
        at = {s: u for u, s in targets.items() if c.piece_at(s) is not None and c.color_at(s) != self.x}
        m = chess.Move.from_uci(best["pv"][0])
        if m.to_square in at:
            u = at[m.to_square]
            if self.held(c, best["pv"], BD.need(c.piece_type_at(m.to_square))):
                self.fell.add(u)
                self.branches.append([*path, m.uci()])
                return True
            return False
        for s, u in sorted(at.items(), key=lambda q: -BD.worth(c.piece_type_at(q[0]))):
            caps = [k for k in c.legal_moves if k.to_square == s]
            if not caps or SE.exchange(c, s, self.x) <= 0:
                continue
            k = min(caps, key=lambda k: BD.worth(c.piece_type_at(k.from_square)) or 100)
            n = c.copy(stack=False)
            n.push(k)
            if n.is_game_over():
                continue
            r = self.many(n, 1)[0]
            if 1 - V.wp(r) >= V.wp(best) - NEAR_BEST and self.held(c, [k.uci(), *r["pv"]], BD.need(c.piece_type_at(s))):
                self.fell.add(u)
                self.branches.append([*path, k.uci()])
                return True
        if left > 1:
            n = c.copy(stack=False)
            n.push(m)
            if n.is_check() or c.is_capture(m) or CE.threat(n):
                if self.falls(n, targets, left - 1, (*path, m.uci())):
                    return True
        # "the piece named or as much": an answer that loses more at once is no defence (32.Qd1 Qxd1 where a knight is forked)
        if at and min(settled(c, best["pv"][:1], self.x), settled(c, best["pv"][:HOLD], self.x)) - self.base >= max(BD.worth(c.piece_type_at(s)) for s in at) + 2:
            self.branches.append([*path, m.uci(), "more"])
            return True
        return False


def wins_there(b: chess.Board, r: chess.Move, pv: list[str], x: bool, piece: int, upto: int) -> bool:
    """r wins the same kind of piece on this board too, within as many moves."""
    ln = EV1.make_line(b.fen(), pv if pv and pv[0] == r.uci() else [r.uci()], x)
    base = EV1.balance(b, x)
    for j in range(0, min(len(ln.moves), upto + 1), 2):
        if ln.boards[j].is_capture(ln.moves[j]) and ln.boards[j].piece_type_at(ln.moves[j].to_square) == piece:
            ends = max(EV1.balance(EV1.settled(ln), x), settled(b, [m.uci() for m in ln.moves[:HOLD]], x))   # (either reading: HOLD)
            return min(settled(ln.boards[j], [ln.moves[j].uci()], x), ends) - base >= BD.need(piece)
    return False


def his_doing(fen: str, uci: str, best: str | None, r: chess.Move, piece: int, upto: int, test, margin: float | None = None, itself: bool = False) -> str | None:
    """H5 for a move that lost the piece: None, or why it is not his move's doing. *itself*: the piece lost is the one he moved, to the square where it is
    lost: had he passed it would stand elsewhere and another thing would fall (6.Bc4 d5; passed, 7...cxb5), so only the best move is asked."""
    mg = MARGIN if margin is None else margin
    b1 = chess.Board(fen)
    x = not b1.turn
    b1.push_uci(uci)
    now = V.wp(test(b1, r))
    pb = None if itself else V.null_board(fen)
    if pb is None and not itself:
        return "he was in check"
    for b, why in [*([(pb, "there before his move")] if pb is not None else []), (None, "there after the best move too")]:
        if b is None:
            if not best or best == uci:
                continue
            b = chess.Board(fen)
            b.push_uci(best)
        if b.is_game_over() or r not in b.legal_moves or b.piece_at(r.from_square) != b1.piece_at(r.from_square):
            continue
        s = test(b, r)
        if V.wp(s) >= now - mg or wins_there(b, r, s["pv"], x, piece, upto):
            return why
    return None


def step_was_there(fen: str, m: chess.Move, pieces: list, upto: int, test) -> bool:
    """A chain he allowed: had he passed, the step that ends it wins one of its pieces at once, with no first move needed (round 2's 20...c6 and 27...Nf3+)."""
    pb = V.null_board(fen)
    b1 = chess.Board(fen)
    if pb is None or m not in pb.legal_moves or pb.piece_at(m.from_square) is None:
        return False
    x = not b1.turn
    s = test(pb, m)
    return any(wins_there(pb, m, s["pv"], x, p, max(2, upto)) for p in {q for q in pieces if q != chess.KING})
