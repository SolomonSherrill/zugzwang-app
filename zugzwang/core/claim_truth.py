"""EXPLAIN-FIX (owner, 2026-12-26; EXPLANATIONS.md "EXPLAIN-FIX", F1-F9): is a sentence's claim true on the stored line? No engine.

One reader for every sentence that names a gain, a threat or a mate. A stored line is replayed once (`replay`), each unit followed
from the square it stood on, and the balance read as `pv_reading` reads it: after the winning side's own moves, and at the *settled
end* (the balance plus the best static exchange the side to move then has).

- *kept*: the least of those from the capture named on, less a base. A win is said only where kept is `enough` for the unit (F2).
- *end*: the settled end, less the base. Where it shows the line wins something `bigger`, the named gain is not the line's (F3).
- the *base* is the board before the move, or before the other side's capture where that capture is what is being taken back, so that
  a recapture or a trade is no win.

Every test here only silences a sentence or names what the same line proves; the callers say which. Read where a sentence is rendered,
never by the classifier: labels do not depend on this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping, Sequence

import chess

from .explain import see
from .pv_reading import VALUE, _best_capture_gain, balance

#: F3: a line that ends this much (pawns) above the unit named wins something bigger than it.
LARGER = 2.0
#: The undo: False, and the rule sentences, the engine line's claim and the game report's reading of them are as before EXPLAIN-FIX (the
#: parries have `PARRIES`, the effects' "F2" switch, and `why_now.rules.MATE_NEEDS`/`LINE_KEEPS` theirs).
CHECKS = True
#: The undo of the parries' checks (F6, F7): False, and they are as before EXPLAIN-FIX.
PARRIES = True
#: F2: a gain given back counts within this many of the winning side's own moves, the capture's among them (half A, 2026-12-26: his cases
#: "Bd7 would have saved the bishop" and "g2+ forks the rook and bishop", whose lines give material up again much later, stand).
KEEP_MOVES = 4
BARE_KING = "a bare king against mating material"
EPS = 0.05


@dataclass(frozen=True)
class Capture:
    i: int              # index of the capturing half-move
    side: bool          # who captures
    unit: int           # the square the captured unit stood on at the line's start
    square: int         # where it is captured
    piece: int          # its type now


@dataclass(frozen=True)
class Replay:
    boards: tuple[chess.Board, ...]      # boards[i]: before half-move i; the last one is the end
    moves: tuple[chess.Move, ...]
    captures: tuple[Capture, ...]
    white: tuple[float, ...]             # White's balance on boards[i]
    settled: float                       # White's settled balance at the end
    winner: bool | None                  # who mates at the end

    def bal(self, i: int, side: bool) -> float:
        return self.white[i] if side else -self.white[i]

    def end(self, side: bool, base: float) -> float:
        return (self.settled if side else -self.settled) - base

    def pawn_kept(self, side: bool, frm: int, base: float) -> float:
        """`kept` for a pawn, read to the line's last move: a gambit pawn comes back late (EXPLAIN-MAP item 6: ...dxc4, regained by Nxg5)."""
        own = [self.bal(j + 1, side) - base for j in range(frm, len(self.moves)) if self.boards[j].turn == side]
        own.append(min(self.end(side, base), self.bal(len(self.moves), side) - base))
        return min([max(p, q) for p, q in zip(own, own[1:])] + [own[-1]])

    def keeps(self, side: bool, frm: int, base: float, worth: float) -> bool:
        """F2: `side` keeps `enough` of a unit worth *worth* taken at half-move *frm*."""
        got = self.kept(side, frm, base) if worth >= 3 else self.pawn_kept(side, frm, base)
        return got >= enough(worth) - EPS

    def kept(self, side: bool, frm: int, base: float) -> float:
        """The least `side` stays ahead of *base* over its `KEEP_MOVES` own moves from the capture at half-move *frm* on: a low that the
        next own move mends is an exchange under way, not a gain given back. Where the line stops inside them, its settled end too."""
        own = [self.bal(j + 1, side) - base for j in range(frm, len(self.moves)) if self.boards[j].turn == side]
        if len(own) < KEEP_MOVES:
            own.append(self.end(side, base))
        own = own[:KEEP_MOVES]
        return min([max(p, q) for p, q in zip(own, own[1:])] + ([own[-1]] if len(own) < KEEP_MOVES or len(own) == 1 else []))

    def taken(self, unit: int, by: bool, frm: int = 0) -> Capture | None:
        """The capture of the unit that stood on *unit* at the start, by *by*."""
        return next((c for c in self.captures if c.unit == unit and c.side == by and c.i >= frm), None)


