"""EFFECTS-1's fixes to "what a move does", for one move (EVAL.md "EFFECTS-1", "B: the fixes"; EFFECTS-3 B moved them here from
`tools/effects1/fixes.py`, which imports them). No engine.

An effect of move y from P is a (concept, side) with |static delta| >= TAU whose raw value moves, measured from the baseline P0 (F2: P
with the captured piece taken off for a capture; P otherwise): static delta = contribution(P + y) - contribution(P0), line delta =
contribution(end of the stored line) - contribution(P0), in the mover's view (pawn units), by EVAL-0's tapered evaluator (`weights`).
The fixes F1-F22 are switches; the app reads them all (C_ALL). Their list and reasons: `tools/effects1/fixes.py`'s docstring.
"""
from __future__ import annotations

import chess
import numpy as np

from zugzwang.core.move_effects import concepts as K
from zugzwang.core.move_effects import phrases as PH
from zugzwang.core.move_effects import weights as WT

FIXES = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12")
ALL = frozenset(FIXES)
C_FIXES = ("F13", "F14", "F15", "F16", "F17", "F18", "F19", "F20", "F21", "F22")
C_ALL = ALL | frozenset(C_FIXES)
NONE: frozenset = frozenset()
SIX = ("A", "T", "S", "L", "K", "P")
NC = len(K.NAMES)
TAU = 0.05                               # EVAL-0's noise, chosen on its half A

# F10: the king-zone phrases reworded (own up, own down, their up, their down)
REWORD = {
    "zone_attacked": ("puts more squares around your king under fire", "leaves fewer squares around your king under fire",
                      "attacks more squares around their king", "attacks fewer squares around their king"),
}


def phrase(concept: str, own: bool, up: bool, fixes=ALL) -> str | None:
    if "F10" in fixes and concept in REWORD:
        return REWORD[concept][(0 if own else 2) + (0 if up else 1)]
    return PH.phrase(concept, own, up)


# ---------------------------------------------------------------- the evaluator (EVAL-0's tapered sum, numpy only)

class Tapered:
    """EVAL-0's tapered weighted sum (EVAL-0's `models.py` Linear, kind "tapered"), its contributions only."""

    def __init__(self, d):
        self.b, self.w, self.mu, self.sd = d["b"], np.asarray(d["w"]), np.asarray(d["mu"]), np.asarray(d["sd"])
        self.cols, self.phase, self.stm = list(d["cols"]), int(d["phase"]), int(d["stm"])

    def contrib(self, X):
        p = X[:, self.phase:self.phase + 1]
        cc = X[:, self.cols]
        D = np.column_stack([cc * p, cc * (1 - p), X[:, self.stm]])
        Z = (D - self.mu) / self.sd * self.w
        return Z[:, :78] + Z[:, 78:156]


_MODEL: Tapered | None = None


def model() -> Tapered:
    """The tapered evaluator from `weights.py` (built once)."""
    global _MODEL
    if _MODEL is None:
        _MODEL = Tapered({"b": WT.B, "w": WT.W, "mu": WT.MU, "sd": WT.SD, "cols": WT.COLS, "phase": WT.PHASE, "stm": WT.STM})
    return _MODEL


def pawn_unit() -> float:
    """EVAL-0's pawn: 100 * the classifier's win-percentage constant."""
    from zugzwang.core.classification import _WP_K
    return 100 * _WP_K


# ---------------------------------------------------------------- boards

def baseline(b: chess.Board, y: chess.Move) -> chess.Board:
    """F2: P with the captured piece taken off (en passant: the captured pawn), the same side to move; P for any other move."""
    p0 = b.copy(stack=False)
    if b.is_en_passant(y):
        p0.remove_piece_at(chess.square(chess.square_file(y.to_square), chess.square_rank(y.from_square)))
    elif b.is_capture(y):
        p0.remove_piece_at(y.to_square)
    return p0


def end_board(a: chess.Board, line: list[str]) -> chess.Board:
    e = a.copy(stack=False)
    for u in line:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in e.legal_moves:
            break
        e.push(m)
    return e


def behind_shield(b: chess.Board, colour: bool) -> bool:
    """F3: the king castled (features.castled) or on its first two ranks on files a-c or f-h with a shield value of at least 2."""
    from zugzwang.core.move_effects import features as F  # noqa: N812
    k = b.king(colour)
    if k is None:
        return False
    if F.castled(b, colour):
        return True
    return (F.rel_rank(k, colour) <= 1 and chess.square_file(k) in (0, 1, 2, 5, 6, 7)
            and len(F.king_shield(b, colour)) >= 2)


