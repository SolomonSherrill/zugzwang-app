"""EFFECTS-2 B: the new effects and the fixes, read off the board (EVAL.md "EFFECTS-2", "B"). No engine, no data.

"Mover" is the side that played the move; b the board before, a the board after. Material: pawn 1, knight 3, bishop 3, rook 5, queen 9.
SEE (the exchange count): an exact search over legal captures on the square, each side free to stop (decided after B's checker: the
plan's swap list with "pins ignored" let 243 threats, 394 "they can take back" and 41 "wins" be false on the board in round 1, and pins
kept from the starting board still left 63 captures and 4 trade offers false in round 2).
N1 leaves out a target that was already en prise before the move (the mover could take it already: not a threat the move makes;
decided while writing B, before any marking).

New effects (each a function of the boards; each returns a list of (tag, phrase, detail)):
N1 threats the move makes: a new attack on a knight, bishop, rook or queen of theirs that is undefended or worth more than the attacker,
   with FIX-1's trade guard (the mover's capture there wins material, SEE > 0, and did not before the move);
N2 development: in the opening, a knight or bishop leaving its first square, or moving from its first two ranks to its third or further;
N3 attacks on their king: a check, or more of the mover's knights, bishops, rooks and queens on the squares around their king;
N4 captures by the exchange count on the square: "takes back", "wins a", "trades", "takes ... (they can take back)";
N5 defends: a piece of the mover's, attacked after the move, that their capture would win without the move's new defence and not with it;
N6 offers a trade: a queen or rook placed where the like piece of theirs attacks it and the exchange is even both ways.

Fixes of EFFECTS-1's phrases (D's false classes) and wording:
G1 passed pawns: "pushes ... closer" only of a pawn passed on b itself that moved and is still passed; a new passed pawn "makes a passed
   pawn" ("gives them a passed pawn"); every other passed-pawn phrase silent;
G2 the board as it is: for a capture, the concept's raw value moves the same way from b as from the board with the captured piece off;
G3 no cost of a winning move: the line mates them, or the mover's material at the line's end is at least 1 above b's;
G4 a king's own move: the attack-count phrases about the mover's own king silent;
G5 "frees ... backward pawn" silent when the freed pawn is attacked by the other side after the move;
W1 the space phrases say "in the centre" when a changed square is on the d- or e-file;
W2 "develops a piece" named by the moved piece.
"""
from __future__ import annotations

import chess

from zugzwang.core.move_effects import features as F

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
        chess.KING: "king"}
PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
FIRST = {chess.WHITE: {chess.KNIGHT: (chess.B1, chess.G1), chess.BISHOP: (chess.C1, chess.F1)},
         chess.BLACK: {chess.KNIGHT: (chess.B8, chess.G8), chess.BISHOP: (chess.C8, chess.F8)}}


# ---------------------------------------------------------------- the exchange count

def _gain(board: chess.Board, sq: int, forbid: int) -> int | None:
    """The best the side to move gets by capturing on sq with a legal move (each reply free to stop): None with no such capture."""
    target = board.piece_type_at(sq)
    best = None
    for m in board.legal_moves:
        if m.to_square != sq or (m.promotion not in (None, chess.QUEEN)) or chess.BB_SQUARES[m.from_square] & forbid:
            continue
        board.push(m)
        reply = _gain(board, sq, forbid)
        board.pop()
        v = VAL[target] + (VAL[m.promotion] - 1 if m.promotion else 0) - max(0, reply or 0)   # a promotion's new queen counts
        if best is None or v > best:
            best = v
    return best


def see(board: chess.Board, sq: int, side: bool, exclude: int = 0) -> int:
    """What side wins by starting captures on sq: an exact search over legal captures on that square, each recapture free to stop
    (pins, checks and pins that open or close during the exchange all followed). When side is not to move on the board, it is read with
    side to move (the same pieces). 0 when the square is empty, holds the side's own piece, or the side has no legal capture there.
    exclude: squares whose pieces may not capture (they still block lines and stay pinned)."""
    target = board.piece_at(sq)
    if target is None or target.color == side:
        return 0
    b = board.copy(stack=False)
    if b.turn != side:
        b.turn = side
        b.ep_square = None
    g = _gain(b, sq, exclude)
    return 0 if g is None else g