@lru_cache(maxsize=512)
def _replay(fen: str, ucis: tuple[str, ...]) -> Replay:
    b = chess.Board(fen)
    boards, moves, caps = [b.copy(stack=False)], [], []
    where = {s: s for s in chess.scan_forward(b.occupied)}           # square now -> square at the start
    for i, u in enumerate(ucis):
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        if b.is_capture(m):
            s = chess.square(chess.square_file(m.to_square), chess.square_rank(m.from_square)) if b.is_en_passant(m) else m.to_square
            caps.append(Capture(i, b.turn, where.pop(s), s, b.piece_type_at(s) or chess.PAWN))
        if b.is_castling(m):
            r = chess.square_rank(m.from_square)
            ks = chess.square_file(m.to_square) > chess.square_file(m.from_square)
            king, rook = where.pop(m.from_square), where.pop(chess.square(7 if ks else 0, r))
            where[chess.square(6 if ks else 2, r)], where[chess.square(5 if ks else 3, r)] = king, rook
        else:
            where[m.to_square] = where.pop(m.from_square)
        b.push(m)
        moves.append(m)
        boards.append(b.copy(stack=False))
    settled = balance(b, chess.WHITE)
    if any(b.legal_moves):
        g = _best_capture_gain(b)
        settled += g if b.turn == chess.WHITE else -g
    return Replay(tuple(boards), tuple(moves), tuple(caps), tuple(balance(x, chess.WHITE) for x in boards), settled,
                  (not b.turn) if b.is_checkmate() else None)


def replay(fen: str, ucis: Sequence[str]) -> Replay:
    return _replay(fen, tuple(ucis))


def value(piece: int) -> float:
    return VALUE[piece]


def enough(worth: float) -> float:
    """F2: the least the line must keep for a unit worth *worth* to be called won: a pawn whole, a piece less at most a pawn (recorded
    required cases need it: "drops the bishop" where the opponent's pawn falls on the way; half A, 2026-12-26)."""
    return worth - 1 if worth >= 3 else worth


def bigger(r: Replay, side: bool, excess: float, named: float) -> bool:
    """F3: the line wins something bigger than the unit worth *named*: it ends `LARGER` or more above it and, for a piece named, wins a
    dearer unit net of the same units given. (Two pawns or a second knight falling later do not make the queen or the knight the wrong
    name; the four false items of class 1 all named a pawn.)"""
    if excess < LARGER - EPS:
        return False
    if named < 3:
        return True
    net: dict[int, int] = {}
    for c in r.captures:
        net[c.piece] = net.get(c.piece, 0) + (1 if c.side == side else -1)
    return any(n > 0 and value(p) > named + 0.5 for p, n in net.items())


def base_against(rows: Mapping[int, Mapping] | None, ply: int | None, board: chess.Board, move: chess.Move) -> float:
    """The *other* side's balance to count what it takes after `move` from: before the move, which may have taken something itself, or,
    where the move only took back, before the capture it answered (that exchange is even, and what falls next is a loss)."""
    return -base_before(rows, ply, board, move, far=False)


def base_before(rows: Mapping[int, Mapping] | None, ply: int | None, board: chess.Board, move: chess.Move, far: bool = True) -> float:
    """The mover's balance to count the capture `move`'s gain from (F2): the board before it, or the one before the run of captures it ends
    where the mover stood better there (taking back is no win, on that square or another: round 1 of the markers), a check and its answer
    in between not ending the run (round 2). Not *far*: only a capture on the square `move` captures on."""
    side = board.turn
    now = balance(board, side)
    if rows is None or ply is None or not board.is_capture(move):
        return now
    base, p = now, ply - 1
    while (prev := rows.get(p)) is not None and prev["played_uci"]:
        pb = chess.Board(prev["fen_before"])
        try:
            pm = chess.Move.from_uci(prev["played_uci"])
        except ValueError:
            break
        if pm not in pb.legal_moves:
            break
        if not pb.is_capture(pm):
            if far and pb.is_check() and rows.get(p - 1) is not None:
                p -= 2
                continue
            break
        if not far:
            return balance(pb, side) if pm.to_square == move.to_square else now
        base, p = balance(pb, side), p - 1
    return max(now, base)