def threat_beyond_capturer(concept: str, p0: chess.Board, a: chess.Board, y: chess.Move, up: bool) -> bool:
    """F2 for the threats family: after a capture, the capturing piece's own state on the square it took on (hanging, loose,
    attacked by a cheaper piece: the exchange) is the card's; the effect stands only when the mover's other pieces change the same way."""
    colour = p0.turn
    before = {s for s in K.FUNCS[concept](p0, colour)[1] if s != y.from_square}
    after = {s for s in K.FUNCS[concept](a, colour)[1] if s != y.to_square}
    return len(after) > len(before) if up else len(after) < len(before)


def connected_set(b: chess.Board, colour: bool) -> set[int]:
    """F4's witness: the side's pawns in touch with another pawn of the side: one on a neighbouring file at most one rank away
    (defending it, defended by it, or beside it). The plan's first definition (defended or beside) called the base of a chain
    unsupported (g2-g3 with f2 and h2: f2 and h2 defend g3 and were said to lose support); changed after the hand check of EVAL-0's
    nine "splits your pawns apart" items, before any marking (report, "Decided for the owner")."""
    pawns = b.pieces_mask(chess.PAWN, colour)
    out = set()
    for s in chess.scan_forward(pawns):
        f, r = chess.square_file(s), chess.square_rank(s)
        if any(0 <= f + df <= 7 and 0 <= r + dr <= 7 and pawns & chess.BB_SQUARES[chess.square(f + df, r + dr)]
               for df in (-1, 1) for dr in (-1, 0, 1)):
            out.add(s)
    return out


def connected_witness(p0: chess.Board, a: chess.Board, y: chess.Move, colour: bool, up: bool, by_file: bool = False) -> list[str]:
    """The files of the pawns that lost (up False) or gained (up True) pawn support, the moved pawn followed to its square. by_file
    (F21): a file is named only when none of the side's pawns on it is in touch after (up False) or before (up True)."""
    before = connected_set(p0, colour)
    after = connected_set(a, colour)
    moved = p0.piece_at(y.from_square)
    follow = {}
    if moved is not None and moved.piece_type == chess.PAWN and moved.color == colour and y.promotion is None:
        follow[y.from_square] = y.to_square
    files = []
    for s in chess.scan_forward(p0.pieces_mask(chess.PAWN, colour)):
        t = follow.get(s, s)
        if a.piece_at(t) is None or a.piece_at(t).piece_type != chess.PAWN or a.piece_at(t).color != colour:
            continue                              # the pawn is gone (taken in the line is not this board)
        was, now = s in before, t in after
        if up and not was and now:
            files.append(chess.FILE_NAMES[chess.square_file(t)])
        if not up and was and not now:
            files.append(chess.FILE_NAMES[chess.square_file(t)])
    if by_file:                                   # F21: a file's pawns as one unit, in touch when any of them is
        def touching(board, touch):
            return {chess.FILE_NAMES[chess.square_file(s)] for s in touch if board.piece_at(s) is not None}
        if up:
            files = [x for x in files if x not in touching(p0, before)]
        else:
            files = [x for x in files if x not in touching(a, after)]
    return sorted(set(files))


def connected_phrase(own: bool, up: bool, files: list[str]) -> str:
    who = "your" if own else "their"
    if len(files) == 1:
        pawns = f"{who} {files[0]}-pawn"
    else:
        pawns = f"{who} " + ", ".join(f"{x}-" for x in files[:-1]) + f" and {files[-1]}-pawns"
    return f"links {pawns} with {who} other pawns" if up else f"separates {pawns} from {who} other pawns"


# ---------------------------------------------------------------- C's fixes (F13-F22): board facts and wording

def _replies(a: chess.Board, line: list[str], replies: int = 2):
    """The line from a, as (board before the move, move, the opponent's or not), stopping at an illegal move or after the opponent's
    first replies moves."""
    e = a.copy(stack=False)
    opp, n = a.turn, 0
    for u in line:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            return
        if m not in e.legal_moves:
            return
        theirs = e.turn == opp
        yield e, m, theirs
        if theirs:
            n += 1
            if n >= replies:
                return
        e.push(m)


def _captured_square(e: chess.Board, m: chess.Move) -> int | None:
    if e.is_en_passant(m):
        return chess.square(chess.square_file(m.to_square), chess.square_rank(m.from_square))
    return m.to_square if e.is_capture(m) else None


def taken_in_line(a: chess.Board, y: chess.Move, line: list[str], replies: int = 2) -> bool:
    """F13: the moved piece is taken on its square by one of the opponent's first replies moves in the line, before it moves again."""
    t = y.to_square
    for e, m, theirs in _replies(a, line, replies):
        if theirs and _captured_square(e, m) == t:
            return True
        if not theirs and m.from_square == t:
            return False
    return False


def takes_on(a: chess.Board, line: list[str], squares: set[int], replies: int = 2) -> bool:
    """F15: one of the opponent's first replies moves in the line takes on one of the squares."""
    return any(theirs and _captured_square(e, m) in squares for e, m, theirs in _replies(a, line, replies))


