"""CONCEPTS-0 B: the new detectors (EXPLANATIONS.md "CONCEPTS-0", V), and the study's whole list of concepts. No engine.

Each detector is f(board, side) -> (value, items), EVAL-0's shape (zugzwang/core/move_effects/concepts.py): the value is what the
models read, the items are the squares, pieces or files it counts. Unless a definition says otherwise the value is the number of items.
Attacks are as the pieces stand (blocked by any piece, pins ignored) unless a definition says otherwise. DEFS holds each definition in
the words the markers are given.
"""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from zugzwang.core.move_effects import concepts as K  # noqa: E402
from zugzwang.core.move_effects import features as F  # noqa: E402

W, B = chess.WHITE, chess.BLACK
N_, B_, R_, Q_ = chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN
CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)
LONG = {chess.D4: (chess.D4, chess.E5), chess.E4: (chess.E4, chess.D5)}
DIAGS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
Result = tuple[float, list]


def _sq(f: int, r: int) -> int | None:
    return chess.square(f, r) if 0 <= f <= 7 and 0 <= r <= 7 else None


def _step(c: bool) -> int:
    return 1 if c == W else -1


def _heavy(b: chess.Board, c: bool) -> int:
    return b.pieces_mask(R_, c) | b.pieces_mask(Q_, c)


def endgame(b: chess.Board) -> bool:
    """Both sides together have at most six knights, bishops, rooks and queens."""
    n = sum(chess.popcount(b.pieces_mask(pt, c)) for pt in (N_, B_, R_, Q_) for c in (W, B))
    return n <= 6


# ---------------------------------------------------------------- the king

def king_diagonals(b: chess.Board, c: bool) -> Result:
    k = b.king(c)
    items = []
    if k is None:
        return 0, items
    colour = chess.BB_LIGHT_SQUARES if chess.BB_SQUARES[k] & chess.BB_LIGHT_SQUARES else chess.BB_DARK_SQUARES
    if not (b.pieces_mask(B_, not c) | b.pieces_mask(Q_, not c)) & colour and not b.pieces_mask(Q_, not c):
        return 0, items
    for df, dr in DIAGS:
        f, r = chess.square_file(k) + df, chess.square_rank(k) + dr
        run = []
        while (s := _sq(f, r)) is not None:
            if b.piece_type_at(s) == chess.PAWN:
                break
            run.append(s)
            f, r = f + df, r + dr
        if len(run) >= 3:
            items.append((k, run[-1]))
    return len(items), items


def pawn_storm(b: chess.Board, c: bool) -> Result:
    """Counted against the side whose king it is."""
    k = b.king(c)
    if k is None or F.rel_rank(k, c) > 1:
        return 0, []
    kf = chess.square_file(k)
    out = [p for p in chess.scan_forward(b.pieces_mask(chess.PAWN, not c))
           if abs(chess.square_file(p) - kf) <= 1 and 2 <= F.rel_rank(p, c) <= 4 and F.rel_rank(p, c) > F.rel_rank(k, c)]
    return len(out), out


def safe_checks(b: chess.Board, c: bool) -> Result:
    k = b.king(not c)
    out = []
    if k is None:
        return 0, out
    for pt in (N_, B_, R_, Q_):
        for s in chess.scan_forward(b.pieces_mask(pt, c)):
            for d in chess.scan_forward(b.attacks_mask(s) & ~b.occupied_co[c]):
                if d == k:
                    continue
                occ = (b.occupied & ~chess.BB_SQUARES[s]) | chess.BB_SQUARES[d]
                if b.attackers_mask(not c, d, b.occupied & ~chess.BB_SQUARES[s]) & ~chess.BB_SQUARES[d]:
                    continue
                if pt == N_:
                    hit = chess.BB_KNIGHT_ATTACKS[d]
                else:
                    hit = 0
                    if pt in (B_, Q_):
                        hit |= chess.BB_DIAG_ATTACKS[d][chess.BB_DIAG_MASKS[d] & occ]
                    if pt in (R_, Q_):
                        hit |= chess.BB_RANK_ATTACKS[d][chess.BB_RANK_MASKS[d] & occ] | chess.BB_FILE_ATTACKS[d][chess.BB_FILE_MASKS[d] & occ]
                if hit & chess.BB_SQUARES[k]:
                    out.append((s, d))
    return len(out), out