def same_line_after_a_pass(fen: str, played: str, line: Sequence[str], n: int) -> bool:
    """F15 (round 1 of the markers, 2026-12-26): the first *n* half-moves of the other side's stored line after *played* are playable had
    the mover passed instead, and take the same pieces on the same squares: what they win was there before the move, which only did not
    stop it."""
    b = chess.Board(fen)
    if b.is_check():
        return False
    b.push(chess.Move.null())
    r = _replay(b.fen(), tuple(line[:n]))
    after = _replay(fen, (played, *line[:n]))
    if not n or len(r.moves) != n or len(after.moves) != n + 1:
        return False
    took = [(c.i, c.square, c.piece) for c in r.captures]
    return took == [(c.i - 1, c.square, c.piece) for c in after.captures if c.i > 0] and r.winner == after.winner


def was_there(fen: str, played: str, line: Sequence[str], n: int) -> bool:
    """F15: what the other side's stored *line* (its first *n* half-moves) wins after *played* was there before it, which only did not stop
    it: the whole line plays the same after a pass (`same_line_after_a_pass`); or its first move, a capture, does: the same piece taken, a
    check or not as after the move, the exchange on that square no worse. For a mate: there was a mate in one; or the line's first move mated
    in two against every reply; or, for a longer one, the line plays the same with no new reply on it (`no_new_reply`)."""
    b = chess.Board(fen)
    if b.is_check() or not line:
        return False
    a = b.copy(stack=False)
    a.push(chess.Move.from_uci(played))
    b.push(chess.Move.null())
    m = chess.Move.from_uci(line[0])
    if _replay(fen, (played, *line[:n])).winner is not None:
        if mate_in_one(b) or n < 3:                      # a mate in one: only one there makes it "does not stop" (the checker, round 3)
            return mate_in_one(b)
        return mates_in_two(b, m) if n == 3 else no_new_reply(fen, played, line, n)
    if m not in b.legal_moves or b.is_capture(m) != a.is_capture(m) or b.piece_at(m.to_square) != a.piece_at(m.to_square):
        return False
    if (a.gives_check(m) and not b.gives_check(m)) or see(b, m) < see(a, m) - EPS:
        return False                                     # the move made it a check, or took a guard away: that is its doing
    return a.is_capture(m) or same_line_after_a_pass(fen, played, line, n)


def no_new_reply(fen: str, played: str, line: Sequence[str], n: int) -> bool:
    """The first *n* half-moves of the stored mating line play the same after a pass, each check a check there too, and the defender has on
    it no reply they lack after *played*. Not a proof (the checker found 2 of the 32 it could test false; round 5's markers 7 of 7 true)."""
    p, a = chess.Board(fen), chess.Board(fen)
    if p.is_check():
        return False
    p.push(chess.Move.null())
    a.push(chess.Move.from_uci(played))
    for i, u in enumerate(line[:n]):
        m = chess.Move.from_uci(u)
        if m not in p.legal_moves or m not in a.legal_moves or (i % 2 == 0 and p.gives_check(m) != a.gives_check(m)):
            return False
        p.push(m)
        a.push(m)
        if i % 2 == 0 and {x.uci() for x in p.legal_moves} - {x.uci() for x in a.legal_moves}:
            return False
    return True


def mate_unproved(fen: str, played: str, line: Sequence[str], n: int) -> str | None:
    """A mate in three or more whose line plays the same after a pass, but with a reply the move took away: round 5's markers found it there
    before the move about as often as not, so neither "allows" nor "does not stop" can be trusted. Why it is silent, or None."""
    if n > 3 and _replay(fen, (played, *line[:n])).winner is not None and same_line_after_a_pass(fen, played, line, n) \
            and not was_there(fen, played, line, n):
        return "the mate may have been there before the move"
    return None


def mate_in_one(b: chess.Board) -> bool:
    return any(b.gives_check(x) and _mates(b, x) for x in b.legal_moves)


def mates_in_two(b: chess.Board, m: chess.Move) -> bool:
    """*m* mates, or every reply to it is mated at once (each legal move tried; the checker, 2026-12-26: a stored line that can still be
    played after a pass need not be forced there)."""
    if m not in b.legal_moves:
        return False
    a = b.copy(stack=False)
    a.push(m)
    if not any(a.legal_moves):
        return a.is_checkmate()
    for r in a.legal_moves:
        c = a.copy(stack=False)
        c.push(r)
        if not mate_in_one(c):
            return False
    return True