def hanging_change(p0: chess.Board, a: chess.Board, y: chess.Move, colour: bool, up: bool) -> tuple[set[int], bool]:
    """F14/F15: the squares (on a for up, on p0 for down) whose hanging state changed the counted way, and whether all are pawns. The
    moved piece is followed to its square; with no square changing (the count moved by a swap), every hanging unit counts."""
    def follow(s):
        return y.to_square if s == y.from_square else s
    before = {follow(s): s for s in K.FUNCS["hanging"](p0, colour)[1]}
    after = set(K.FUNCS["hanging"](a, colour)[1])
    if up:
        changed = after - set(before)
        squares = changed or after
        kinds = {a.piece_type_at(s) for s in squares}
    else:
        changed = {before[t] for t in set(before) - after}
        squares = changed or set(before.values())
        kinds = {p0.piece_type_at(s) for s in squares}
    return squares, bool(kinds) and kinds == {chess.PAWN}


def hanging_phrase(own: bool, up: bool, pawn: bool) -> str:
    u = "pawn" if pawn else "piece"
    if own:
        return f"leaves a {u} of yours hanging" if up else f"saves a hanging {u} of yours"
    return f"attacks an undefended {u} of theirs" if up else f"lets them off with a hanging {u}"


def count_phrase(n: int) -> str:
    return "a piece" if n == 1 else f"{n} pieces"


def king_attackers_phrase(own: bool, up: bool, n: int) -> str:
    """F22: the count said (the concept counts the enemy pieces attacking a square of the king's zone)."""
    p = count_phrase(n)
    if own:
        return f"adds {p} of theirs to the attack on your king" if up else f"takes {p} of theirs out of the attack on your king"
    return f"adds {p} to the attack on their king" if up else f"takes {p} of yours out of the attack on their king"


def bishop_scope_phrase(own: bool, up: bool) -> str:
    """F20: a bishop's own move (only the mover's bishops move, so own is True)."""
    return f"puts {'your' if own else 'their'} bishop on {'longer' if up else 'shorter'} diagonals"


def count_up(concept: str, p0: chess.Board, a: chess.Board, colour: bool) -> bool:
    return K.FUNCS[concept](a, colour)[0] > K.FUNCS[concept](p0, colour)[0]



# ---------------------------------------------------------------- one move's facts and candidates

def move_facts(b: chess.Board, y: chess.Move, line: list[str]) -> dict:
    """The board facts the fixes read (EFFECTS-1's `_move_boards`)."""
    cap = b.is_capture(y)
    a = b.copy(stack=False)
    a.push(y)
    e = end_board(a, line)
    first = line[0] if line else None
    return {"capture": cap, "promotion": y.promotion is not None, "mate": a.is_checkmate(),
            "exchange": bool(cap and first and len(first) >= 4 and first[2:4] == chess.square_name(y.to_square)
                             and a.is_legal(chess.Move.from_uci(first)) and a.is_capture(chess.Move.from_uci(first))),
            "mated_in_line": e.is_checkmate() and e.turn == b.turn,
            "king_move": b.piece_type_at(y.from_square) == chess.KING, "in_check": b.is_check(),
            "legal": b.legal_moves.count(),
            "shield": [behind_shield(b, chess.WHITE), behind_shield(b, chess.BLACK)]}


def _f32(v: list[float]) -> np.ndarray:
    """A board's inputs as EVAL-0 stored them (float32, read back as float64), so the deltas are the ones measured."""
    return np.asarray(v, dtype=np.float32).astype(np.float64)


def candidates(b: chess.Board, y: chess.Move, line: list[str], fixes=C_ALL) -> list[tuple[int, float, float, float, float]]:
    """The move's candidate effects, as EFFECTS-1 stored them: (input column, static delta, line delta, raw change, raw change at
    the line's end) for every input with |static delta| >= TAU and a raw change, from P0 (F2; on a capture P0's inputs are not
    rounded, as EFFECTS-1 computed them) or P. The deltas pass through float32, as stored."""
    a = b.copy(stack=False)
    a.push(y)
    e = end_board(a, line)
    if "F2" in fixes and b.is_capture(y):
        x0 = np.asarray(K.vector(baseline(b, y)), dtype=np.float64)
    else:
        x0 = _f32(K.vector(b))
    xa, xe = _f32(K.vector(a)), _f32(K.vector(e))
    m, pu = model(), pawn_unit()
    c0, ca, ce = (m.contrib(x[None, :])[0] / pu for x in (x0, xa, xe))
    sign = 1.0 if b.turn == chess.WHITE else -1.0
    ds = (ca - c0) * sign
    dl = (ce - c0) * sign
    raw = xa[:78] - x0[:78]
    raw_end = xe[:78] - x0[:78]
    out = []
    for j in np.flatnonzero((np.abs(ds) >= TAU) & (raw != 0)):
        out.append((int(j), float(np.float32(ds[j])), float(np.float32(dl[j])), float(np.float32(raw[j])),
                    float(np.float32(raw_end[j]))))
    return out


