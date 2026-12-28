"""EFFECTS-2B B: his notes into the effects (EVAL.md "EFFECTS-2, part two", "B"). No engine, no data.

"Mover" is the side that played the move; b the board before, a the board after, p0 b with a captured piece off (EFFECTS-1's F2).
B1 "saves your {piece}": a unit of the mover's whose cheaper-attacker or hanging state the move ended, that would be lost on b (their
   capture on it wins material by the exact exchange count) and is not on a; one effect where both concepts fire.
B2 mobility by what happened: the moved piece on a square with more safe squares, "puts your {piece} on a more active square"; unmoved
   pieces of the kind with more safe squares, "opens up your {piece}"; else the old phrase.
B3 the attack on their king: "aims your {piece} at their king" (the moved piece), "opens your {piece}'s line to their king" (a piece the move
   uncovered), joined with B2's moved-piece form as "puts your {piece} on a more active square, aimed at their king".
B4 a pawn move's rank and file effects: said only when the pawn move put a pawn on the rook's file or took one off it ("closes the
   {f}-file on their rook", "opens the {f}-file for your rook"); otherwise silent (rook_seventh always: a pawn move neither moves the rook
   nor blocks its rank).
B5 M "threatens mate in one": not a check, not a mate, and with them passing the mover has a mating move.
B6's round (marks3, 2026-12-04) fixed four classes, each by silence: "aims" only of a piece that attacked no square of the broad king zone
before (the glossary's zone; N3 counted the narrow one); a save on a check only of the moved piece (the check delays their capture); no
piece said to be opened up, made more active or joined to the attack when the move leaves it to be lost; no file closed by a pawn that is
lost, nor opened for rooks that are.
"""
from __future__ import annotations

import chess

from zugzwang.core.move_effects import board as G
from zugzwang.core.move_effects import concepts as K
from zugzwang.core.move_effects import features as F

NAME = G.NAME
MOB = {"knight_mob": chess.KNIGHT, "bishop_mob": chess.BISHOP, "rook_mob": chess.ROOK, "queen_mob": chess.QUEEN}
LINES = ("rook_seventh", "rook_open", "rook_half_open")


# ---------------------------------------------------------------- B5

def mate_threat(a: chess.Board) -> list[tuple]:
    """B5: a is not check (so not mate); with the side to move on a passing, the other side has a move that mates."""
    if a.is_check() or not any(a.legal_moves):
        return []
    n = a.copy(stack=False)
    n.push(chess.Move.null())
    for m in n.legal_moves:
        if not n.gives_check(m):
            continue
        n.push(m)
        mate = n.is_checkmate()
        n.pop()
        if mate:
            return [("M", "threatens mate in one", {"mate": m.uci()})]
    return []


# ---------------------------------------------------------------- B1

def lost(board: chess.Board, sq: int, owner: bool) -> bool:
    """The owner's unit on sq would be lost: the other side's capture there wins material (exact exchange count)."""
    p = board.piece_at(sq)
    return p is not None and p.color == owner and G.see(board, sq, not owner) > 0


def follow(y: chess.Move, s: int) -> int:
    return y.to_square if s == y.from_square else s


def saved_units(b: chess.Board, y: chess.Move, a: chess.Board, squares: set[int]) -> list[tuple[int, int]]:
    """B1: of the mover's units on squares (of b), those lost on b and not on a (the moved piece followed): (square on a, type)."""
    c = b.turn
    out = []
    for s in sorted(squares):
        p = b.piece_at(s)
        if p is None or p.color != c:
            continue
        t = follow(y, s)
        if a.piece_at(t) != p:
            continue
        if lost(b, s, c) and not lost(a, t, c) and not check_delays(a, y, t, c):
            out.append((t, p.piece_type))
    return out


def check_delays(a: chess.Board, y: chess.Move, t: int, c: bool) -> bool:
    """B6's round (B126): on a checking move the check only delays their capture. A unit counts as saved on a check only if it is the
    moved piece and either gives the check itself (taking it answers the check, and the exchange count reads that) or nothing of theirs
    attacks it."""
    if not a.is_check():
        return False
    if t != y.to_square:
        return True
    return not (a.checkers_mask() & chess.BB_SQUARES[t]) and bool(a.attackers_mask(not c, t))


def changed_down(concept: str, base: chess.Board, a: chess.Board, y: chess.Move, side: bool) -> set[int]:
    """The side's units (squares on base) in the concept's set on base and not on a (the moved piece followed)."""
    after = set(K.FUNCS[concept](a, side)[1])
    return {s for s in K.FUNCS[concept](base, side)[1] if follow(y, s) not in after}


def saves_phrase(units: list[tuple[int, int]], verb: str = "saves") -> str:
    return f"{verb} your " + G._names([pt for _, pt in units])


