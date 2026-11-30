"""POS-2 B: the tighter rules (POSITIONAL.md "POS-2", "The candidates"; fixed in A before any result). Pure functions of a
board and a line; nothing here reads the engine or the database.

A candidate is a feature's board condition plus a line test. For the side that would benefit (the beneficiary, `ben`) the
line is read for its first K plies (both sides' moves; only the beneficiary's moves can hit). Each candidate also has a
matched control: the same line test on comparable things in the same positions, without the feature's condition.

Candidates (POSITIONAL.md, word for word in substance):
- weak_square. Board: POS-1's weak square of the opponent (`features.weak_square`) plus
  W0 (always): no pawn of the weak side can reach a square that covers it by any number of captures
  (|file difference| <= relative-rank difference), not only by a push;
  W1: the weak side has a pawn on a file next to the square (a hole its pawns moved past, not an empty wing);
  W2: not an endgame: more than 6 knights, bishops, rooks and queens on the board (the endgame test of the app's divider,
  `core/divider.py`, applied to the position itself, so the rule stays a function of one board).
  Line: Wl-minor a knight or bishop of the beneficiary moves onto the square, not capturing, and is not captured on the next
  ply of the line; Wl-piece the same for a knight, bishop, rook or queen.
  Wa = W0 W1 W2 Wl-minor; Wb = W0 W1 W2 Wl-piece; Wc = W0 W1 Wl-minor.
  Controls: POS-1's (the other squares of the opponent's relative ranks 3-4, files b-g, not weak by POS-1's definition, not
  holding a beneficiary piece), in positions that meet the candidate's position condition (W2), with the same line test.
- rook_on_seventh. Board: POS-1's. Line: the rook, never having left the seventh in the line, moves from the seventh and
  Rl-pawn takes a pawn on the seventh, or gives check landing on the seventh or eighth rank; Rl-any takes anything or gives
  check, landing on the seventh or eighth; in both, it is not captured on the next ply. Ra = Rl-pawn; Rb = Rl-any.
  Controls: the beneficiary's other rooks, the same capture-or-check test without the rank conditions.
- king_attackers. Board: POS-1's (2+ beneficiary knights, bishops, rooks or queens attack the opponent's king zone), plus
  K1: the beneficiary has a queen. Line: Kl-quiet a check by a knight, bishop, rook or queen that captures nothing, or a
  mate; Kl-two two or more checks by the beneficiary, or a mate; Kl-safe a check that captures nothing whose checking piece
  is not captured on the next ply, or a mate. Ka = K1 Kl-quiet; Kb = K1 Kl-two; Kc = Kl-safe.
  Controls: the positions where the feature does not fire (with K1 where the candidate has it), the same line test.
- passed (P). Board: POS-1's passed pawn. Line: the pawn moves forward without capturing. Controls: the beneficiary's other
  pawns, the same test.
"""
from __future__ import annotations

from typing import Sequence

import chess

from zugzwang.core.divider import majors_and_minors
from zugzwang.positional import features as Fe

K = 10
CANDIDATES = {
    "weak_square": ("Wa", "Wb", "Wc"),
    "rook_on_seventh": ("Ra", "Rb"),
    "king_attackers": ("Ka", "Kb", "Kc"),
    "passed": ("P",),
}
FEATURE_OF = {c: f for f, cs in CANDIDATES.items() for c in cs}
SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}
ENDGAME_MAJORS_AND_MINORS = 6          # core/divider.py's _ENDGAME_MAJORS_AND_MINORS


# ---------------------------------------------------------------- board conditions

def w0(board: chess.Board, weak: bool, sq: int) -> bool:
    """No pawn of the weak side can ever cover sq, even by captures: a pawn on file g, relative rank q covers sq (file f,
    relative rank r) from file f +- 1 on rank r - 1, and can reach file f +- 1 by r - 1 - q pushes and captures only if
    |g - (f +- 1)| <= r - 1 - q."""
    f, r = chess.square_file(sq), Fe.rel_rank(sq, weak)
    for p in board.pieces(chess.PAWN, weak):
        g, q = chess.square_file(p), Fe.rel_rank(p, weak)
        for cf in (f - 1, f + 1):
            if 0 <= cf <= 7 and q <= r - 1 and abs(g - cf) <= r - 1 - q:
                return False
    return True


def w1(board: chess.Board, weak: bool, sq: int) -> bool:
    """The weak side has a pawn on a file next to the square."""
    f = chess.square_file(sq)
    return any(abs(chess.square_file(p) - f) == 1 for p in board.pieces(chess.PAWN, weak))


def not_endgame(board: chess.Board) -> bool:
    """W2: more than 6 knights, bishops, rooks and queens on the board (the divider's endgame test, on this position)."""
    return majors_and_minors(board.board_fen()) > ENDGAME_MAJORS_AND_MINORS


def position_ok(cand: str, board: chess.Board, ben: bool) -> bool:
    """The candidate's position-level condition, which filters targets and controls alike."""
    if cand in ("Wa", "Wb"):
        return not_endgame(board)
    if cand in ("Ka", "Kb"):
        return bool(board.pieces(chess.QUEEN, ben))
    return True


