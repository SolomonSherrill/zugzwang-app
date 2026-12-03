"""EVAL-0 D: the candidate missing concepts (EVAL.md "D" 1), each a board function; none is in the 39.

Each returns a number from White's point of view where it has a side (White's value minus Black's), else a count.
"""
from __future__ import annotations

import chess

from zugzwang.core import themes
from tools.eval0 import concepts as K
from zugzwang.positional import features as F

W, B = chess.WHITE, chess.BLACK
PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def _dist(a: int, b: int) -> int:
    return chess.square_distance(a, b)


def _promo(sq: int, c: bool) -> int:
    return chess.square(chess.square_file(sq), 7 if c == W else 0)


def opposite_bishops(b: chess.Board) -> float:
    wb, bb = b.pieces(chess.BISHOP, W), b.pieces(chess.BISHOP, B)
    if len(wb) != 1 or len(bb) != 1:
        return 0.0
    light = chess.BB_LIGHT_SQUARES
    return 1.0 if bool(chess.BB_SQUARES[next(iter(wb))] & light) != bool(chess.BB_SQUARES[next(iter(bb))] & light) else 0.0


def _unstoppable(b: chess.Board, c: bool) -> int:
    """Passed pawns of c with a clear path whose promotion square the enemy king cannot reach in time (the rule of the
    square), counted only when the enemy has no knight, bishop, rook or queen."""
    if any(b.pieces(pt, not c) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)):
        return 0
    k = b.king(not c)
    if k is None:
        return 0
    n = 0
    for p in F.passed(b, c):
        pr = _promo(p, c)
        steps = abs(chess.square_rank(pr) - chess.square_rank(p))
        if F.rel_rank(p, c) == 1:
            steps -= 1                                  # the double step
        path = chess.SquareSet(chess.between(p, pr)) | chess.SquareSet(chess.BB_SQUARES[pr])
        if any(b.piece_at(s) for s in path):
            continue
        tempo = 0 if b.turn == c else 1
        if _dist(k, pr) - tempo > steps:
            n += 1
    return n


def unstoppable_passer(b: chess.Board) -> float:
    return float(_unstoppable(b, W) - _unstoppable(b, B))


def pinned(b: chess.Board) -> float:
    def n(c):
        k = b.king(c)
        return sum(1 for s in chess.scan_forward(b.occupied_co[c]) if s != k and b.is_pinned(c, s))
    return float(n(W) - n(B))


def trapped(b: chess.Board) -> float:
    """Trapped pieces (themes._trapped, written for the side to move's piece): each side's counted on the board with
    that side to move (the turn passed, as a null move does), so an attacked piece that can still escape is not counted."""
    def n(c):
        t = b.copy(stack=False)
        if t.turn != c:
            t.turn = c
            t.ep_square = None
        if not t.is_valid():
            return 0
        out = 0
        for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            for s in t.pieces(pt, c):
                try:
                    out += bool(themes._trapped(t, s))
                except Exception:
                    pass
        return out
    return float(n(W) - n(B))


def safe_checks(b: chess.Board) -> float:
    """The side to move's checking moves to a square the enemy does not attack (White's view: negative when Black moves)."""
    n = 0
    for m in b.legal_moves:
        if b.gives_check(m) and not b.is_attacked_by(not b.turn, m.to_square):
            n += 1
    return float(n if b.turn == W else -n)


def king_passer_race(b: chess.Board) -> float:
    """In the endgame (the board phase, as the study's phase groups use it): over each side's passed pawns, the enemy
    king's distance to the promotion square minus its own king's. 0 outside the endgame."""
    if K.board_phase(b) != "endgame":
        return 0.0

    def s(c):
        k, ek = b.king(c), b.king(not c)
        if k is None or ek is None:
            return 0
        return sum(_dist(ek, _promo(p, c)) - _dist(k, _promo(p, c)) for p in F.passed(b, c))
    return float(s(W) - s(B))