def colour_holes(b: chess.Board, c: bool) -> Result:
    k = b.king(c)
    if k is None:
        return 0, []
    own = b.pieces_mask(chess.PAWN, c)
    out = []
    for light in (True, False):
        mask = chess.BB_LIGHT_SQUARES if light else chess.BB_DARK_SQUARES
        if b.pieces_mask(B_, c) & mask or not b.pieces_mask(B_, not c) & mask:
            continue
        for s in chess.scan_forward(F.king_zone(b, c) & mask & ~chess.BB_SQUARES[k] & ~own):
            if not chess.BB_PAWN_ATTACKS[not c][s] & own:
                out.append(s)
    return len(out), sorted(out)


def king_active(b: chess.Board, c: bool) -> Result:
    k = b.king(c)
    if k is None or not endgame(b):
        return 0, []
    d = min(chess.square_distance(k, s) for s in CENTRE)
    return 3 - d, ([k] if d < 3 else [])


def king_escort(b: chess.Board, c: bool) -> Result:
    k, ek = b.king(c), b.king(not c)
    if k is None or ek is None or not endgame(b):
        return 0, []
    out = []
    for p in F.passed(b, c):
        stop = p + 8 * _step(c)
        if chess.square_distance(k, stop) < chess.square_distance(ek, stop):
            out.append(p)
    return len(out), out


# ---------------------------------------------------------------- pawns

def chain(b: chess.Board, c: bool) -> Result:
    own = b.pieces_mask(chess.PAWN, c)
    out = [p for p in chess.scan_forward(own) if chess.BB_PAWN_ATTACKS[not c][p] & own]
    return len(out), out


def tension(b: chess.Board, c: bool) -> Result:
    enemy = b.pieces_mask(chess.PAWN, not c)
    items = [(p, t) for p in chess.scan_forward(b.pieces_mask(chess.PAWN, c)) for t in chess.scan_forward(chess.BB_PAWN_ATTACKS[c][p] & enemy)]
    return len(items), items


def _pushes(b: chess.Board, c: bool, p: int) -> list[int]:
    d = 8 * _step(c)
    out = []
    one = p + d
    if 0 <= one < 64 and not b.occupied & chess.BB_SQUARES[one]:
        out.append(one)
        two = p + 2 * d
        if F.rel_rank(p, c) == 1 and not b.occupied & chess.BB_SQUARES[two]:
            out.append(two)
    return out


def pawn_break(b: chess.Board, c: bool) -> Result:
    enemy = b.pieces_mask(chess.PAWN, not c)
    items = []
    for p in chess.scan_forward(b.pieces_mask(chess.PAWN, c)):
        for d in _pushes(b, c, p):
            if not chess.BB_PAWN_ATTACKS[c][d] & enemy:
                continue
            occ = b.occupied & ~chess.BB_SQUARES[p]
            att = chess.popcount(b.attackers_mask(not c, d, occ))
            dfn = chess.popcount(b.attackers_mask(c, d, occ) & ~chess.BB_SQUARES[p])
            if att <= dfn:
                items.append((p, d))
    return len(items), items


WINGS = (("queenside", (0, 1, 2)), ("kingside", (5, 6, 7)))


def majority(b: chess.Board, c: bool) -> Result:
    out = []
    for name, files in WINGS:
        m = sum(chess.BB_FILES[f] for f in files)
        if chess.popcount(b.pieces_mask(chess.PAWN, c) & m) > chess.popcount(b.pieces_mask(chess.PAWN, not c) & m):
            out.append(name)
    return len(out), out


def passer_blocked(b: chess.Board, c: bool) -> Result:
    """Counted against the side whose pawns they are."""
    out = [p for p in F.passed(b, c) if b.piece_at(p + 8 * _step(c)) is not None and b.color_at(p + 8 * _step(c)) != c]
    return len(out), out