def saved_how(b: chess.Board, y: chess.Move, a: chess.Board, units: list[tuple[int, int]]) -> tuple[str, list[tuple[int, int]]]:
    """R15 (EFFECTS-3, his note on EFFECTS-2's read R15): of B1's saved units (squares on a), the moved piece itself is "saved"; else
    the units the move gives a new defender on a (the moved piece, or a piece it uncovered: E026, a pawn push opening the queen's line)
    are "defended"; a unit saved some other way (an attacker taken or blocked) is neither.
    ("saves", the moved unit), ("defends", the units newly defended) or ("defends", [])."""
    moved = [u for u in units if u[0] == y.to_square]
    if moved:
        return "saves", moved
    c = b.turn
    out = []
    for t, pt in units:
        if any(not (b.attackers_mask(c, t) & chess.BB_SQUARES[origin(y, a, d)]) for d in chess.scan_forward(a.attackers_mask(c, t))):
            out.append((t, pt))
    return "defends", out


# ---------------------------------------------------------------- B2

def mobility_phrase(b: chess.Board, y: chess.Move, a: chess.Board, pt: int) -> tuple[str | None, str | None]:
    """B2: ("puts your X on a more active square", "moved"), ("opens up your X(s)", "opened") or (None, None)."""
    c = b.turn
    if b.piece_type_at(y.from_square) == pt and not y.promotion and a.piece_type_at(y.to_square) == pt:
        if len(F.safe_moves(a, y.to_square)) > len(F.safe_moves(b, y.from_square)) and not lost(a, y.to_square, c):
            return f"puts your {NAME[pt]} on a more active square", "moved"
    opened = [s for s in chess.scan_forward(a.pieces_mask(pt, c))
              if s != y.to_square and b.piece_at(s) == a.piece_at(s) and len(F.safe_moves(a, s)) > len(F.safe_moves(b, s))
              and not lost(a, s, c)]                      # B6's round (B356): a piece the move leaves to be lost is not "opened up"
    if opened:
        return f"opens up your {NAME[pt]}" + ("s" if len(opened) > 1 else ""), "opened"
    return None, None


# ---------------------------------------------------------------- B3

def new_king_attackers(b: chess.Board, y: chess.Move, a: chess.Board) -> list[int]:
    """The mover's knights, bishops, rooks and queens on a's squares that attack their king's zone and did not on b (followed back)."""
    c = b.turn
    before = G.king_attackers(b, c, not c)
    return sorted(s for s in G.king_attackers(a, c, not c) if G._origin(y, s) not in before)


def castle_rook(a: chess.Board, y: chess.Move) -> tuple[int, int] | None:
    """B's checker (round 1): on a castling move (the king two files over) the rook moved too: (its square on a, its square before)."""
    if a.piece_type_at(y.to_square) != chess.KING or abs(chess.square_file(y.to_square) - chess.square_file(y.from_square)) != 2:
        return None
    r = chess.square_rank(y.to_square)
    if chess.square_file(y.to_square) == 6:
        return chess.square(5, r), chess.square(7, r)
    return chess.square(3, r), chess.square(0, r)


def origin(y: chess.Move, a: chess.Board, s: int) -> int:
    """G._origin with castling's rook followed back too."""
    cr = castle_rook(a, y)
    if cr and s == cr[0]:
        return cr[1]
    return G._origin(y, s)


def moved_here(y: chess.Move, a: chess.Board, s: int) -> bool:
    cr = castle_rook(a, y)
    return s == y.to_square or bool(cr and s == cr[0])


def zone_new(y: chess.Move, a: chess.Board, p0: chess.Board, squares: list[int]) -> list[int]:
    """B6's round (S4): of the mover's pieces on squares (of a), those that attacked no square of their broad king zone (`features.king_zone`,
    the glossary's) before the move (on p0, the moved piece followed back): "aims" is said only of these."""
    c = not a.turn
    before = set(K.FUNCS["king_attackers"](p0, not c)[1])
    return [s for s in squares if origin(y, a, s) not in before]


def new_zone_attackers(b: chess.Board, y: chess.Move, a: chess.Board, p0: chess.Board) -> list[int]:
    """EFFECTS-1's king_attackers (theirs, up), by its own count: the mover's pieces attacking a square of their king zone
    (`features.king_zone`: the king's square, the squares next to it, three squares two ranks in front) on a and not on p0."""
    c = b.turn
    before = set(K.FUNCS["king_attackers"](p0, not c)[1])
    return sorted(s for s in K.FUNCS["king_attackers"](a, not c)[1] if origin(y, a, s) not in before)


