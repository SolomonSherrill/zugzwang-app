"""POS-1: positional features, each a pure function of one board (POSITIONAL.md "Features").

Every feature is about one side (`colour`) and returns the things it names: squares (ints), or for a few features files or
pairs, so a hand-check can read exactly what fired. `value(name, items)` turns them into the number the models use, and
`fires(name, board, colour, items)` says whether the feature "fires" for the L1 sample. Nothing here reads an engine, a
game or the database. Definitions are POSITIONAL.md's, word for word in each docstring; where the code had to choose, the
choice is in the docstring and in POSITIONAL.md "Features (as built)".
"""
from __future__ import annotations

from typing import Callable

import chess

#: 1 (POS-1 B, 2026-11-30): the first feature set.
FEATURES_VERSION = 1

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
FILE_MASKS = [chess.BB_FILES[f] for f in range(8)]
LIGHT = chess.BB_LIGHT_SQUARES


def rel_rank(sq: int, colour: bool) -> int:
    """0-based relative rank: 0 = the side's own back rank."""
    r = chess.square_rank(sq)
    return r if colour == chess.WHITE else 7 - r


def _ahead(sq: int, colour: bool, n: int = 1) -> int | None:
    r = chess.square_rank(sq) + (n if colour == chess.WHITE else -n)
    return chess.square(chess.square_file(sq), r) if 0 <= r <= 7 else None


def _adj_files(f: int) -> int:
    m = 0
    if f > 0:
        m |= FILE_MASKS[f - 1]
    if f < 7:
        m |= FILE_MASKS[f + 1]
    return m


def _sqs(mask: int) -> list[int]:
    return list(chess.scan_forward(mask))


def _pawns(board: chess.Board, colour: bool) -> int:
    return board.pieces_mask(chess.PAWN, colour)


def _enemy_pawn_attacks(board: chess.Board, colour: bool) -> int:
    """Squares attacked by the enemy's pawns."""
    m = 0
    for p in chess.scan_forward(_pawns(board, not colour)):
        m |= chess.BB_PAWN_ATTACKS[not colour][p]
    return m


# ---------------------------------------------------------------- pawn structure

def isolated(board: chess.Board, colour: bool) -> list[int]:
    """A pawn of the side with no pawn of the side on either adjacent file."""
    own = _pawns(board, colour)
    return [sq for sq in chess.scan_forward(own) if not own & _adj_files(chess.square_file(sq))]


def doubled(board: chess.Board, colour: bool) -> list[int]:
    """On a file holding two or more of the side's pawns, every pawn but the rearmost one."""
    own = _pawns(board, colour)
    out = []
    for f in range(8):
        on = sorted(chess.scan_forward(own & FILE_MASKS[f]), key=lambda s: rel_rank(s, colour))
        out.extend(on[1:])
    return out


def passed(board: chess.Board, colour: bool) -> list[int]:
    """A pawn with no enemy pawn ahead of it on its own file or either adjacent file."""
    own, enemy = _pawns(board, colour), _pawns(board, not colour)
    out = []
    for sq in chess.scan_forward(own):
        f, rr = chess.square_file(sq), rel_rank(sq, colour)
        span = FILE_MASKS[f] | _adj_files(f)
        if not any(rel_rank(e, colour) > rr for e in chess.scan_forward(enemy & span)):
            out.append(sq)
    return out


def protected_passed(board: chess.Board, colour: bool) -> list[int]:
    """A passed pawn defended by a pawn of the side."""
    own = _pawns(board, colour)
    return [sq for sq in passed(board, colour) if chess.BB_PAWN_ATTACKS[not colour][sq] & own]


def backward(board: chess.Board, colour: bool) -> list[int]:
    """A pawn that is not isolated, with no pawn of the side on an adjacent file on the same relative rank or behind it,
    and whose stop square (one ahead) is attacked by an enemy pawn or holds an enemy pawn."""
    own, enemy = _pawns(board, colour), _pawns(board, not colour)
    out = []
    for sq in chess.scan_forward(own):
        f, rr = chess.square_file(sq), rel_rank(sq, colour)
        adj = own & _adj_files(f)
        if not adj:
            continue                                    # isolated
        if any(rel_rank(a, colour) <= rr for a in chess.scan_forward(adj)):
            continue                                    # a neighbour level or behind can support it
        stop = _ahead(sq, colour)
        if stop is None:
            continue
        if (chess.BB_SQUARES[stop] & enemy) or (chess.BB_PAWN_ATTACKS[colour][stop] & enemy):
            out.append(sq)
    return out