# ---------------------------------------------------------------- the fixes on one move's candidates

def filter_effects(cands, facts: dict, boards, line: list[str], card_says: bool, mover_white: bool, fixes=C_ALL) -> list[dict]:
    """A move's effects that the fixes let through (each with its phrase), largest |static delta| first; lasting by EVAL-0's rule (the
    line delta of the same sign) is a field, not a filter. Moved from EFFECTS-1's `Effects.effects` unchanged (the tools call it).

    cands: the move's candidates, (input column, static delta, line delta, raw change, raw change at the line's end), from the baseline
    the fixes read (P0 with F2, else P); facts: `move_facts`'s; boards: a callable giving (b, y, p0, a); line: the stored line after
    the move; card_says: the ply's card says something (F8); mover_white: the side that moved."""
    f = facts
    if "F2" in fixes and f["promotion"]:
        return []
    if "F6" in fixes and f["mate"]:
        return []
    if "F11" in fixes and f["exchange"]:
        return []
    if "F12" in fixes and f["mated_in_line"]:
        return []
    if "F13" in fixes:
        b, y, p0, a = boards()
        if taken_in_line(a, y, line):
            return []
    out = []
    for j, ds_, dl_, raw_, raw_end_ in cands:
        c = K.NAMES[j // 2]
        fam = K.FAMILY[c]
        side_white = j % 2 == 0
        own = bool(side_white == mover_white)
        up = bool(raw_ > 0)
        ds, dl = ds_, dl_
        lasting = dl != 0 and np.sign(dl) == np.sign(ds)
        e = {"concept": c, "family": fam, "own": own, "up": up, "ds": ds, "dl": dl, "lasting": bool(lasting),
             "raw": raw_, "raw_end": raw_end_}
        if "F7" in fixes and fam not in SIX:
            continue
        conv = PH.CONVENTION[c] * (1 if up else -1) * (1 if own else -1)
        e["agrees"] = bool(np.sign(conv) == np.sign(ds))
        if "F5" in fixes and not e["agrees"]:
            continue
        e["good"] = ds > 0
        if "F1" in fixes and not e["good"]:
            full = (np.sign(e["raw_end"]) == np.sign(e["raw"])) and abs(dl) >= TAU and lasting
            if not full:
                continue
        if c == "shield":
            king_white = side_white
            if "F3" in fixes and not f["shield"][0 if king_white else 1]:
                continue
        if "F9" in fixes and f["king_move"] and own and c in ("shield", "king_open_files"):
            continue
        if "F8" in fixes and fam == "T" and card_says:
            continue
        if "F2" in fixes and fam == "T" and own and f["capture"]:
            b, y, p0, a = boards()
            if not threat_beyond_capturer(c, p0, a, y, up):
                continue
        side = chess.WHITE if side_white else chess.BLACK
        if "F16" in fixes and c == "castled" and own and not up and f["in_check"]:
            continue
        if "F17" in fixes and c == "rook_seventh" and f["king_move"]:
            continue
        if ("F18" in fixes and c == "rook_half_open" and not up) or ("F19" in fixes and c == "backward" and not up):
            b, y, p0, a = boards()
            if count_up("rook_open" if c == "rook_half_open" else "isolated", p0 if "F2" in fixes else b, a, side):
                continue
        ph = phrase(c, own, up, fixes)
        if c == "hanging" and ("F14" in fixes or "F15" in fixes):
            b, y, p0, a = boards()
            squares, pawn = hanging_change(p0 if "F2" in fixes else b, a, y, side, up)
            if "F15" in fixes and own and up and not takes_on(a, line, squares):
                continue
            if "F14" in fixes:
                ph = hanging_phrase(own, up, pawn)
        if c == "king_attackers" and "F22" in fixes and round(abs(e["raw"])) >= 1:
            ph = king_attackers_phrase(own, up, int(round(abs(e["raw"]))))
        if c == "bishop_scope" and "F20" in fixes and own:
            b, y, p0, a = boards()
            if b.piece_type_at(y.from_square) == chess.BISHOP:
                ph = bishop_scope_phrase(own, up)
        if c == "connected" and "F4" in fixes:
            b, y, p0, a = boards()
            files = connected_witness(p0 if "F2" in fixes else b, a, y, side, up, by_file="F21" in fixes)
            if not files:
                continue
            ph = connected_phrase(own, up, files)
        if ph is None:
            continue
        e["phrase"] = ph
        out.append(e)
    out.sort(key=lambda e: -abs(e["ds"]))
    return out
