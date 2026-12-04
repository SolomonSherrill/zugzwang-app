"""EVAL-0 B: the concepts (EVAL.md "B: the concepts").

39 concepts, each computed for each side, plus two globals (the side to move, the phase). POS-1's features
(`features.py` here, moved from the study by EFFECTS-3) and the theme helpers (`zugzwang.core.themes`) are imported read only where the plan names them.
Every function takes a board and a colour and returns (value, items): the items are the squares or files the value counts,
for the markers' check.
"""
from __future__ import annotations

from typing import Callable

import chess

from zugzwang.core import themes
from zugzwang.core.move_effects import features as F

W, B = chess.WHITE, chess.BLACK
MINORS_MAJORS = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
VALUES = F.VALUES
CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)

Result = tuple[int, list]


def _squares(mask: int) -> list[int]:
    return list(chess.scan_forward(mask))


# ---------------------------------------------------------------- material

def _material(pt: int) -> Callable[[chess.Board, bool], Result]:
    def f(board: chess.Board, c: bool) -> Result:
        sq = _squares(board.pieces_mask(pt, c))
        return len(sq), sq
    return f


# ---------------------------------------------------------------- pawn structure

def passed(board: chess.Board, c: bool) -> Result:
    sq = F.passed(board, c)
    return len(sq), sq


def passed_rank(board: chess.Board, c: bool) -> Result:
    """The sum over the side's passed pawns of (0-based relative rank - 1): a pawn on its 7th rank counts 5."""
    sq = F.passed(board, c)
    return sum(F.rel_rank(s, c) - 1 for s in sq), sq


def protected_passed(board: chess.Board, c: bool) -> Result:
    sq = F.protected_passed(board, c)
    return len(sq), sq


def isolated(board: chess.Board, c: bool) -> Result:
    sq = F.isolated(board, c)
    return len(sq), sq


def doubled(board: chess.Board, c: bool) -> Result:
    sq = F.doubled(board, c)
    return len(sq), sq


def backward(board: chess.Board, c: bool) -> Result:
    sq = F.backward(board, c)
    return len(sq), sq


def connected(board: chess.Board, c: bool) -> Result:
    """The side's pawns with a pawn of the side on an adjacent file on the same rank or one rank behind (relative)."""
    pawns = board.pieces_mask(chess.PAWN, c)
    back = -1 if c == W else 1
    out = []
    for s in chess.scan_forward(pawns):
        f, r = chess.square_file(s), chess.square_rank(s)
        hit = False
        for df in (-1, 1):
            if not 0 <= f + df <= 7:
                continue
            for dr in (0, back):
                if 0 <= r + dr <= 7 and pawns & chess.BB_SQUARES[chess.square(f + df, r + dr)]:
                    hit = True
        if hit:
            out.append(s)
    return len(out), out


def islands(board: chess.Board, c: bool) -> Result:
    isl = F.pawn_islands(board, c)
    return len(isl), isl


# ---------------------------------------------------------------- mobility and scope

def _mob(pt: int) -> Callable[[chess.Board, bool], Result]:
    def f(board: chess.Board, c: bool) -> Result:
        items = []
        for s in chess.scan_forward(board.pieces_mask(pt, c)):
            for d in F.safe_moves(board, s):
                items.append((s, d))
        return len(items), items
    return f


DIAGONALS = ((1, 1), (1, -1), (-1, 1), (-1, -1))


def bishop_scope(board: chess.Board, c: bool) -> Result:
    """Over the side's bishops: the squares on each diagonal up to and including the first pawn of either colour (other
    pieces, kings included, are ignored), summed over the bishops."""
    pawns = board.pieces_mask(chess.PAWN, W) | board.pieces_mask(chess.PAWN, B)
    items = []
    for s in chess.scan_forward(board.pieces_mask(chess.BISHOP, c)):
        f0, r0 = chess.square_file(s), chess.square_rank(s)
        for df, dr in DIAGONALS:
            f, r = f0 + df, r0 + dr
            while 0 <= f <= 7 and 0 <= r <= 7:
                t = chess.square(f, r)
                items.append((s, t))
                if pawns & chess.BB_SQUARES[t]:
                    break
                f, r = f + df, r + dr
    return len(items), items


def _rooks_on(board: chess.Board, c: bool, open_: bool) -> Result:
    own = board.pieces_mask(chess.PAWN, c)
    enemy = board.pieces_mask(chess.PAWN, not c)
    out = []
    for s in chess.scan_forward(board.pieces_mask(chess.ROOK, c)):
        fm = chess.BB_FILES[chess.square_file(s)]
        if open_ and not (own | enemy) & fm:
            out.append(s)
        if not open_ and not own & fm and enemy & fm:
            out.append(s)
    return len(out), out


