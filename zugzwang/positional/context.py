"""POS-1: the context the models stratify on (POSITIONAL.md "The analysis plan"), each a pure function. No engine.

material, the pawn-structure family, the opening family, Lichess's speed, the halves, the static exchange evaluation and
the board-only tactics proxies T1-T3.
"""
from __future__ import annotations

import hashlib

import chess

from zugzwang.positional.features import VALUES, isolated

MAT = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def half(key: str) -> int:
    """POSITIONAL.md "Halves": 0 = A (choose), 1 = B (judge)."""
    return hashlib.sha1(("pos1:" + key).encode()).digest()[0] & 1


def ply_offset(key: str) -> int:
    """The positions' offset: plies t >= 8 with t = s (mod 4), s = sha1(key)[1] mod 4."""
    return hashlib.sha1(("pos1:" + key).encode()).digest()[1] % 4


def material(board: chess.Board, colour: bool) -> int:
    return sum(v * chess.popcount(board.pieces_mask(pt, colour)) for pt, v in MAT.items())


def structure_family(board: chess.Board) -> str:
    """iqp / locked / open / half_open / mobile, in that order (POSITIONAL.md)."""
    for c in (chess.WHITE, chess.BLACK):
        if any(chess.square_file(s) == 3 for s in isolated(board, c)):
            return "iqp"
    wp, bp = board.pieces_mask(chess.PAWN, chess.WHITE), board.pieces_mask(chess.PAWN, chess.BLACK)
    for s in chess.scan_forward(wp & (chess.BB_FILE_D | chess.BB_FILE_E)):
        if s + 8 < 64 and chess.BB_SQUARES[s + 8] & bp:
            return "locked"
    de = chess.BB_FILE_D | chess.BB_FILE_E
    if not (wp | bp) & de:
        return "open"
    for fm in (chess.BB_FILE_D, chess.BB_FILE_E):
        if bool(wp & fm) != bool(bp & fm):
            return "half_open"
    return "mobile"


def opening_family(eco: str | None) -> str:
    return eco[:2] if eco and len(eco) >= 2 and eco[0] in "ABCDE" else "?"


def speed(tc: str) -> str:
    """Lichess's speed from base + 40 x increment (ultrabullet counted as bullet)."""
    try:
        base, inc = tc.split("+")
        est = int(base) + 40 * int(inc)
    except ValueError:
        return "?"
    if est < 180:
        return "bullet"
    if est < 480:
        return "blitz"
    if est < 1500:
        return "rapid"
    return "classical"


def see(board: chess.Board, move: chess.Move) -> int:
    """Static exchange evaluation of a capture, in pawns (1/3/3/5/9, the king 100): the swap list with the least
    valuable attacker each time, x-rays included through the occupancy (pins ignored)."""
    to = move.to_square
    if board.is_en_passant(move):
        captured = chess.PAWN
    else:
        captured = board.piece_type_at(to)
        if captured is None:
            return 0
    occ = board.occupied & ~chess.BB_SQUARES[move.from_square]
    if board.is_en_passant(move):
        occ &= ~chess.BB_SQUARES[to + (-8 if board.turn == chess.WHITE else 8)]
    gains = [VALUES[captured]]
    on_sq = board.piece_type_at(move.from_square)
    if move.promotion:
        gains[0] += VALUES[move.promotion] - 1
        on_sq = move.promotion
    side = not board.turn
    while True:
        att = board.attackers_mask(side, to, occ) & occ
        if not att:
            break
        best, best_v = None, 1000
        for a in chess.scan_forward(att):
            v = VALUES[board.piece_type_at(a)]
            if v < best_v:
                best, best_v = a, v
        gains.append(VALUES[on_sq] - gains[-1])
        on_sq = board.piece_type_at(best)
        occ &= ~chess.BB_SQUARES[best]
        side = not side
        if on_sq == chess.KING and board.attackers_mask(side, to, occ) & occ:
            gains.pop()          # the king may not recapture into an attack
            break
    while len(gains) > 1:
        g = gains.pop()
        gains[-1] = -max(-gains[-1], g)
    return gains[0]


def best_see(board: chess.Board) -> int:
    """The largest static exchange gain among the side to move's legal captures (0 with none)."""
    best = 0
    for m in board.generate_legal_captures():
        best = max(best, see(board, m))
    return best


def tactical_flags(board: chess.Board) -> dict[str, bool]:
    """The board-only tactics proxies on one position (POSITIONAL.md "Tactics"): T1 a capture gaining >= 2 by SEE;
    T2 T1 or in check; T3 T2 or a capture gaining >= 1."""
    s = best_see(board)
    chk = board.is_check()
    t1 = s >= 2
    t2 = t1 or chk
    return {"T1": t1, "T2": t2, "T3": t2 or s >= 1}