def pawn_islands(board: chess.Board, colour: bool) -> list[tuple[int, ...]]:
    """The groups of adjacent files holding the side's pawns (each item: the files of one island)."""
    own = _pawns(board, colour)
    islands, cur = [], []
    for f in range(8):
        if own & FILE_MASKS[f]:
            cur.append(f)
        elif cur:
            islands.append(tuple(cur))
            cur = []
    if cur:
        islands.append(tuple(cur))
    return islands


def hanging_pawns(board: chess.Board, colour: bool) -> list[tuple[int, int]]:
    """A pair of the side's pawns on adjacent files, each the side's only pawn on its file, each file with no enemy pawn,
    and no pawn of the side on the two files flanking the pair (each item: the pair's two squares)."""
    own, enemy = _pawns(board, colour), _pawns(board, not colour)
    out = []
    for f in range(7):
        a, b = own & FILE_MASKS[f], own & FILE_MASKS[f + 1]
        if chess.popcount(a) != 1 or chess.popcount(b) != 1:
            continue
        if enemy & (FILE_MASKS[f] | FILE_MASKS[f + 1]):
            continue
        if f > 0 and own & FILE_MASKS[f - 1]:
            continue
        if f + 2 <= 7 and own & FILE_MASKS[f + 2]:
            continue
        out.append((chess.lsb(a), chess.lsb(b)))
    return out


# ---------------------------------------------------------------- squares

def weak_square(board: chess.Board, colour: bool) -> list[int]:
    """A square on relative ranks 3-4, files b-g, that no pawn of the side can ever attack (no pawn of the side on an
    adjacent file on a lower relative rank), not occupied by a pawn of the side, and attacked by at least one enemy piece
    or pawn."""
    own = _pawns(board, colour)
    out = []
    for sq in chess.SQUARES:
        f, rr = chess.square_file(sq), rel_rank(sq, colour)
        if rr not in (2, 3) or not 1 <= f <= 6:
            continue
        if chess.BB_SQUARES[sq] & own:
            continue
        if any(rel_rank(p, colour) < rr for p in chess.scan_forward(own & _adj_files(f))):
            continue
        if board.attackers_mask(not colour, sq):
            out.append(sq)
    return out


def outpost(board: chess.Board, colour: bool) -> list[int]:
    """A knight or bishop of the side on relative ranks 4-6 standing on a square no enemy pawn can ever attack (no enemy
    pawn on an adjacent file ahead of it) and defended by a pawn of the side."""
    own, enemy = _pawns(board, colour), _pawns(board, not colour)
    out = []
    pieces = board.pieces_mask(chess.KNIGHT, colour) | board.pieces_mask(chess.BISHOP, colour)
    for sq in chess.scan_forward(pieces):
        f, rr = chess.square_file(sq), rel_rank(sq, colour)
        if rr not in (3, 4, 5):
            continue
        if any(rel_rank(e, colour) > rr for e in chess.scan_forward(enemy & _adj_files(f))):
            continue
        if chess.BB_PAWN_ATTACKS[not colour][sq] & own:
            out.append(sq)
    return out


# ---------------------------------------------------------------- pieces

def bishop_pair(board: chess.Board, colour: bool) -> list[int]:
    """The side has bishops on both square colours (items: its bishops, when it does)."""
    b = board.pieces_mask(chess.BISHOP, colour)
    return _sqs(b) if (b & LIGHT) and (b & ~LIGHT) else []


def bad_bishop(board: chess.Board, colour: bool) -> list[int]:
    """A bishop of the side where the side has at least 3 pawns on squares of the bishop's colour, at least 2 of them
    blocked (the square ahead holds any pawn), and at least as many pawns on the bishop's colour as on the other."""
    own = _pawns(board, colour)
    allp = own | _pawns(board, not colour)
    out = []
    for b in chess.scan_forward(board.pieces_mask(chess.BISHOP, colour)):
        same = LIGHT if chess.BB_SQUARES[b] & LIGHT else ~LIGHT & chess.BB_ALL
        on = own & same
        n_on, n_off = chess.popcount(on), chess.popcount(own & ~same)
        if n_on < 3 or n_on < n_off:
            continue
        blocked = 0
        for p in chess.scan_forward(on):
            a = _ahead(p, colour)
            if a is not None and chess.BB_SQUARES[a] & allp:
                blocked += 1
        if blocked >= 2:
            out.append(b)
    return out