def weak_squares(board: chess.Board, ben: bool, endgame_ok: bool = False) -> list[int]:
    """The opponent's weak squares under W0 and W1 (and W2 unless endgame_ok), not holding a beneficiary piece."""
    opp = not ben
    if not endgame_ok and not not_endgame(board):
        return []
    return [s for s in Fe.weak_square(board, opp)
            if board.color_at(s) != ben and w0(board, opp, s) and w1(board, opp, s)]


def targets(cand: str, board: chess.Board, ben: bool) -> tuple[list[int], list[int]]:
    """(the candidate's targets, the matched controls) for beneficiary ben. For the king candidates, ([king], []) when the
    feature fires on the opponent's king, ([], [king]) when it does not; both empty when the position condition fails."""
    opp = not ben
    if not position_ok(cand, board, ben):
        return [], []
    if cand in ("Wa", "Wb", "Wc"):
        t = weak_squares(board, ben, endgame_ok=(cand == "Wc"))
        loose = set(Fe.weak_square(board, opp))
        region = [s for s in chess.SQUARES if Fe.rel_rank(s, opp) in (2, 3) and 1 <= chess.square_file(s) <= 6]
        c = [s for s in region if s not in loose and board.color_at(s) != ben]
        return t, c
    if cand in ("Ra", "Rb"):
        t = Fe.rook_on_seventh(board, ben)
        c = [s for s in board.pieces(chess.ROOK, ben) if s not in t]
        return t, c
    if cand in ("Ka", "Kb", "Kc"):
        k = board.king(opp)
        if k is None:
            return [], []
        fires = len(Fe.king_attackers(board, opp)) >= 2
        return ([k], []) if fires else ([], [k])
    if cand == "P":
        t = Fe.passed(board, ben)
        c = [s for s in board.pieces(chess.PAWN, ben) if s not in t]
        return t, c
    raise KeyError(cand)


# ---------------------------------------------------------------- line tests

def _moves(board: chess.Board, line: Sequence[str]):
    """(index, board before the move, move) for the legal prefix of the line."""
    b = board.copy(stack=False)
    for i, u in enumerate(line):
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            return
        if m not in b.legal_moves:
            return
        yield i, b, m
        b.push(m)


def _taken_next(board_before: chess.Board, line: Sequence[str], i: int, sq: int) -> bool:
    """Whether the line's next move (i + 1), played after move i from board_before, captures on sq."""
    if i + 1 >= len(line):
        return False
    b = board_before.copy(stack=False)
    b.push(chess.Move.from_uci(line[i]))
    try:
        n = chess.Move.from_uci(line[i + 1])
    except ValueError:
        return False
    return n in b.legal_moves and n.to_square == sq and b.is_capture(n)


def hit_at(cand: str, board: chess.Board, line: Sequence[str], ben: bool, target: int, control: bool = False,
           k: int = K) -> int:
    """The index in the line of the beneficiary's move that does what the candidate's line test says to this target
    within the first k plies, or -1. `control` applies the test without the feature's condition (the matched control)."""
    line = list(line)
    tsq = target
    checks = 0
    for i, b, m in _moves(board, line[:k]):
        mover = b.turn
        if cand in ("Wa", "Wb", "Wc"):
            if mover == ben and m.to_square == tsq and not b.is_capture(m):
                pt = b.piece_type_at(m.from_square)
                ok = pt in ((chess.KNIGHT, chess.BISHOP) if cand != "Wb" else Fe.MOVERS)
                if ok and not _taken_next(b, line, i, tsq):
                    return i
            continue
        if cand in ("Ra", "Rb"):
            if mover == ben and m.from_square == tsq:
                rr_to = Fe.rel_rank(m.to_square, ben)
                cap = b.piece_type_at(m.to_square) if b.is_capture(m) else None
                if b.is_en_passant(m):
                    cap = chess.PAWN
                chk = b.gives_check(m)
                if control:
                    good = (cap == chess.PAWN if cand == "Ra" else cap is not None) or chk
                else:
                    on7 = rr_to == 6
                    good = ((cap == chess.PAWN and on7) if cand == "Ra" else (cap is not None and rr_to in (6, 7))) \
                        or (chk and rr_to in (6, 7))
                if good and not _taken_next(b, line, i, m.to_square):
                    return i
                if not control and rr_to != 6:
                    return -1                           # it left the seventh: the rule is about the rook there
                tsq = m.to_square
            elif mover != ben and m.to_square == tsq:
                return -1                               # the rook was taken
            continue
        if cand in ("Ka", "Kb", "Kc"):
            if mover != ben:
                continue
            chk = b.gives_check(m)
            if not chk:
                continue
            after = b.copy(stack=False)
            after.push(m)
            if after.is_checkmate():
                return i
            quiet = not b.is_capture(m)
            if cand == "Ka":
                if quiet and b.piece_type_at(m.from_square) in Fe.MOVERS:
                    return i
            elif cand == "Kb":
                checks += 1
                if checks >= 2:
                    return i
            else:
                if quiet and not _taken_next(b, line, i, m.to_square):
                    return i
            continue
        if cand == "P":
            if mover == ben and m.from_square == tsq:
                if not b.is_capture(m) and chess.square_file(m.to_square) == chess.square_file(tsq):
                    return i
                return -1                               # a capture by the pawn is not a push (POS-1 L5, E6)
            if mover != ben and m.to_square == tsq:
                return -1
            continue
        raise KeyError(cand)
    return -1