def drawish(b: chess.Board) -> float:
    """1 for insufficient material, or bishops of opposite colours with nothing else but pawns and at most two pawns'
    difference, or a lone bishop and rook pawns on one file whose promotion square is not the bishop's colour."""
    if b.is_insufficient_material():
        return 1.0
    others = [pt for pt in (chess.KNIGHT, chess.ROOK, chess.QUEEN) if b.pieces(pt, W) or b.pieces(pt, B)]
    if not others and opposite_bishops(b) and abs(len(b.pieces(chess.PAWN, W)) - len(b.pieces(chess.PAWN, B))) <= 2:
        return 1.0
    for c in (W, B):
        if others or b.pieces(chess.PAWN, not c) or b.pieces(chess.BISHOP, not c) or len(b.pieces(chess.BISHOP, c)) != 1:
            continue
        pw = b.pieces(chess.PAWN, c)
        files = {chess.square_file(p) for p in pw}
        if pw and files in ({0}, {7}):
            f = files.pop()
            pr = chess.square(f, 7 if c == W else 0)
            bsq = next(iter(b.pieces(chess.BISHOP, c)))
            if bool(chess.BB_SQUARES[pr] & chess.BB_LIGHT_SQUARES) != bool(chess.BB_SQUARES[bsq] & chess.BB_LIGHT_SQUARES):
                return 1.0
    return 0.0


def rammed(b: chess.Board) -> float:
    """White pawns with a black pawn directly in front."""
    bp = b.pieces_mask(chess.PAWN, B)
    return float(sum(1 for p in b.pieces(chess.PAWN, W) if p + 8 < 64 and chess.BB_SQUARES[p + 8] & bp))


def wing_majority(b: chess.Board) -> float:
    """Wings (files a-c, f-h) where a side has more pawns than the other: White's count minus Black's."""
    def cnt(c, files):
        return sum(1 for p in b.pieces(chess.PAWN, c) if chess.square_file(p) in files)
    out = 0
    for files in ((0, 1, 2), (5, 6, 7)):
        w, k = cnt(W, files), cnt(B, files)
        out += (w > k) - (k > w)
    return float(out)


def queen_vs_pieces(b: chess.Board) -> float:
    """+1 when White has a queen and Black none with the material within two pawns, -1 the other way round."""
    def mat(c):
        return sum(PIECE_VALUE[pt] * len(b.pieces(pt, c)) for pt in PIECE_VALUE)
    wq, bq = len(b.pieces(chess.QUEEN, W)), len(b.pieces(chess.QUEEN, B))
    if abs(mat(W) - mat(B)) > 2:
        return 0.0
    return 1.0 if wq and not bq else (-1.0 if bq and not wq else 0.0)


CANDIDATES = {
    "opposite_bishops": opposite_bishops, "unstoppable_passer": unstoppable_passer, "pinned": pinned, "trapped": trapped,
    "safe_checks": safe_checks, "king_passer_race": king_passer_race, "drawish": drawish, "rammed": rammed,
    "wing_majority": wing_majority, "queen_vs_pieces": queen_vs_pieces,
}


def values(b: chess.Board) -> list[float]:
    return [f(b) for f in CANDIDATES.values()]


def material_class(b: chess.Board) -> str:
    """equal, a piece for pawns, the exchange, queen against pieces, or other (by the pieces each side has)."""
    def cnt(c):
        return {pt: len(b.pieces(pt, c)) for pt in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)}
    w, k = cnt(W), cnt(B)
    minors = (w[chess.KNIGHT] + w[chess.BISHOP]) - (k[chess.KNIGHT] + k[chess.BISHOP])
    rooks, queens = w[chess.ROOK] - k[chess.ROOK], w[chess.QUEEN] - k[chess.QUEEN]
    if minors == rooks == queens == 0:
        return "equal pieces" if w[chess.PAWN] == k[chess.PAWN] else "pawns up or down"
    if queens and (minors or rooks) and queens * minors <= 0 and queens * rooks <= 0:
        return "queen against pieces"
    if rooks and minors and rooks * minors < 0 and abs(rooks) == 1 and abs(minors) == 1 and not queens:
        return "the exchange"
    if minors and not rooks and not queens:
        return "a piece for pawns" if minors * (w[chess.PAWN] - k[chess.PAWN]) < 0 else "a piece up"
    return "other"