START = {
    chess.WHITE: {chess.KNIGHT: chess.BB_B1 | chess.BB_G1, chess.BISHOP: chess.BB_C1 | chess.BB_F1,
                  chess.ROOK: chess.BB_A1 | chess.BB_H1, chess.QUEEN: chess.BB_D1},
    chess.BLACK: {chess.KNIGHT: chess.BB_B8 | chess.BB_G8, chess.BISHOP: chess.BB_C8 | chess.BB_F8,
                  chess.ROOK: chess.BB_A8 | chess.BB_H8, chess.QUEEN: chess.BB_D8},
}
MOVERS = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def safe_moves(board: chess.Board, sq: int) -> list[int]:
    """A piece's safe moves: to an empty or enemy-occupied square not attacked by an enemy pawn and not attacked by an
    enemy piece of lower value than the moving piece (pseudo-legal; pins ignored)."""
    piece = board.piece_at(sq)
    colour = piece.color
    v = VALUES[piece.piece_type]
    epa = _enemy_pawn_attacks(board, colour)
    out = []
    for d in chess.scan_forward(board.attacks_mask(sq) & ~board.occupied_co[colour]):
        if chess.BB_SQUARES[d] & epa:
            continue
        if any(VALUES[board.piece_type_at(a)] < v for a in chess.scan_forward(board.attackers_mask(not colour, d))):
            continue
        out.append(d)
    return out


def restricted_piece(board: chess.Board, colour: bool) -> list[int]:
    """A knight, bishop, rook or queen of the side, not on its starting square, with at most one safe move."""
    out = []
    for pt in MOVERS:
        for sq in chess.scan_forward(board.pieces_mask(pt, colour) & ~START[colour][pt]):
            if len(safe_moves(board, sq)) <= 1:
                out.append(sq)
    return out


def mobility_moves(board: chess.Board, colour: bool) -> list[tuple[int, int]]:
    """The moves of the side's knights, bishops, rooks and queens to squares not holding a piece of the side and not
    attacked by an enemy pawn (pseudo-legal; pins ignored). Items: (from, to)."""
    epa = _enemy_pawn_attacks(board, colour)
    own = board.occupied_co[colour]
    out = []
    for pt in MOVERS:
        for sq in chess.scan_forward(board.pieces_mask(pt, colour)):
            for d in chess.scan_forward(board.attacks_mask(sq) & ~own & ~epa):
                out.append((sq, d))
    return out


# ---------------------------------------------------------------- files and ranks

def _heavy(board: chess.Board, colour: bool) -> int:
    return board.pieces_mask(chess.ROOK, colour) | board.pieces_mask(chess.QUEEN, colour)


def open_file_held(board: chess.Board, colour: bool) -> list[int]:
    """A file with no pawns, on which the side has a rook or queen and the enemy has none (items: files)."""
    pawns = board.pieces_mask(chess.PAWN, chess.WHITE) | board.pieces_mask(chess.PAWN, chess.BLACK)
    return [f for f in range(8) if not pawns & FILE_MASKS[f] and _heavy(board, colour) & FILE_MASKS[f]
            and not _heavy(board, not colour) & FILE_MASKS[f]]


def half_open_file_held(board: chess.Board, colour: bool) -> list[int]:
    """A file with no pawn of the side and at least one enemy pawn, on which the side has a rook or queen (items: files)."""
    own, enemy = _pawns(board, colour), _pawns(board, not colour)
    return [f for f in range(8) if not own & FILE_MASKS[f] and enemy & FILE_MASKS[f]
            and _heavy(board, colour) & FILE_MASKS[f]]


def rook_on_seventh(board: chess.Board, colour: bool) -> list[int]:
    """A rook of the side on relative rank 7 while the enemy king is on relative rank 8 or an enemy pawn stands on
    relative rank 7 (both ranks counted from the rook's side: the enemy's second rank and back rank)."""
    k = board.king(not colour)
    cond = (k is not None and rel_rank(k, colour) == 7) or any(
        rel_rank(p, colour) == 6 for p in chess.scan_forward(_pawns(board, not colour)))
    if not cond:
        return []
    return [r for r in chess.scan_forward(board.pieces_mask(chess.ROOK, colour)) if rel_rank(r, colour) == 6]


# ---------------------------------------------------------------- king safety

def _king_files(k: int) -> list[int]:
    f = chess.square_file(k)
    return [x for x in (f - 1, f, f + 1) if 0 <= x <= 7]


