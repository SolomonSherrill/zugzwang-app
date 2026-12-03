"""EVAL-0's shared helpers: paths, keys, halves, labels (EVAL.md "The analysis plan")."""
from __future__ import annotations

import hashlib
import math
import os
from pathlib import Path

import chess

from zugzwang.core.classification import win_prob, _WP_K

ROOT = Path(__file__).resolve().parents[2]
MAIN = Path(os.environ.get("EVAL0_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "eval0"
SCRATCH = ROOT / "review" / "scratch" / "eval0"
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
SEED = 20261202
PAWN_UNIT = 100 * _WP_K          # a logit of this size is one pawn at the formula's slope


def sha(s: str) -> bytes:
    return hashlib.sha1(s.encode()).digest()


def half_of_game(game_id: str) -> int:
    return sha("eval0:" + game_id)[0] & 1


def pawn_key(board: chess.Board) -> str:
    """Both colours' pawns' placement (the database's group: positions of one analysed line mostly share it)."""
    return "%x:%x" % (int(board.pieces_mask(chess.PAWN, chess.WHITE)), int(board.pieces_mask(chess.PAWN, chess.BLACK)))


def half_of_pawns(board: chess.Board) -> int:
    return sha("eval0:" + pawn_key(board))[0] & 1


def wp_white(cp: int | None, mate: int | None) -> float:
    """WP from White's view, the app's formula, given cp or mate from White's view."""
    return win_prob(cp, mate)


def logit(p: float, eps: float = 1e-6) -> float:
    p = min(1 - eps, max(eps, p))
    return math.log(p / (1 - p))


def position_key(board: chess.Board) -> str:
    """Placement, side to move, castling, en passant (legal only): the overlap test's key."""
    return board.epd()