def takeable(board: chess.Board, sq: int, side: bool) -> bool:
    """H1 (C's round 1): side has a legal capture on sq that does not lose material by the exchange count (each side free to stop)."""
    p = board.piece_at(sq)
    if p is None or p.color == side:
        return False
    b = board.copy(stack=False)
    if b.turn != side:
        b.turn = side
        b.ep_square = None
    g = _gain(b, sq, 0)
    return g is not None and g >= 0


def captured_square(b: chess.Board, y: chess.Move) -> int | None:
    if b.is_en_passant(y):
        return chess.square(chess.square_file(y.to_square), chess.square_rank(y.from_square))
    return y.to_square if b.is_capture(y) else None


def material(board: chess.Board, side: bool) -> int:
    return sum(VAL[pt] * len(board.pieces(pt, c)) * (1 if c == side else -1)
               for pt in (chess.PAWN,) + PIECES for c in (chess.WHITE, chess.BLACK))


def _origin(y: chess.Move, s: int) -> int:
    """A square on the board after, mapped to where its piece stood before (the moved piece followed back)."""
    return y.from_square if s == y.to_square else s


def _names(types: list[int]) -> str:
    """'knight', 'knight and rook', 'two knights'; the dearest first."""
    out = []
    for pt in sorted(set(types), key=lambda t: -VAL[t]):
        n = types.count(pt)
        out.append(NAME[pt] if n == 1 else f"{'two' if n == 2 else n} {NAME[pt]}s")
    return " and ".join(out) if len(out) <= 2 else ", ".join(out[:-1]) + " and " + out[-1]


# ---------------------------------------------------------------- N1-N6

def _bases(b: chess.Board, p0: chess.Board | None) -> list[chess.Board]:
    """H2 (C's round 1): the boards "before" is read on: b, and for a capture also b with the captured piece off (EFFECTS-1's rule)."""
    return [b] if p0 is None or p0.board_fen() == b.board_fen() else [b, p0]


def threats(b: chess.Board, y: chess.Move, a: chess.Board, p0: chess.Board | None = None, strict: bool = True) -> list[tuple]:
    """N1: their knights, bishops, rooks and queens newly attacked by the mover (the moved piece or one it uncovered), undefended or worth
    more than a new attacker, where the mover's capture there now wins material (SEE > 0) and did not on the board before.
    C's round 1: new on every board "before" (H2), and the moved piece is no new attacker when they can take it without losing material (H1).
    strict False: without H1 and H2 (B's rule; what EFFECTS-1's like phrases are de-duplicated against, so H1-H2 do not bring them back)."""
    c = b.turn
    bases = _bases(b, p0) if strict else [b]
    targets = []
    for pt in PIECES:
        for t in chess.scan_forward(a.pieces_mask(pt, not c)):
            new = [s for s in chess.scan_forward(a.attackers_mask(c, t))
                   if not any(x.attackers_mask(c, t) & chess.BB_SQUARES[_origin(y, s)] for x in bases)
                   and not (strict and s == y.to_square and takeable(a, s, not c))]
            if not new:
                continue
            undefended = not a.attackers_mask(not c, t)
            dearer = any(VAL[pt] > VAL[a.piece_type_at(s)] for s in new)
            if not (undefended or dearer):
                continue
            if see(a, t, c) <= 0:
                continue                                        # the trade guard: the exchange is at least even for them
            if any(x.piece_at(t) == a.piece_at(t) and see(x, t, c) > 0 for x in bases):
                continue                                        # already en prise before the move: not a threat the move makes
            targets.append((t, pt))
    if not targets:
        return []
    return [("N1", f"threatens their {_names([pt for _, pt in targets])}",
             {"targets": [NAME[pt] for _, pt in targets], "squares": [t for t, _ in targets]})]


def development(b: chess.Board, y: chess.Move, phase: str | None) -> list[tuple]:
    """N2: in the opening, a knight or bishop off its first square, or from its first two ranks to its third rank or further."""
    if phase != "opening" or y.promotion:
        return []
    c = b.turn
    pt = b.piece_type_at(y.from_square)
    if pt not in (chess.KNIGHT, chess.BISHOP):
        return []
    first = y.from_square in FIRST[c][pt]
    forward = F.rel_rank(y.from_square, c) <= 1 and F.rel_rank(y.to_square, c) >= 2
    if not (first or forward):
        return []
    return [("N2", f"develops your {NAME[pt]}", {"piece": NAME[pt], "first_square": first})]


def king_zone_squares(board: chess.Board, side: bool) -> int:
    k = board.king(side)
    return 0 if k is None else chess.BB_KING_ATTACKS[k] | chess.BB_SQUARES[k]