def king_shield(board: chess.Board, colour: bool) -> list[int]:
    """Of the king's file and the files either side of it, those with a pawn of the side one or two squares in front of
    the king (items: files; value 0-3)."""
    k = board.king(colour)
    if k is None:
        return []
    own = _pawns(board, colour)
    kr = rel_rank(k, colour)
    out = []
    for f in _king_files(k):
        for n in (1, 2):
            rr = kr + n
            if rr > 7:
                continue
            r = rr if colour == chess.WHITE else 7 - rr
            if own & chess.BB_SQUARES[chess.square(f, r)]:
                out.append(f)
                break
    return out


def weak_shield(board: chess.Board, colour: bool, items: list[int] | None = None) -> bool:
    """king_shield fires as a weak shield: value <= 1 for a king on files a-c or f-h on relative rank 1 or 2."""
    k = board.king(colour)
    if k is None:
        return False
    if items is None:
        items = king_shield(board, colour)
    return len(items) <= 1 and chess.square_file(k) in (0, 1, 2, 5, 6, 7) and rel_rank(k, colour) <= 1


def king_open_files(board: chess.Board, colour: bool) -> list[int]:
    """Of the king's file and the files either side of it, those with no pawn of the side (items: files)."""
    k = board.king(colour)
    if k is None:
        return []
    own = _pawns(board, colour)
    return [f for f in _king_files(k) if not own & FILE_MASKS[f]]


def king_zone(board: chess.Board, colour: bool) -> int:
    """The king's square, the squares next to it, and the three squares two ranks in front of it."""
    k = board.king(colour)
    if k is None:
        return 0
    zone = chess.BB_SQUARES[k] | chess.BB_KING_ATTACKS[k]
    kr = rel_rank(k, colour)
    if kr + 2 <= 7:
        r = kr + 2 if colour == chess.WHITE else 7 - (kr + 2)
        for f in _king_files(k):
            zone |= chess.BB_SQUARES[chess.square(f, r)]
    return zone


def king_attackers(board: chess.Board, colour: bool) -> list[int]:
    """The enemy knights, bishops, rooks and queens that attack at least one square of the side's king zone."""
    zone = king_zone(board, colour)
    out = []
    for pt in MOVERS:
        for sq in chess.scan_forward(board.pieces_mask(pt, not colour)):
            if board.attacks_mask(sq) & zone:
                out.append(sq)
    return out


# ---------------------------------------------------------------- space and the opening

SPACE_FILES = FILE_MASKS[2] | FILE_MASKS[3] | FILE_MASKS[4] | FILE_MASKS[5]


def space(board: chess.Board, colour: bool) -> list[int]:
    """Squares on files c-f, relative ranks 2-4, not attacked by an enemy pawn and not holding a pawn of the side."""
    ranks = (chess.BB_RANK_2 | chess.BB_RANK_3 | chess.BB_RANK_4) if colour == chess.WHITE else (
        chess.BB_RANK_7 | chess.BB_RANK_6 | chess.BB_RANK_5)
    area = SPACE_FILES & ranks & ~_pawns(board, colour) & ~_enemy_pawn_attacks(board, colour)
    return _sqs(area)


def minors_developed(board: chess.Board, colour: bool) -> list[int]:
    """The side's knights and bishops not on their starting squares (b1, c1, f1, g1 / b8, c8, f8, g8)."""
    starts = START[colour][chess.KNIGHT] | START[colour][chess.BISHOP]
    minors = board.pieces_mask(chess.KNIGHT, colour) | board.pieces_mask(chess.BISHOP, colour)
    return _sqs(minors & ~starts)


def castled(board: chess.Board, colour: bool) -> list[int]:
    """The king on g1 or h1 with no rook of the side on h1, or on a1, b1 or c1 with no rook on a1 (relative), read from
    the board (items: the king's square)."""
    k = board.king(colour)
    if k is None or rel_rank(k, colour) != 0:
        return []
    f = chess.square_file(k)
    back = 0 if colour == chess.WHITE else 7
    rooks = board.pieces_mask(chess.ROOK, colour)
    if f in (6, 7) and not rooks & chess.BB_SQUARES[chess.square(7, back)]:
        return [k]
    if f in (0, 1, 2) and not rooks & chess.BB_SQUARES[chess.square(0, back)]:
        return [k]
    return []


def king_stuck(board: chess.Board, colour: bool) -> list[int]:
    """The king on file d or e with no castling right left (items: the king's square)."""
    k = board.king(colour)
    if k is None or chess.square_file(k) not in (3, 4):
        return []
    return [] if board.has_castling_rights(colour) else [k]