def check_indices(board: chess.Board, line: Sequence[str], ben: bool, upto: int) -> list[int]:
    """The beneficiary's checks in the line up to index upto (inclusive)."""
    out = []
    for i, b, m in _moves(board, list(line)[:upto + 1]):
        if b.turn == ben and b.gives_check(m):
            out.append(i)
    return out


# ---------------------------------------------------------------- words

def san_at(board: chess.Board, line: Sequence[str], i: int) -> str:
    b = board.copy(stack=False)
    for u in list(line)[:i]:
        b.push(chess.Move.from_uci(u))
    return b.san(chess.Move.from_uci(line[i]))


def numbered(board: chess.Board, line: Sequence[str], upto: int) -> str:
    """The line in SAN with move numbers up to index upto (inclusive)."""
    b = board.copy(stack=False)
    out = []
    for i, u in enumerate(list(line)[:upto + 1]):
        m = chess.Move.from_uci(u)
        n = b.fullmove_number
        if b.turn == chess.WHITE:
            out.append(f"{n}.{b.san(m)}")
        else:
            out.append((f"{n}..." if i == 0 else "") + b.san(m))
        b.push(m)
    return " ".join(out)


def evidence(cand: str, board: chess.Board, ben: bool, target: int) -> str:
    """The BOARD evidence, in words: the feature on the board the line starts from."""
    opp = not ben
    sq = chess.square_name(target)
    if cand in ("Wa", "Wb", "Wc"):
        att = ", ".join(chess.square_name(a) for a in board.attackers(ben, target))
        return (f"{sq} is a weak square of {SIDE[opp]}'s: no {SIDE[opp]} pawn can ever cover it, even by captures; "
                f"{SIDE[opp]} has a pawn on a file next to it; {SIDE[ben]} attacks it ({att}).")
    if cand in ("Ra", "Rb"):
        return (f"{SIDE[ben]}'s rook on {sq} stands on the seventh rank, with the {SIDE[opp]} king on its back rank or "
                f"{SIDE[opp]} pawns on its second rank.")
    if cand in ("Ka", "Kb", "Kc"):
        atk = Fe.king_attackers(board, opp)
        names = ", ".join(f"{chess.piece_name(board.piece_type_at(a))} on {chess.square_name(a)}" for a in atk)
        return (f"{len(atk)} of {SIDE[ben]}'s pieces ({names}) attack the zone of {SIDE[opp]}'s king on {sq} (the squares "
                f"next to the king and the three squares two ranks in front of it).")
    return f"{SIDE[ben]}'s pawn on {sq} is passed: no {SIDE[opp]} pawn stands ahead of it on its file or the files beside it."


def sentence(cand: str, board: chess.Board, line: Sequence[str], ben: bool, target: int, at: int) -> str:
    """The sentence, worded as what the engine's line does (ROADMAP 5b)."""
    opp = not ben
    b = board.copy(stack=False)
    for u in list(line)[:at]:
        b.push(chess.Move.from_uci(u))
    m = chess.Move.from_uci(line[at])
    san = b.san(m)
    piece = chess.piece_name(b.piece_type_at(m.from_square))
    after = b.copy(stack=False)
    after.push(m)
    mate = after.is_checkmate()
    if cand in ("Wa", "Wb", "Wc"):
        return (f"The engine's line puts {SIDE[ben]}'s {piece} on {chess.square_name(target)} ({san}), a square no "
                f"{SIDE[opp]} pawn can ever cover.")
    if cand in ("Ra", "Rb"):
        if b.is_capture(m):
            cap = chess.PAWN if b.is_en_passant(m) else b.piece_type_at(m.to_square)
            what = f"it takes the {chess.piece_name(cap)} on {chess.square_name(m.to_square)}"
            if mate:
                what += " with mate"
            elif b.gives_check(m):
                what += " with check"
        else:
            what = "it gives mate" if mate else "it gives check"
        return f"The engine's line uses {SIDE[ben]}'s rook on the seventh rank: {what} ({san})."
    if cand in ("Ka", "Kb", "Kc"):
        if mate:
            return f"The engine's line goes after {SIDE[opp]}'s king and mates ({san})."
        if cand == "Kb":
            cs = [san_at(board, line, i) for i in check_indices(board, line, ben, at)]
            return f"The engine's line goes after {SIDE[opp]}'s king: {' and '.join(cs)} give check."
        return f"The engine's line goes after {SIDE[opp]}'s king with a check, {san}."
    return f"The engine's line pushes the passed {chess.FILE_NAMES[chess.square_file(target)]}-pawn ({san})."