def king_attackers(board: chess.Board, attacker: bool, king_side: bool) -> set[int]:
    """The attacker's knights, bishops, rooks and queens attacking the king's square or a square next to it."""
    zone = king_zone_squares(board, king_side)
    out = set()
    for z in chess.scan_forward(zone):
        for s in chess.scan_forward(board.attackers_mask(attacker, z)):
            if board.piece_type_at(s) in PIECES:
                out.add(s)
    return out


def king_attack(b: chess.Board, y: chess.Move, a: chess.Board, p0: chess.Board | None = None, strict: bool = True) -> list[tuple]:
    """N3: a check, else more of the mover's pieces on the squares around their king than before (the moved piece followed).
    C's round 1: more than on every board "before" (H2), and the moved piece not counted when they can take it without losing material (H1).
    strict False: without H1 and H2 (as threats)."""
    c = b.turn
    if a.is_check():
        return [("N3", "checks their king", {"check": True})]
    befores = [king_attackers(x, c, not c) for x in (_bases(b, p0) if strict else [b])]
    after = {s for s in king_attackers(a, c, not c) if not (strict and s == y.to_square and takeable(a, s, not c))}
    if any(len(after) <= len(bf) for bf in befores):
        return []
    new = [s for s in after if all(_origin(y, s) not in bf for bf in befores)]
    if not new:
        return []
    n = min(len(after) - len(bf) for bf in befores)
    if len(new) == 1:
        return [("N3", f"adds your {NAME[a.piece_type_at(new[0])]} to the attack on their king", {"check": False, "n": 1, "new": new})]
    return [("N3", f"adds {n} pieces to the attack on their king" if n > 1 else "adds a piece to the attack on their king",
             {"check": False, "n": n, "new": sorted(new)})]


def capture(b: chess.Board, y: chess.Move, a: chess.Board, prev_capture_on: str | None) -> list[tuple]:
    """N4: a capture said by the exchange count on its square (promotions silent: material is the card's)."""
    sq = captured_square(b, y)
    if sq is None or y.promotion:
        return []
    c = b.turn
    took = b.piece_type_at(sq)
    mover = b.piece_type_at(y.from_square)
    name = NAME[took]
    if prev_capture_on == chess.square_name(y.to_square):
        return [("N4", f"takes back the {name}", {"kind": "takes back"})]
    gain = VAL[took] - max(0, see(a, y.to_square, not c))
    if gain >= VAL[took]:
        return [("N4", f"wins their {name}" if took == chess.QUEEN else f"wins a {name}",
                 {"kind": "wins", "gain": gain, "piece": name})]
    if gain == 0 and VAL[mover] == VAL[took]:
        ph = f"trades {name}s" if mover == took else f"trades your {NAME[mover]} for their {name}"
        return [("N4", ph, {"kind": "trades", "gain": gain})]
    return [("N4", f"takes their {name} (they can take back)", {"kind": "takes", "gain": gain})]


def defends(b: chess.Board, y: chess.Move, a: chess.Board, p0: chess.Board | None = None, strict: bool = True) -> list[tuple]:
    """N5: a knight, bishop, rook or queen of the mover's (not the moved piece), attacked after the move, that their capture would win
    without the move's new defenders (the moved piece, or a piece it uncovered) and does not win with them.
    C's round 1 (H3): not said when the piece was attacked on the board before the move (any board "before", H2) and their capture did
    not win there: a defence handed from one piece to another, or kept. A defence against an attack the move itself opened is still said
    (his EFFECTS-1 read, F16: "protects queen too"), though markers called two such items misleading. strict False: without H2-H3."""
    c = b.turn
    bases = _bases(b, p0)
    out = []
    for pt in PIECES:
        for s in chess.scan_forward(a.pieces_mask(pt, c)):
            if s == y.to_square or not a.attackers_mask(not c, s):
                continue
            new = 0
            for d in chess.scan_forward(a.attackers_mask(c, s)):
                if not (b.attackers_mask(c, s) & chess.BB_SQUARES[_origin(y, d)]):
                    new |= chess.BB_SQUARES[d]
            if not new:
                continue
            if strict and any(x.piece_at(s) == a.piece_at(s) and x.attackers_mask(not c, s) and see(x, s, not c) <= 0 for x in bases):
                continue                                        # already attacked and safe before the move: nothing protected anew
            if see(a, s, not c) <= 0 < see(a, s, not c, exclude=new):
                out.append((s, pt))
    if not out:
        return []
    return [("N5", f"protects your {_names([pt for _, pt in out])}", {"squares": [s for s, _ in out]})]