# ---------------------------------------------------------------- negative controls

def ctrl_light_parity(board: chess.Board, colour: bool) -> list[int]:
    """The number of the side's pieces (pawns and king included) on light squares is odd (items: those pieces, when odd)."""
    on = board.occupied_co[colour] & LIGHT
    return _sqs(on) if chess.popcount(on) % 2 == 1 else []


def ctrl_file_sum_mod3(board: chess.Board, colour: bool) -> list[int]:
    """The sum of the file indices (a = 0 ... h = 7) of the side's pieces (pawns and king included) is divisible by 3
    (items: the side's pieces, when it is)."""
    sqs = _sqs(board.occupied_co[colour])
    return sqs if sum(chess.square_file(s) for s in sqs) % 3 == 0 else []


def ctrl_king_light(board: chess.Board, colour: bool) -> list[int]:
    """The side's king stands on a light square (items: the king's square)."""
    k = board.king(colour)
    return [k] if k is not None and chess.BB_SQUARES[k] & LIGHT else []


# ---------------------------------------------------------------- the registry

FUNCS: dict[str, Callable[[chess.Board, bool], list]] = {
    "isolated": isolated, "doubled": doubled, "backward": backward, "passed": passed,
    "protected_passed": protected_passed, "pawn_islands": pawn_islands, "hanging_pawns": hanging_pawns,
    "weak_square": weak_square, "outpost": outpost,
    "bishop_pair": bishop_pair, "bad_bishop": bad_bishop, "restricted_piece": restricted_piece,
    "mobility": mobility_moves,
    "open_file_held": open_file_held, "half_open_file_held": half_open_file_held, "rook_on_seventh": rook_on_seventh,
    "king_shield": king_shield, "king_open_files": king_open_files, "king_attackers": king_attackers,
    "space": space, "minors_developed": minors_developed, "castled": castled, "king_stuck": king_stuck,
    "ctrl_light_parity": ctrl_light_parity, "ctrl_file_sum_mod3": ctrl_file_sum_mod3, "ctrl_king_light": ctrl_king_light,
}
FEATURES = tuple(FUNCS)
CONTROLS = ("ctrl_light_parity", "ctrl_file_sum_mod3", "ctrl_king_light")
FUZZY = ("weak_square", "bad_bishop", "restricted_piece")
#: Features whose value is 0/1 although the items list several things.
BINARY = ("bishop_pair", "ctrl_light_parity", "ctrl_file_sum_mod3", "ctrl_king_light", "castled", "king_stuck")


def value(name: str, items: list) -> int:
    if name in BINARY:
        return 1 if items else 0
    return len(items)


def fires(name: str, board: chess.Board, colour: bool, items: list) -> bool:
    """Whether the feature fires for the L1 sample: it names something, with three exceptions: king_shield fires as a
    weak shield, king_attackers at 2 or more, pawn_islands at 2 or more islands."""
    if name == "king_shield":
        return weak_shield(board, colour, items)
    if name == "king_attackers":
        return len(items) >= 2
    if name == "pawn_islands":
        return len(items) >= 2
    return bool(items)


def compute(board: chess.Board) -> dict[str, tuple[list, list]]:
    """Every feature for both sides: name -> (White's items, Black's items)."""
    return {n: (f(board, chess.WHITE), f(board, chess.BLACK)) for n, f in FUNCS.items()}


def values(board: chess.Board) -> dict[str, tuple[int, int]]:
    """Every feature's value for both sides: name -> (White's, Black's)."""
    return {n: (value(n, w), value(n, b)) for n, (w, b) in compute(board).items()}


# ---------------------------------------------------------------- naming, for the hand-checks

def name_items(name: str, items: list) -> str:
    """The things a feature names, in plain words (squares, files, pairs)."""
    if name in ("open_file_held", "half_open_file_held", "king_shield", "king_open_files"):
        return ", ".join(chess.FILE_NAMES[f] + "-file" for f in items) or "none"
    if name == "pawn_islands":
        return "; ".join("files " + "-".join(chess.FILE_NAMES[f] for f in isl) for isl in items) or "none"
    if name == "hanging_pawns":
        return "; ".join(chess.square_name(a) + "+" + chess.square_name(b) for a, b in items) or "none"
    if name == "mobility":
        return ", ".join(chess.square_name(a) + "-" + chess.square_name(b) for a, b in items) or "none"
    return ", ".join(chess.square_name(s) for s in items) or "none"
