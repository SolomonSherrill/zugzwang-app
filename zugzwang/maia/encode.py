# Maia-3's board and history encoding (maia3/dataset.py tokenize_board, get_historical_tokens; maia3/utils.py) in numpy.
# Ported from Maia-3 (https://github.com/CSSLab/maia3, commit 1e13597c42d4858b7cfd7cfdae01e297263364b2), licensed under the
# GNU Affero General Public License version 3 (AGPL-3.0; its text: zugzwang/maia/LICENSE-AGPL-3.0). This file is distributed
# under the same licence, combined with Zugzwang's GPL-3.0-or-later code as GPLv3 and AGPLv3 section 13 allow. Its
# corresponding source is this file, in Zugzwang's public repository (https://github.com/SolomonSherrill/zugzwang-app).
"""Maia-3's input for a position, without PyTorch (MAIA-1B D; MAIA.md).

Each position becomes 64 squares x 12 planes (white's pawn..king, then black's), seen from the side to move: a position
with black to move is mirrored (`chess.Board.mirror`: ranks flipped, colours swapped) first. A position's input is its
own planes and those of up to seven positions before it, oldest first, 8 x 12 = 96 columns, padded at the front with the
earliest position the game has when it has fewer than eight (Maia's UCI engine with its history on). Maia's moves are
indexed from the side to move's view too: from-square x 64 + to-square for 4,096 from-to pairs, then 256 promotions from
the seventh rank (from-file x 8 + to-file) x 4 + piece (q, r, b, n); a move by black is mirrored before indexing.
"""
from __future__ import annotations

from typing import Iterable

import chess
import numpy as np

HISTORY = 8
PROMO = "qrbn"


def _all_moves() -> list[str]:
    out = [chess.square_name(a) + chess.square_name(b) for a in chess.SQUARES for b in chess.SQUARES]
    out += [f"{ff}7{ft}8{p}" for ff in "abcdefgh" for ft in "abcdefgh" for p in PROMO]
    return out


#: Maia's 4,352 moves in its order (maia3/utils.py get_all_possible_moves)
ALL_MOVES: list[str] = _all_moves()


def planes(board: chess.Board) -> np.ndarray:
    """One position's 64 x 12 planes (uint8), from its side to move's view."""
    b = board.mirror() if board.turn == chess.BLACK else board
    out = np.zeros((64, 12), dtype=np.uint8)
    for sq, piece in b.piece_map().items():
        out[sq, piece.piece_type - 1 + (6 if piece.color == chess.BLACK else 0)] = 1
    return out


def stack(history: list[np.ndarray]) -> np.ndarray:
    """The input (64 x 96, float32) of the last position in *history* (its planes, oldest first; at least one)."""
    h = history[-HISTORY:]
    h = [h[0]] * (HISTORY - len(h)) + h
    return np.concatenate(h, axis=1).astype(np.float32)


def move_index(board: chess.Board, move: chess.Move) -> int:
    u = move.uci()
    if board.turn == chess.BLACK:
        u = u[0] + str(9 - int(u[1])) + u[2] + str(9 - int(u[3])) + u[4:]
    sq_from, sq_to = chess.parse_square(u[:2]), chess.parse_square(u[2:4])
    if len(u) == 5:
        return 4096 + (chess.square_file(sq_from) * 8 + chess.square_file(sq_to)) * 4 + PROMO.index(u[4])
    return sq_from * 64 + sq_to


def legal(board: chess.Board) -> tuple[list[chess.Move], np.ndarray]:
    """The legal moves and their indices in Maia's order."""
    moves = list(board.legal_moves)
    return moves, np.array([move_index(board, m) for m in moves], dtype=np.int64)


def game_positions(start_fen: str | None, moves: Iterable[str]) -> list[chess.Board]:
    """Every position of a game (index i = before move i), from *start_fen* (the standard start when None)."""
    b = chess.Board(start_fen) if start_fen else chess.Board()
    out = [b.copy(stack=False)]
    for u in moves:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            raise ValueError(f"illegal move {u} in {b.fen()}")
        b.push(m)
        out.append(b.copy(stack=False))
    return out