def rook_open(board: chess.Board, c: bool) -> Result:
    """The side's rooks on a file with no pawn."""
    return _rooks_on(board, c, True)


def rook_half_open(board: chess.Board, c: bool) -> Result:
    """The side's rooks on a file with no pawn of the side and at least one enemy pawn."""
    return _rooks_on(board, c, False)


# ---------------------------------------------------------------- piece placement

def bishop_pair(board: chess.Board, c: bool) -> Result:
    sq = F.bishop_pair(board, c)
    return (1 if sq else 0), sq


def _feature(name: str) -> Callable[[chess.Board, bool], Result]:
    fn = F.FUNCS[name]

    def f(board: chess.Board, c: bool) -> Result:
        items = fn(board, c)
        return F.value(name, items), items
    f.__name__ = name
    return f


def zone_attacked(board: chess.Board, c: bool) -> Result:
    """Squares of the side's king zone (`features.king_zone`) attacked by any enemy piece or pawn."""
    out = [s for s in chess.scan_forward(F.king_zone(board, c)) if board.is_attacked_by(not c, s)]
    return len(out), out


def king_free(board: chess.Board, c: bool) -> Result:
    """Squares next to the side's king that are empty or hold an enemy piece and are not attacked by the enemy (the
    attacks seen with the king lifted off its square, so a square behind it on a slider's line counts as attacked)."""
    k = board.king(c)
    if k is None:
        return 0, []
    occ = board.occupied & ~chess.BB_SQUARES[k]
    out = []
    for s in chess.scan_forward(chess.BB_KING_ATTACKS[k] & ~board.occupied_co[c]):
        if not board.attackers_mask(not c, s, occ):
            out.append(s)
    return len(out), out


# ---------------------------------------------------------------- space and centre

def centre(board: chess.Board, c: bool) -> Result:
    """Over d4, e4, d5, e5: the number of the side's pieces and pawns attacking each, summed (items: (attacker, square))."""
    items = []
    for t in CENTRE:
        for a in chess.scan_forward(board.attackers_mask(c, t)):
            items.append((a, t))
    return len(items), items


# ---------------------------------------------------------------- threats and loose pieces

def loose(board: chess.Board, c: bool) -> Result:
    """The side's knights, bishops, rooks and queens not defended (`themes.loose`)."""
    out = [s for pt in MINORS_MAJORS for s in chess.scan_forward(board.pieces_mask(pt, c)) if themes.loose(board, s)]
    return len(out), sorted(out)


def hanging(board: chess.Board, c: bool) -> Result:
    """The side's pieces and pawns (not the king) attacked by the enemy and not defended."""
    out = []
    for pt in (chess.PAWN,) + MINORS_MAJORS:
        for s in chess.scan_forward(board.pieces_mask(pt, c)):
            if board.is_attacked_by(not c, s) and not themes.defended(board, s):
                out.append(s)
    return len(out), sorted(out)


def attacked_by_lesser(board: chess.Board, c: bool) -> Result:
    """The side's knights, bishops, rooks and queens attacked by an enemy pawn or a lower-valued enemy piece."""
    out = [s for pt in MINORS_MAJORS for s in chess.scan_forward(board.pieces_mask(pt, c))
           if themes.exposed_to_cheaper(board, s)]
    return len(out), sorted(out)


# ---------------------------------------------------------------- the list