def rook_behind_passer(b: chess.Board, c: bool) -> Result:
    items = []
    for p in F.passed(b, c):
        s = p - 8 * _step(c)
        while 0 <= s < 64:
            if b.occupied & chess.BB_SQUARES[s]:
                if chess.BB_SQUARES[s] & b.pieces_mask(R_, c):
                    items.append((s, p))
                break
            s -= 8 * _step(c)
    return len(items), items


def weak_pawn_hit(b: chess.Board, c: bool) -> Result:
    """Counted against the side whose pawns they are."""
    pieces = sum(b.pieces_mask(pt, not c) for pt in (N_, B_, R_, Q_, chess.KING))
    weak = sorted(set(F.isolated(b, c)) | set(F.backward(b, c)))
    out = [p for p in weak if b.attackers_mask(not c, p) & pieces]
    return len(out), out


def centre_pawns(b: chess.Board, c: bool) -> Result:
    out = [s for s in CENTRE if b.pieces_mask(chess.PAWN, c) & chess.BB_SQUARES[s]]
    return len(out), out


# ---------------------------------------------------------------- pieces and lines

def _outpost_square(b: chess.Board, c: bool, s: int) -> bool:
    if F.rel_rank(s, c) not in (3, 4, 5):
        return False
    f = chess.square_file(s)
    enemy = b.pieces_mask(chess.PAWN, not c)
    for e in chess.scan_forward(enemy):
        if abs(chess.square_file(e) - f) == 1 and F.rel_rank(e, c) > F.rel_rank(s, c):
            return False
    return bool(chess.BB_PAWN_ATTACKS[not c][s] & b.pieces_mask(chess.PAWN, c))


def outpost_ready(b: chess.Board, c: bool) -> Result:
    items = []
    for pt in (N_, B_):
        for s in chess.scan_forward(b.pieces_mask(pt, c)):
            if _outpost_square(b, c, s):
                continue
            for d in F.safe_moves(b, s):
                if not b.occupied & chess.BB_SQUARES[d] and _outpost_square(b, c, d):
                    items.append((s, d))
    return len(items), items


def long_diagonal(b: chess.Board, c: bool) -> Result:
    pawns = b.pieces_mask(chess.PAWN, W) | b.pieces_mask(chess.PAWN, B)
    out = []
    for s in chess.scan_forward(b.pieces_mask(B_, c)):
        f, r = chess.square_file(s), chess.square_rank(s)
        mid = LONG[chess.D4] if f == r else LONG[chess.E4] if f + r == 7 else None
        if mid and not any(chess.BB_SQUARES[m] & pawns for m in mid):
            out.append(s)
    return len(out), out


def battery(b: chess.Board, c: bool) -> Result:
    own = b.pieces_mask(chess.PAWN, c)
    out = []
    for f in range(8):
        fm = chess.BB_FILES[f]
        if own & fm:
            continue
        on = sorted(chess.scan_forward(_heavy(b, c) & fm))
        if any(not b.occupied & chess.between(x, y) for x, y in zip(on, on[1:])):
            out.append(f)
    return len(out), out


def rooks_connected(b: chess.Board, c: bool) -> Result:
    rooks = list(chess.scan_forward(b.pieces_mask(R_, c)))
    items = [(x, y) for i, x in enumerate(rooks) for y in rooks[i + 1:] if b.attacks_mask(x) & chess.BB_SQUARES[y]]
    return (1 if items else 0), items


def overloaded(b: chess.Board, c: bool) -> Result:
    """Counted against the side whose piece it is."""
    sole: dict[int, list[int]] = {}
    for s in chess.scan_forward(b.occupied_co[c] & ~b.pieces_mask(chess.KING, c)):
        if not b.attackers_mask(not c, s):
            continue
        d = b.attackers_mask(c, s)
        if chess.popcount(d) == 1:
            sole.setdefault(chess.lsb(d), []).append(s)
    out = [(k, t) for k, v in sorted(sole.items()) if len(v) >= 2 for t in v]
    return len({k for k, _ in out}), out


def pinned(b: chess.Board, c: bool) -> Result:
    """Counted against the side whose pieces they are."""
    k = b.king(c)
    out = [s for s in chess.scan_forward(b.occupied_co[c]) if s != k and b.is_pinned(c, s)]
    return len(out), out