def _mates(b: chess.Board, m: chess.Move) -> bool:
    c = b.copy(stack=False)
    c.push(m)
    return c.is_checkmate()


#: EXPLAIN-FIX-2 (owner, 2026-12-26; EXPLANATIONS.md "EXPLAIN-FIX-2", X3-X8). The undo: False, and the checks silence as EXPLAIN-FIX built them.
REWORD = True


def mate_words(fen: str, played: str, line: Sequence[str], moves: int, best: str | None = None) -> str:
    """X7: "allows" only for a mate in one that was not there before the move and that the best move avoids; "does not stop" where it was
    there (`was_there`) and could be met, so not with a bare king (round 1 of the markers); else "now": "White now mates in 3" is true whether or not an earlier mate was there."""
    b = chess.Board(fen)
    if not bare_king(b, b.turn) and (_replay(fen, (played, *line[:2 * moves - 1])).winner is not None and was_there(fen, played, line, 2 * moves - 1)):
        return "does not stop"
    return "allows" if moves == 1 and best != played and any(b.legal_moves) and len(list(b.legal_moves)) > 1 else "now"


def loose_before(fen: str, unit: int, by: bool) -> bool:
    """X5: the unit on *unit* could be won by *by* already before the move, had the mover passed (by the static exchange), or the mover was in
    check, where no pass can be tried: "allows" may be the wrong word."""
    b = chess.Board(fen)
    pc = b.piece_at(unit)
    if b.is_check() or pc is None:
        return True
    b.push(chess.Move.null())
    worth = value(pc.piece_type)
    return b.turn == by and any(m.to_square == unit and see(b, m) >= enough(worth) - EPS for m in b.generate_legal_captures())


def says_piece(claim) -> bool:
    """The claim names a knight, bishop, rook or queen won, not only pawns."""
    return any(p.lower() in "nbrq" for p in claim.took)


def same_units(best: Replay, played: Replay, side: bool, upto: int) -> bool:
    """X8: every unit *side* takes and keeps in the played line's first *upto* half-moves falls to it on the best line too."""
    units = [c.unit for c in played.captures if c.side == side and 1 <= c.i <= upto and value(c.piece) >= 1]
    return bool(units) and all(best.taken(u, side) is not None for u in units)


def cost_it(best: Replay, side: bool, worth: float) -> bool:
    """The move lost the thing said (*worth*), not the position: on the best line the other *side* does not win half of it or more from the
    board before the move (round 2: "drops the knight" where the best move loses it too)."""
    if len(best.moves) < 4 or best.winner is not None:
        return True
    return best.end(side, best.bal(0, side)) < worth / 2 - EPS


def soon_takes(played: Replay | None, unit: int, side: bool) -> bool:
    """F8: the move played takes the unit on *unit* itself, or on *side*'s next move (round 2: 26.e7+ Bxe7 27.Bxa7)."""
    cap = played.taken(unit, side) if played is not None else None
    return cap is not None and cap.i <= 2


def misses(best: Replay, played: Replay | None, side: bool, worth: float) -> bool:
    """F8 widened: at least half of what is said to be missed (*worth*) really was: the move played did not win as much, or most of it."""
    return missed_gain(best, played, side) >= worth / 2 - EPS


def missed(best: Replay, played: Replay | None, side: bool, worth: float, units: Sequence[int]) -> bool:
    """EXPLAIN-FIX-2 X9 (part B: the check silenced 12 true of 20): silent only where the line after the move played takes the same units too;
    a gain of another kind there does not make "would have won the rook" untrue. *units*: where they stood before the move."""
    if misses(best, played, side, worth):
        return True
    if not REWORD or played is None or played.winner == side:
        return False
    return bool(units) and not all(played.taken(u, side) is not None for u in units)


def missed_gain(best: Replay, played: Replay | None, side: bool) -> float:
    """F8 widened (round 1): how far ahead of the line after the move played the best line ends for *side* (the least of its balance and
    settled end): "would have won X" is a claim about what was missed."""
    if played is None:
        return float("inf")
    if played.winner is not None:
        return float("inf") if played.winner != side else 0.0
    if len(played.moves) < 4:                            # too short a line to show what the move won
        return float("inf")
    return min(best.bal(len(best.moves), side), best.end(side, 0.0)) - played.end(side, 0.0)