#: (name, family, function). Family codes: M material, P pawn structure, A mobility and scope, L piece placement,
#: K king safety, S space and centre, T threats and loose pieces, O outposts and weak squares.
CONCEPTS: list[tuple[str, str, Callable[[chess.Board, bool], Result]]] = [
    ("pawns", "M", _material(chess.PAWN)),
    ("knights", "M", _material(chess.KNIGHT)),
    ("bishops", "M", _material(chess.BISHOP)),
    ("rooks", "M", _material(chess.ROOK)),
    ("queens", "M", _material(chess.QUEEN)),
    ("passed", "P", passed),
    ("passed_rank", "P", passed_rank),
    ("protected_passed", "P", protected_passed),
    ("isolated", "P", isolated),
    ("doubled", "P", doubled),
    ("backward", "P", backward),
    ("connected", "P", connected),
    ("islands", "P", islands),
    ("knight_mob", "A", _mob(chess.KNIGHT)),
    ("bishop_mob", "A", _mob(chess.BISHOP)),
    ("rook_mob", "A", _mob(chess.ROOK)),
    ("queen_mob", "A", _mob(chess.QUEEN)),
    ("bishop_scope", "A", bishop_scope),
    ("rook_open", "A", rook_open),
    ("rook_half_open", "A", rook_half_open),
    ("bishop_pair", "L", bishop_pair),
    ("bad_bishop", "L", _feature("bad_bishop")),
    ("rook_seventh", "L", _feature("rook_on_seventh")),
    ("developed", "L", _feature("minors_developed")),
    ("restricted", "L", _feature("restricted_piece")),
    ("shield", "K", _feature("king_shield")),
    ("king_open_files", "K", _feature("king_open_files")),
    ("king_attackers", "K", _feature("king_attackers")),
    ("zone_attacked", "K", zone_attacked),
    ("king_free", "K", king_free),
    ("castled", "K", _feature("castled")),
    ("king_stuck", "K", _feature("king_stuck")),
    ("space", "S", _feature("space")),
    ("centre", "S", centre),
    ("loose", "T", loose),
    ("hanging", "T", hanging),
    ("attacked_by_lesser", "T", attacked_by_lesser),
    ("outposts", "O", _feature("outpost")),
    ("holes", "O", _feature("weak_square")),
]
NAMES = [n for n, _, _ in CONCEPTS]
FAMILY = {n: fam for n, fam, _ in CONCEPTS}
FUNCS = {n: f for n, _, f in CONCEPTS}
FAMILY_NAMES = {"M": "material", "P": "pawn structure", "A": "mobility and scope", "L": "piece placement",
                "K": "king safety", "S": "space and centre", "T": "threats and loose pieces",
                "O": "outposts and weak squares"}
#: The model's inputs, in order: each concept for White then Black, then the side to move and the phase.
INPUTS = [f"{n}_{s}" for n in NAMES for s in ("w", "b")] + ["stm", "phase"]


def phase(board: chess.Board) -> float:
    """min(24, N + B + 2R + 4Q over both sides) / 24: 1 with every piece on, 0 with pawns and kings only."""
    n = (len(board.pieces(chess.KNIGHT, W)) + len(board.pieces(chess.KNIGHT, B))
         + len(board.pieces(chess.BISHOP, W)) + len(board.pieces(chess.BISHOP, B))
         + 2 * (len(board.pieces(chess.ROOK, W)) + len(board.pieces(chess.ROOK, B)))
         + 4 * (len(board.pieces(chess.QUEEN, W)) + len(board.pieces(chess.QUEEN, B))))
    return min(24, n) / 24


def compute(board: chess.Board) -> dict[str, tuple[Result, Result]]:
    """Every concept for both sides: name -> (White's (value, items), Black's)."""
    return {n: (f(board, W), f(board, B)) for n, _, f in CONCEPTS}


def vector(board: chess.Board) -> list[float]:
    """The model's inputs (`INPUTS`) for one board."""
    out: list[float] = []
    for _, _, f in CONCEPTS:
        out.append(float(f(board, W)[0]))
        out.append(float(f(board, B)[0]))
    out.append(1.0 if board.turn == W else 0.0)
    out.append(phase(board))
    return out


def board_phase(board: chess.Board) -> str:
    """Opening, middlegame or endgame by the divider's tests on this board alone (EVAL.md "C")."""
    from zugzwang.core import divider
    placement = board.board_fen()
    mm = divider.majors_and_minors(placement)
    if mm <= divider._ENDGAME_MAJORS_AND_MINORS:
        return "endgame"
    if (mm <= divider._MIDGAME_MAJORS_AND_MINORS or divider._backrank_sparse(placement)
            or divider._mixedness(placement) > divider._MIDGAME_MIXEDNESS):
        return "middlegame"
    return "opening"


def describe(name: str, items: list) -> str:
    """The things a concept counts, in plain words, for the markers."""
    if not items:
        return "none"
    if name == "islands":
        return "; ".join("files " + "-".join(chess.FILE_NAMES[f] for f in isl) for isl in items)
    if name in ("shield", "king_open_files"):
        return ", ".join(chess.FILE_NAMES[f] + "-file" for f in items)
    if name in ("knight_mob", "bishop_mob", "rook_mob", "queen_mob", "bishop_scope"):
        by: dict[int, list[int]] = {}
        for a, b in items:
            by.setdefault(a, []).append(b)
        return "; ".join(f"from {chess.square_name(a)}: " + " ".join(chess.square_name(b) for b in bs) for a, bs in by.items())
    if name == "centre":
        return ", ".join(f"{chess.square_name(a)}->{chess.square_name(t)}" for a, t in items)
    return ", ".join(chess.square_name(s) for s in items)