def king_words(a: chess.Board, squares: list[int]) -> str | None:
    """EXPLAIN-FIX (round 2 of the markers): what the pieces on *squares* aim at, exactly: "their king" for a rook, bishop or queen on a line
    with it (whatever stands between), "a square beside their king" where one only attacks a square next to it (a knight on e4, the king on
    g1), None where one does neither."""
    k = a.king(a.turn)
    if k is None:
        return None
    beside = False
    for s in squares:
        pt = a.piece_type_at(s)
        same = chess.square_file(s) == chess.square_file(k) or chess.square_rank(s) == chess.square_rank(k)
        diag = abs(chess.square_file(s) - chess.square_file(k)) == abs(chess.square_rank(s) - chess.square_rank(k))
        if (same and pt in (chess.ROOK, chess.QUEEN)) or (diag and pt in (chess.BISHOP, chess.QUEEN)):
            continue
        if not a.attacks_mask(s) & chess.BB_KING_ATTACKS[k]:
            return None
        beside = True
    return "a square beside their king" if beside and len(squares) == 1 else "squares beside their king" if beside else "their king"


def exact_aim(phrase: str, y: chess.Move, a: chess.Board, new: list[int]) -> str | None:
    """`attack_phrase`'s or `joined_phrase`'s words with the king said as `king_words` finds it; None: nothing exact to say."""
    said = [s for s in new if not lost(a, s, not a.turn)]
    words = king_words(a, said)
    return None if words is None else phrase.replace("their king", words)


def attack_phrase(y: chess.Move, a: chess.Board, new: list[int]) -> tuple[str | None, str | None]:
    """B3: the attack on their king said by who joined it: ("aims your X at their king", "moved"), ("opens your X's line to their
    king", "uncovered"), or ("aims your X and Y at their king", "several")."""
    new = [s for s in new if not lost(a, s, not a.turn)]   # B6's round (B340): a piece left to be lost is not said to join the attack
    if not new:
        return None, None
    moved = [s for s in new if moved_here(y, a, s)]          # castling's rook moved (B's checker, round 1)
    others = [s for s in new if not moved_here(y, a, s)]
    if len(moved) == 1 and not others:
        return f"aims your {NAME[a.piece_type_at(moved[0])]} at their king", "moved"
    if len(others) == 1 and not moved:
        return f"opens your {NAME[a.piece_type_at(others[0])]}'s line to their king", "uncovered"
    return f"aims your {G._names([a.piece_type_at(s) for s in new])} at their king", "several"     # the plan's B3: several pieces


def joined_phrase(pt: int) -> str:
    return f"puts your {NAME[pt]} on a more active square, aimed at their king"


# ---------------------------------------------------------------- B4

def _line_lost(a: chess.Board, y: chess.Move, cls: str, f: int, side: bool, mover: bool) -> bool:
    """B6's round: "closes" is not said when the pawn the move put on the file is lost on a (B039: the rook takes it), nor "opens ...
    for your rook" when every rook of the mover's on that file is lost on a (B340's class)."""
    if cls == "a":
        return chess.square_file(y.to_square) == f and lost(a, y.to_square, mover)
    if side != mover:
        return False
    rooks = [s for s in chess.scan_forward(a.pieces_mask(chess.ROOK, side)) if chess.square_file(s) == f]
    return bool(rooks) and all(lost(a, s, side) for s in rooks)


def pawn_line(b: chess.Board, y: chess.Move, a: chess.Board, p0: chess.Board, concept: str, side: bool):
    """B4 on a pawn move: (class, phrase, good for the mover). Class "a" the pawn move put a pawn on the rook's file, "b" it took one off,
    "c" neither (silent). rook_seventh is always "c": a pawn move neither moves the rook nor blocks its rank."""
    if concept == "rook_seventh":
        return "c", None, None
    changed = set(K.FUNCS[concept](p0, side)[1]) ^ set(K.FUNCS[concept](a, side)[1])
    files = sorted({chess.square_file(s) for s in changed})
    if not files:
        return "c", None, None
    touched = {chess.square_file(y.from_square), chess.square_file(y.to_square)}
    out = []
    for f in files:
        if f not in touched:
            continue
        fm = chess.BB_FILES[f]
        tot_b = chess.popcount((b.pawns) & fm)
        tot_a = chess.popcount((a.pawns) & fm)
        own_b = chess.popcount(b.pieces_mask(chess.PAWN, side) & fm)
        own_a = chess.popcount(a.pieces_mask(chess.PAWN, side) & fm)
        if tot_a > tot_b or (tot_a == tot_b and own_a > own_b):
            out.append(("a", f))
        elif tot_a < tot_b or (tot_a == tot_b and own_a < own_b):
            out.append(("b", f))
    mover = b.turn
    out = [(cl, f) for cl, f in out if not _line_lost(a, y, cl, f, side, mover)]
    if not out:
        return "c", None, None
    cls, f = out[0]
    who = "your" if side == mover else "their"
    n = sum(1 for s in chess.scan_forward(a.pieces_mask(chess.ROOK, side)) if chess.square_file(s) == f)
    rook = "rooks" if n > 1 else "rook"
    fn = chess.FILE_NAMES[f]
    if cls == "a":
        return "a", f"closes the {fn}-file on {who} {rook}", side != mover
    return "b", f"opens the {fn}-file for {who} {rook}", side == mover