def fell(r: Replay, side: bool, frm: int, to: int) -> tuple[list[int], list[int]]:
    """What *side* took and gave between half-moves *frm* and *to* with every trade on one square, one half-move after the other, taken
    out: so the piece named is the one that fell, not the one traded (round 1: "a knight" for the bishop on b4)."""
    caps = [c for c in r.captures if frm <= c.i < to]
    out: list[Capture] = []
    for c in caps:
        if out and out[-1].i == c.i - 1 and out[-1].square == c.square and value(out[-1].piece) == value(c.piece):
            out.pop()
        else:
            out.append(c)
    return [c.piece for c in out if c.side == side], [c.piece for c in out if c.side != side]


def bare_king(board: chess.Board, side: bool) -> bool:
    return chess.popcount(board.occupied_co[side]) == 1


def mate_was_there(row: Mapping) -> str | None:
    """F4: the mover was being mated before the move whatever it played: a stored mate against it, or a bare king against material that
    mates (a pawn counts: it promotes) that the stored best line does not win or draw."""
    if row["score_before_mate"] is not None and row["score_before_mate"] < 0:
        return "already mated before the move"
    b = chess.Board(row["fen_before"])
    if not bare_king(b, b.turn) or b.has_insufficient_material(not b.turn):
        return None
    cp = row["score_before_cp"]
    if row["score_before_mate"] is None and cp is not None and cp > -300:
        return None                                     # the stored score calls it a draw: the move did lose it
    return BARE_KING


def takes_same_unit(fen: str, played: str, square: int) -> bool:
    """F8: the move played captures the unit standing on *square* on the board before it."""
    b = chess.Board(fen)
    m = chess.Move.from_uci(played)
    if m not in b.legal_moves or not b.is_capture(m):
        return False
    s = chess.square(chess.square_file(m.to_square), chess.square_rank(m.from_square)) if b.is_en_passant(m) else m.to_square
    return s == square


def not_the_gain(r: Replay, side: bool, frm: int, piece_value: float, base: float, end_base: float | None = None, motif: bool = False) -> str | None:
    """F2 and F3 for one unit taken at half-move *frm*: why it may not be named as what `side` wins, or None. *end_base*: the base the
    line's whole gain is counted from where it is not *base*."""
    if r.winner == side:
        return "the line mates"
    if r.winner == (not side):
        return "the line mates the other way"
    if not r.keeps(side, frm, base, piece_value):
        return "the line does not keep it"
    if not motif and bigger(r, side, r.end(side, base if end_base is None else end_base) - piece_value, piece_value) \
            and not (REWORD and piece_value < 3 and _only_pawns(r, side)):
        return "the line wins more than it"
    return None


def _only_pawns(r: Replay, side: bool) -> bool:
    """EXPLAIN-FIX-2 X10: *side* wins no piece net on the line, only pawns: a pawn named is a true, smaller part of it (15 of the 30 the check still
    silenced were true: these, and the forks and skewers, whose named piece falls)."""
    if any(m.promotion for m in r.moves):
        return False
    net = sum((1 if c.side == side else -1) * value(c.piece) for c in r.captures if value(c.piece) >= 3)
    return net <= EPS


# ── F9: what a mate rests on ─────────────────────────────────────────────────────────────────────────────────────────