def trade_offer(b: chess.Board, y: chess.Move, a: chess.Board) -> list[tuple]:
    """N6: the moved queen or rook faces a like piece of theirs that attacks it, and the exchange is even both ways."""
    c = b.turn
    pt = b.piece_type_at(y.from_square)
    if y.promotion or pt not in (chess.QUEEN, chess.ROOK):
        return []
    t = y.to_square
    for e in chess.scan_forward(a.attackers_mask(not c, t) & a.pieces_mask(pt, not c)):
        if not (a.attackers_mask(c, e) & chess.BB_SQUARES[t]):
            continue
        if see(a, t, not c) <= 0 and see(a, e, c) <= 0:
            return [("N6", f"offers a {NAME[pt]} trade", {"with": chess.square_name(e)})]
    return []


def new_effects(b: chess.Board, y: chess.Move, phase: str | None, prev_capture_on: str | None,
                p0: chess.Board | None = None) -> list[tuple]:
    a = b.copy(stack=False)
    a.push(y)
    return (capture(b, y, a, prev_capture_on) + king_attack(b, y, a, p0) + threats(b, y, a, p0) + defends(b, y, a, p0)
            + trade_offer(b, y, a) + development(b, y, phase))


# ---------------------------------------------------------------- G1-G5, W1, W2

def passed_phrase(b: chess.Board, y: chess.Move, a: chess.Board, own: bool, up: bool) -> str | None:
    """G1: the passed-pawn phrase the board supports, or None (silent)."""
    c = b.turn
    side = c if own else not c
    before, after = set(F.passed(b, side)), set(F.passed(a, side))
    moved_pawn = b.piece_type_at(y.from_square) == chess.PAWN and not y.promotion
    if not up:
        return None
    if own and moved_pawn and y.from_square in before and y.to_square in after:
        return "pushes your passed pawn closer to queening"
    new = [s for s in after if (_origin(y, s) if own else s) not in before]
    if not new:
        return None
    return "makes a passed pawn" if own else "gives them a passed pawn"


def same_way_from_board(concept_value, b: chess.Board, p0: chess.Board, a: chess.Board, side: bool) -> bool:
    """G2: the concept's raw value moves the same way from b as from p0 (the board with the captured piece off)."""
    v_b, v_0, v_a = concept_value(b, side), concept_value(p0, side), concept_value(a, side)
    d_b, d_0 = v_a - v_b, v_a - v_0
    return d_b != 0 and (d_b > 0) == (d_0 > 0)


def winning_line(b: chess.Board, a: chess.Board, line: list[str]) -> bool:
    """G3: the stored line from a mates them, or the mover's material at its end is at least 1 above b's."""
    c = b.turn
    e = a.copy(stack=False)
    for u in line:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in e.legal_moves:
            break
        e.push(m)
    if a.is_checkmate() or (e.is_checkmate() and e.turn != c):
        return True
    return material(e, c) - material(b, c) >= 1


def frees_attacked(b: chess.Board, y: chess.Move, a: chess.Board, side: bool) -> bool:
    """G5: a pawn of the side that stops being backward is attacked by the other side after the move."""
    before = set(F.backward(b, side))
    after = set(F.backward(a, side))
    for s in before:
        t = y.to_square if s == y.from_square else s
        p = a.piece_at(t)
        if p is None or p.piece_type != chess.PAWN or p.color != side or t in after:
            continue
        if a.is_attacked_by(not side, t):
            return True
    return False


def space_phrase(b: chess.Board, a: chess.Board, own: bool, up: bool, old: str) -> str:
    """W1: "... in the centre" when a square the space count changed is on the d- or e-file."""
    c = b.turn
    side = c if own else not c
    changed = set(F.space(b, side)) ^ set(F.space(a, side))
    if not any(chess.square_file(s) in (3, 4) for s in changed):
        return old
    if own:
        return "gains space in the centre" if up else "gives up space in the centre"
    return "gives them space in the centre" if up else "takes space in the centre"


def developed_phrase(b: chess.Board, y: chess.Move, old: str) -> str:
    """W2: "develops your knight / bishop" by the moved piece."""
    pt = b.piece_type_at(y.from_square)
    return f"develops your {NAME[pt]}" if pt in (chess.KNIGHT, chess.BISHOP) else old