def entry(b: chess.Board, c: bool) -> Result:
    items = set()
    for pt in (N_, B_, R_, Q_):
        for s in chess.scan_forward(b.pieces_mask(pt, c)):
            for d in F.safe_moves(b, s):
                if F.rel_rank(d, c) >= 4 and not b.occupied & chess.BB_SQUARES[d]:
                    items.add(d)
    out = sorted(items)
    return len(out), out


def _feat(name: str):
    fn = F.FUNCS[name]

    def f(b: chess.Board, c: bool) -> Result:
        items = fn(b, c)
        return len(items), items
    f.__name__ = name
    return f


SAFE = ("a safe move is a move (pins ignored) to an empty or enemy-occupied square not attacked by an enemy pawn and not attacked by an enemy piece of "
        "lower value than the moving piece, with every piece on its present square; values pawn 1, knight 3, bishop 3, rook 5, queen 9, king 100")
ENDG = "both sides together have at most six knights, bishops, rooks and queens"

#: name -> (function, what the items are, the definition as the markers read it)
NEW: dict[str, tuple] = {
    "king_diagonals": (king_diagonals, "king -> the last square of each open diagonal",
        "of the four diagonals starting next to the side's king, those whose first three squares or more exist and hold no pawn of either colour (pieces other "
        "than pawns do not close a diagonal; each is followed to the last square before a pawn or the edge). Counted only when the enemy has a queen, or a "
        "bishop on the king's square colour; otherwise 0"),
    "pawn_storm": (pawn_storm, "the enemy pawns",
        "the ENEMY pawns on the king's file or the files either side of it that stand on the side's 3rd, 4th or 5th rank and in front of the king. "
        "Counted only when the side's king is on the side's 1st or 2nd rank; otherwise 0"),
    "safe_checks": (safe_checks, "from -> to",
        "the moves (pins and whose turn it is ignored) of the side's knights, bishops, rooks and queens to an empty or enemy-occupied square from which the moved piece "
        "itself would attack the enemy king, where no enemy piece, pawn or king attacks that square once the moving piece has left its own square"),
    "colour_holes": (colour_holes, "the squares",
        "for each square colour on which the side has no bishop and the enemy has one: the squares of that colour in the side's king zone (the squares next to the "
        "king and the three squares two ranks in front of it on the king's file and the files either side), not holding a pawn of the side and not "
        "attacked by a pawn of the side. 0 when no colour qualifies"),
    "king_active": (king_active, "the king's square",
        f"only when {ENDG} (otherwise 0): 3 minus the king's distance in king moves to the nearest of d4, e4, d5, e5 (3 on one of them, 0 when three moves away). "
        "The king's square is listed when the value is above 0"),
    "king_escort": (king_escort, "the passed pawns",
        f"only when {ENDG} (otherwise 0): the side's passed pawns (no enemy pawn ahead on the same or an adjacent file) where the side's king is strictly nearer, in "
        "king moves, to the square directly in front of the pawn than the enemy king is"),
    "chain": (chain, "the defended pawns", "the side's pawns that are defended by another pawn of the side"),
    "tension": (tension, "attacker -> target", "each pair of a pawn of the side and an enemy pawn that it attacks diagonally (en passant not counted)"),
    "pawn_break": (pawn_break, "from -> to",
        "the side's possible pawn advances (one square, or two from the starting rank, over empty squares; whose turn it is ignored) to a square from which the pawn would "
        "attack an enemy pawn, where the enemy pieces, pawns and king attacking the arrival square are no more numerous than the side's own "
        "attackers of it (the pawn itself is lifted off the board for both counts)"),
    "majority": (majority, "the wings", "of the two wings, queenside (files a, b, c) and kingside (files f, g, h), those where the side has more pawns than the enemy"),
    "passer_blocked": (passer_blocked, "the passed pawns",
        "the side's passed pawns (no enemy pawn ahead on the same or an adjacent file) with an ENEMY piece or king on the square directly in front"),
    "rook_behind_passer": (rook_behind_passer, "rook -> pawn",
        "each pair of a rook of the side and a passed pawn of the side (no enemy pawn ahead on the same or an adjacent file) where the rook is on the pawn's file "
        "behind it (nearer the side's own back rank) with nothing between them"),
    "weak_pawn_hit": (weak_pawn_hit, "the pawns",
        "the side's weak pawns attacked by at least one enemy knight, bishop, rook, queen or king. Weak: isolated (no pawn of the side on an adjacent file), or backward (not "
        "isolated, no pawn of the side on an adjacent file level with it or behind it, and the square in front holds an enemy pawn or is attacked by one)"),
    "centre_pawns": (centre_pawns, "the squares", "the side's pawns standing on d4, e4, d5 or e5"),
    "outpost_ready": (outpost_ready, "piece -> square",
        "each pair of a knight or bishop of the side and an empty square it can reach in one safe move (" + SAFE + "), where the square is an outpost: on the side's 4th, "
        "5th or 6th rank, defended by a pawn of the side, with no enemy pawn on an adjacent file further up the board. A piece already standing on such an outpost is not counted"),
    "long_diagonal": (long_diagonal, "the bishops",
        "the side's bishops standing on the a1-h8 diagonal with no pawn of either colour on d4 or e5, or on the h1-a8 diagonal with no pawn of either colour on e4 or d5"),
    "battery": (battery, "the files",
        "the files with no pawn of the side on which two rooks or a rook and a queen (or two queens) of the side stand with nothing between them"),
    "rooks_connected": (rooks_connected, "rook -> rook", "1 when two rooks of the side defend each other (same rank or file, nothing between), else 0"),
    "overloaded": (overloaded, "defender -> each man it alone defends",
        "the side's men (king included) that are the ONLY defender of two or more of the side's attacked men. Attacked: an enemy man attacks it. The king itself is never "
        "a man to be defended. The value is the number of such defenders, the list gives each with every attacked man it alone defends"),
    "pinned": (pinned, "the pinned men", "the side's pieces and pawns pinned to their own king by an enemy bishop, rook or queen (an absolute pin)"),
    "entry": (entry, "the squares",
        "the empty squares on the side's 5th to 8th ranks that at least one knight, bishop, rook or queen of the side can reach in one safe move (whose turn it is ignored; " + SAFE + ")"),
}