def mate_change(b0: chess.Board, u: chess.Move, r: Replay, mate_at: int) -> dict | None:
    """The one thing the other side's move *u* (from *b0*) changed that the mating line `r` (from the board after it) needs, as
    `why_now.change` names a change, or None. Tested by putting their piece back on the square it left, in this order: their king's own
    move; a line of the mating side that ran through that square; the square itself, moved to; a checking or guarding line through it in
    the mate; a piece of the line their piece could have taken from there; the flight square it now fills."""
    a, b = u.from_square, u.to_square
    pu = b0.piece_at(a)
    if pu is None or b0.is_castling(u):
        return None
    x = r.boards[0].turn
    mine = [j for j in range(0, mate_at + 1, 2)]
    start = r.boards[0]
    if pu.piece_type == chess.KING:
        # it guarded a square from where it stood only if it could have taken the piece that checks from there (his read, item 19:
        # "left b3 unguarded"); where another piece checks, what matters is where it went (EXPLAIN-MAP item 24)
        for j in mine:
            s, end = r.moves[j].to_square, r.boards[j + 1]
            if r.boards[j].king(not x) == b and chess.square_distance(a, s) == 1 and s in end.checkers() and not end.attackers(x, s):
                return _guard(start, s, pu, a, not x)
        return {"kind": "king", "b": b}

    def line_through(q_now: int, s: int, j: int) -> dict:
        """The slider named where it stood after their move, only if it has not moved since; else the square it left."""
        pt = r.boards[j].piece_type_at(q_now)
        home = start.piece_at(q_now)
        if home is not None and home.color == x and home.piece_type == pt and not any(m.from_square == q_now for m in r.moves[:j]):
            return {"kind": "line", "slider": pt, "q": q_now, "s": s, "a": a}
        return {"kind": "cleared", "piece": pu.piece_type, "a": a}

    if r.moves[0].to_square == b:                                    # it is taken where it landed
        if mate_at > 0 and pu.piece_type != chess.PAWN and _took_back(b0, r.boards[1], pu, a, b):
            return {"kind": "cleared", "piece": pu.piece_type, "a": a}   # (round 1 of the markers)
        return {"kind": "put", "piece": pu.piece_type, "b": b}
    for j in mine:                                                   # a line it blocked, used by a move of the line
        m = r.moves[j]
        if a in chess.SquareSet(chess.between(m.from_square, m.to_square)) and r.boards[j].piece_type_at(m.from_square) != chess.KNIGHT:
            return line_through(m.from_square, m.to_square, j)
    if any(r.moves[j].to_square == a for j in mine):                 # the square itself
        return {"kind": "cleared", "piece": pu.piece_type, "a": a}
    for j in mine:                                                   # the line's checks in order, the mate last
        end = r.boards[j + 1]
        if end.piece_at(a) is not None:
            continue
        back = end.copy(stack=False)
        gone = back.piece_at(b)
        if gone is not None and gone.color == pu.color and not any(m.from_square == b for m in r.moves[:j + 1]):
            back.remove_piece_at(b)
        elif not (end.piece_at(b) is not None and end.piece_at(b).color == x):
            continue                                                 # their piece moved on: nothing to put back
        back.set_piece_at(a, pu)
        king = end.king(not x)
        if king is None:
            continue
        for q in end.checkers():                                     # a check that ran through the square it left
            if a in chess.SquareSet(chess.between(q, king)):
                return line_through(q, king, j + 1)
        if j != mate_at:
            for m in back.legal_moves:
                if m.from_square == a and m.to_square == r.moves[j].to_square and back.is_capture(m):
                    return _guard(start, m.to_square, pu, a, not x)
            continue
        if back.is_checkmate():
            # put back, it changes nothing by guarding or blocking: does the piece now fill a flight square?
            open_ = end.copy(stack=False)
            if gone is not None:
                open_.remove_piece_at(b)
                if gone.color != x and any(m.from_square == king and m.to_square == b for m in open_.legal_moves):
                    return {"kind": "put", "piece": gone.piece_type, "b": b}
            continue
        for m in back.legal_moves:
            if m.from_square == a and back.is_capture(m):            # it could have taken the mating piece
                return _guard(start, m.to_square, pu, a, not x)
        for m in back.legal_moves:
            if m.from_square == king:                                # a flight square covered through the square it left
                for q in end.attackers(x, m.to_square):
                    if a in chess.SquareSet(chess.between(q, m.to_square)):
                        return line_through(q, m.to_square, j + 1)
    return None


def _took_back(b0: chess.Board, end: chess.Board, pu: chess.Piece, a: int, b: int) -> bool:
    """Whether their piece's leaving *a* is what the mate begun by a capture on *b* needs: put back on *a*, it takes there, and there was no
    mate in one before it left."""
    before = b0.copy(stack=False)
    if not before.is_check():
        before.push(chess.Move.null())
        if mate_in_one(before):
            return False
    back = end.copy(stack=False)
    if back.piece_at(a) is not None:
        return False
    back.set_piece_at(a, pu)
    return any(m.from_square == a and m.to_square == b for m in back.legal_moves)


def _guard(b1: chess.Board, s: int, pu: chess.Piece, a: int, their: bool) -> dict:
    p = b1.piece_at(s)
    return {"kind": "defender", "piece": pu.piece_type, "a": a, "s": s,
            "guarded": p.piece_type if p is not None and p.color == their else None, "alone": not b1.attackers(their, s)}
