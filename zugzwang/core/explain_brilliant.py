"""SHIP-2 F (owner, 2026-12-27; EXPLANATIONS.md "SHIP-2", S11): the sentence of a brilliant by the rules M and X, from the stored rows alone, no engine.

- **M** (`labelling.mate_threat`), another piece left hanging to threaten mate: "Leaves your bishop on b7 hanging: if 26.Rxb7, Rg1 is mate." where taking it
  is mated at once; "Leaves your queen on e7 hanging and threatens Qxe1 mate." where taking it fails by the stored depth-22 answer. It is the card's
  sentence whatever else would speak: the piece and the mate are why the move is brilliant.
- **X** (`labelling.exchange_for_attack`), where the card is silent: the sentence a sacrifice has already, "This gives up the rook on h5 — gxh5 takes it, and
  that is the point.", only where the stored reply does take it there. Every other brilliant keeps its card.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import chess

from . import labelling as L

#: The undo: False, and a brilliant's card is what it was
WHY = True
_NAME = {chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen"}


@dataclass(frozen=True)
class Why:
    text: str
    kind: str                        # "M" or "X"
    square: str                      # the piece left hanging, or given up
    piece: str                       # its letter ("B")
    capture: str                     # the opponent's capture (UCI), on the board after the move
    mate: str | None = None          # M: the mating move (UCI)
    line: tuple[str, ...] = ()       # M, where taking it is mated at once: the capture and the mate


def _who(board: chess.Board, player_color: str | None) -> tuple[str, str]:
    from .explain_text import voice_for
    v = voice_for(board.fen(), player_color)
    return ("Leaves your", "This") if v.subject == "This" else (f"{v.subject} leaves the", v.subject)


def _left(ma, board: chess.Board, move: chess.Move, player_color: str | None) -> Why | None:
    from .explain_text import _numbered_line
    if not L.quiet_threat(board, move) or not L.threatens_mate(board, move):
        return None
    passed, mates = L.threatened_mates(board, move)
    if not mates or any(L.obvious_mate(passed, m) for m in mates):
        return None
    after = board.copy(stack=False)
    after.push(move)
    lead = _who(board, player_color)[0]
    found: list[tuple[bool, int, Why]] = []
    for cap in L.left_hanging(board, move):
        piece = after.piece_at(cap.to_square)
        if piece is None:
            continue
        taken = after.copy(stack=False)
        taken.push(cap)
        if taken.is_checkmate():
            continue
        word, sq = _NAME[piece.piece_type], chess.square_name(cap.to_square)
        head = f"{lead} {word} on {sq} hanging"
        now = list(L._mates_in_one(taken))
        facts = dict(kind="M", square=sq, piece=chess.piece_symbol(piece.piece_type).upper(), capture=cap.uci())
        if now:
            mate = next((m for m in mates if m in now), now[0])
            text = f"{head}: if {_numbered_line(after.fen(), [cap.uci()]).rstrip('+')}, {taken.san(mate).rstrip('#')} is mate."
            found.append((True, piece.piece_type, Why(text, mate=mate.uci(), line=(cap.uci(), mate.uci()), **facts)))
        elif L.eval_holds(ma, L.stored_search(ma, taken.fen())):
            text = f"{head} and threatens {passed.san(mates[0]).rstrip('#')} mate."
            found.append((False, piece.piece_type, Why(text, mate=mates[0].uci(), **facts)))
    # the capture that is mated at once first (it needs no engine to be seen), then the dearer piece
    return max(found, key=lambda x: x[:2])[2] if found else None


def _given_up(board: chess.Board, move: chess.Move, reply: Sequence[str], player_color: str | None) -> Why | None:
    from .explain_text import CLAUSE_SACRIFICE
    after = board.copy(stack=False)
    after.push(move)
    if not reply or L.net_on_landing(board, move) >= 0 or not L.offers_a_piece(board, move):
        return None
    cap = chess.Move.from_uci(reply[0])
    if cap not in after.legal_moves or cap.to_square != move.to_square:
        return None
    piece = after.piece_type_at(move.to_square)
    sq = chess.square_name(move.to_square)
    return Why(f"{_who(board, player_color)[1]} gives up the {_NAME[piece]} on {sq} — {after.san(cap).rstrip('+#')} takes it{CLAUSE_SACRIFICE}.",
               "X", sq, chess.piece_symbol(piece).upper(), cap.uci())


def by_x(ma, board: chess.Board, move: chess.Move) -> bool:
    """The brilliant is one by X: the exchange given up for an attack, not a sacrifice the older rules prove on the landing square."""
    line = L.nearly_best_line(ma)
    return (line is not None and L.failure_shape(board, move) == "exchange" and L.exchange_for_attack(ma, line) is not None
            and not L.offer_fails(ma, board, move, line))


def why(ma, reply: Sequence[str], player_color: str | None) -> Why | None:
    """What makes the brilliant move of the row *ma* one, or None (not a brilliant, or not by these rules). *reply*: the stored line after the move."""
    if not WHY or ma.classification != "brilliant" or not ma.played_uci:
        return None
    board = chess.Board(ma.fen_before)
    move = chess.Move.from_uci(ma.played_uci)
    if move not in board.legal_moves:
        return None
    if L.net_on_landing(board, move) < 0 and L.offers_a_piece(board, move) and not L.immune_behind_a_pin(board, move):   # as `brilliant_path` parts them
        return _given_up(board, move, reply, player_color) if by_x(ma, board, move) else None
    return _left(ma, board, move, player_color)


def of(by_ply: dict, ply: int, final_lines, player_color: str | None) -> Why | None:
    """`why` for the move at *ply* of a stored run (ply -> MoveAnalysis): its reply line is ply N+1's stored best, or the run's final line."""
    ma, nxt = by_ply.get(ply), by_ply.get(ply + 1)
    if ma is None or ma.classification != "brilliant":
        return None
    reply = (nxt.pv_uci or "").split() if nxt is not None else list(final_lines[0].get("uci") or []) if final_lines else []
    return why(ma, reply, player_color)