#: POS-1's features EVAL-0's list lacks: L1 passed there, read again here only by L2/L3 and the fit
OLD_EXTRA = {"hanging_pawns": _feat("hanging_pawns"), "open_file_held": _feat("open_file_held"), "half_open_file_held": _feat("half_open_file_held")}
CONTROLS = {n: _feat(n) for n in ("ctrl_light_parity", "ctrl_file_sum_mod3", "ctrl_king_light")}
MATERIAL = ("pawns", "knights", "bishops", "rooks", "queens")
OLD39 = {n: f for n, _, f in K.CONCEPTS if n not in MATERIAL}

#: every concept of the study, in the order ties are broken by
FUNCS = {**OLD39, **OLD_EXTRA, **{n: v[0] for n, v in NEW.items()}}
NAMES = list(FUNCS)
#: more of it is worse for the side it belongs to
HARM = frozenset({"isolated", "doubled", "backward", "islands", "hanging_pawns", "bad_bishop", "restricted", "king_open_files", "king_attackers", "zone_attacked", "king_stuck",
                  "loose", "hanging", "attacked_by_lesser", "holes", "king_diagonals", "pawn_storm", "colour_holes", "passer_blocked", "weak_pawn_hit",
                  "overloaded", "pinned"})


def net(b: chess.Board, c: bool, names=NAMES) -> list[float]:
    """Each concept's value for the side less the opponent's."""
    return [float(FUNCS[n](b, c)[0]) - float(FUNCS[n](b, not c)[0]) for n in names]


def describe(name: str, items: list) -> str:
    """The items in plain squares, for the markers."""
    if not items:
        return "none"
    if name in ("battery", "open_file_held", "half_open_file_held"):
        return ", ".join(chess.FILE_NAMES[f] + "-file" for f in items)
    if name == "majority":
        return ", ".join(items)
    if name in OLD39:
        return K.describe(name, items)
    if isinstance(items[0], tuple):
        return ", ".join("->".join(chess.square_name(s) for s in t) for t in items)
    return ", ".join(chess.square_name(s) for s in items)
