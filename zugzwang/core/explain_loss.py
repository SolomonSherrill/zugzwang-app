"""EXPLAIN-FIX-2 (owner, 2026-12-26; EXPLANATIONS.md "EXPLAIN-FIX-2", X1, X2, X7): the plain loss, never silent.

Where the stored best reply takes a knight, bishop, rook or queen at once and the mover stays three points or more down after each of its own moves on the
stored line, the card says at least what is lost and to which move; where the mover is mated, the mate. `compose` asks here only where nothing else speaks
on an error. No engine: the rows alone. Undo: `PLAIN = False`.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Mapping, Sequence

import chess

from . import claim_truth as T
from .explain import see

#: The undo: False, and the card is silent where the checks of EXPLAIN-FIX left it silent.
PLAIN = True
#: SHIP-2 S1, S4 (owner, 2026-12-27): what is won by the winner's first or second move of the line, naming the move that wins it. False, and only the plain loss and the mates speak.
SETTLED = True
#: A gain by the best line is not said where the score stays this far (pawns) below what it wins: the other side has play for it
PAID = 1.5
#: X1: this much down (pawns), from the board before the move, after each of the mover's own moves among the next `WINDOW` half-moves
DOWN = 3.0
WINDOW = 12
ERRORS = frozenset({"inaccuracy", "mistake", "miss", "blunder"})
_NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen"}


@dataclass(frozen=True)
class Loss:
    text: str
    form: str                        # "loses", "leaves", "not saved", "mate", "settled", "missed" (its line starts with the best move, before the move)
    reply: str | None = None         # the capture (UCI), on the board after the move
    square: str | None = None        # where the piece named stands there
    piece: str | None = None         # its letter ("Q")
    line: tuple[str, ...] = ()       # the line shown, from the board after the move
    priced: bool = False             # the sentence names a piece given back for it
    also: tuple[tuple[str, str], ...] = ()   # the other pieces the sentence names, where they stand once its first move is played: (square, letter)


def plainly_lost(r: T.Replay) -> T.Capture | None:
    """X1 on a replayed line (the move played first): the capture that takes the piece at once, or None."""
    cap = next((c for c in r.captures if c.i == 1), None)
    if cap is None or T.value(cap.piece) < 3:
        return None
    me = r.boards[0].turn
    base = r.bal(0, me)
    # (the second check: "6...Ng4 7.Qxg4 ... 11.Qg5 Qxg5 12.Bxg5" is a queen trade under way at 11...Qxg5, not a queen won: what is taken straight back
    # is counted after it)
    return cap if max(_own(r, me, base)) <= -DOWN else None


def _own(r: T.Replay, me: bool, base: float) -> list[float]:
    """The mover's balance after each of its own moves in the window, a like trade counted once it is over."""
    return [min(r.bal(k, me) for k in range(j + 1, min(j + 2, len(r.moves)) + 1)) - base for j in range(2, min(len(r.moves), WINDOW + 1), 2)] or [r.end(me, base)]


def ledger(r: T.Replay, side: bool) -> tuple[Counter, Counter] | None:
    """What *side* took and gave over the whole line, like cancelled for like; None with a promotion, which the captures do not count."""
    if any(m.promotion for m in r.moves):
        return None
    took = Counter(c.piece for c in r.captures if c.side == side)
    gave = Counter(c.piece for c in r.captures if c.side != side)
    return took - gave, gave - took


def with_reply(loss: Loss, sentence: str, after: chess.Board) -> str | None:
    """X1: a claim that names the piece which falls at once but not the capture, with the capture added ("… by move 15, starting with 10.Nxh4."); None
    where it does not name the piece or says a motif too."""
    from .explain_text import _numbered_line
    if loss.piece is None or not loss.reply or not re.fullmatch(r"(?:(?:White|Black) now wins|You can now win|This allows|(?:White|Black) allows|This does not stop|(?:White|Black) does not stop) [^:—]+\.", sentence):
        return None
    if _NAME[chess.PIECE_SYMBOLS.index(loss.piece.lower())] not in sentence or ", though" in sentence:
        return None
    return f"{sentence[:-1]}, starting with {_numbered_line(after.fen(), [loss.reply])}."


def board_after(row: Mapping) -> chess.Board:
    b = chess.Board(row["fen_before"])
    b.push_uci(row["played_uci"])
    return b


def hides(loss: Loss, sentence: str, after: chess.Board) -> bool:
    """X1: the sentence shown does not say what falls at once (the piece and the capture that takes it), and no mate: the plain loss speaks instead."""
    if loss.piece is None or not loss.reply or " mate" in sentence:
        return False
    name = _NAME[chess.PIECE_SYMBOLS.index(loss.piece.lower())]
    return name not in sentence or after.san(chess.Move.from_uci(loss.reply)).rstrip("+#") not in sentence


def deep_mate(rows: Mapping[int, Mapping], ply: int, final_lines: Sequence[Mapping] | None) -> int | None:
    """The other side's mate after the move, by the deeper stored search (ply N+1's row, or the run's final lines): its length, or None."""
    nxt = rows.get(ply + 1)
    m = nxt["score_before_mate"] if nxt is not None else (final_lines[0].get("mate") if final_lines else None)
    if m is None and nxt is None and not final_lines:
        m = -rows[ply]["score_after_mate"] if rows[ply]["score_after_mate"] else None
    return m if m else None


def mate_text(rows: Mapping[int, Mapping], ply: int, final_lines, voice, line: Sequence[str], player_color: str | None = None) -> Loss | None:
    """X7: the other side mates: "This does not stop mate in 3." where the mate was threatened and could be met (round 1 of the markers), else "White now mates in 3: 17.Qh5+.", true whether or not one was."""
    from .explain_text import _numbered_line
    n = deep_mate(rows, ply, final_lines)
    if n is None or n < 0:
        return None
    row = rows[ply]
    b = chess.Board(row["fen_before"])
    after = b.copy(stack=False)
    after.push_uci(row["played_uci"])
    if not T.mate_was_there(row) and (line and T.was_there(row["fen_before"], row["played_uci"], line, 2 * n - 1)
                                 and T.replay(row["fen_before"], [row["played_uci"], *line[:2 * n - 1]]).winner is not None):
        return Loss(f"{voice.subject} does not stop mate in {n}.", "mate", line=tuple(line[:2 * n - 1]))
    colour = "white" if after.turn else "black"
    who = "You can now mate" if player_color == colour else f"{colour.capitalize()} now mates"
    first = f": {_numbered_line(after.fen(), line[:1])}" if line else ""
    return Loss(f"{who} in {n}{first}.", "mate", reply=line[0] if line else None, line=tuple(line[:2 * n - 1]))


def _pieces(c: Counter) -> tuple[str, ...]:
    return tuple(chess.piece_symbol(p) for p in sorted(c.elements(), key=lambda p: (-T.value(p), -p)))


def settled(r: T.Replay, side: bool, first: int, base: float, last: int = 16) -> tuple[int, tuple[str, ...], tuple[str, ...], float] | None:
    """What *side* has won where the line settles: (the half-move, the pieces taken, those given, the net), counted from *base* (its balance): the first
    of its moves, within *last* half-moves, from which on its balance stays within a pawn of the settled end and which the pieces add up to."""
    if r.winner is not None or any(m.promotion for m in r.moves) or r.boards[-1].is_stalemate():
        return None
    end = r.end(side, base)
    own = [(j, r.bal(j + 1, side) - base) for j in range(first, len(r.moves)) if r.boards[j].turn == side]
    for n, (j, g) in enumerate(own):
        if j - first >= last:
            return None
        near = T.EPS if abs(end) < 3 else 1 - T.EPS     # a pawn's count to the pawn (round 2 of the markers: "wins a pawn", taken back at once)
        if abs(g - end) <= near and all(abs(h - end) <= near for _, h in own[n:]):
            took = Counter(c.piece for c in r.captures if c.side == side and c.i <= j)
            gave = Counter(c.piece for c in r.captures if c.side != side and c.i <= j)
            took, gave = took - gave, gave - took
            got = sum(T.value(p) * k for p, k in took.items()) - sum(T.value(p) * k for p, k in gave.items())
            if not took or abs(got - g) > T.EPS or sum(took.values()) + sum(gave.values()) > 4 or not _stays(r, side, base, end - near):
                return None
            return j, _pieces(took), _pieces(gave), g
    return None


def _stays(r: T.Replay, side: bool, base: float, least: float) -> bool:
    """Whether a line that stops on the other side's capture leaves *side* at least *least* up: as it stands, or after the recapture on that square and
    what the other side can take then (the second check: "wins a pawn by move 27", the line ending 28.Rxf7, a pawn back)."""
    n = len(r.moves)
    if r.boards[n].turn != side or r.bal(n, side) - base >= least - T.EPS or not any(c.i == n - 1 for c in r.captures):
        return True
    for m in r.boards[n].legal_moves:
        if m.to_square == r.moves[-1].to_square:
            b = r.boards[n].copy(stack=False)
            b.push(m)
            if T.balance(b, side) - base - (T._best_capture_gain(b) if any(b.legal_moves) else 0) >= least - T.EPS:
                return True
    return False


def soon(r: T.Replay, side: bool, first: int, base: float) -> tuple[int, tuple[str, ...], tuple[str, ...], float] | None:
    """SHIP-2 S1: what *side* has won with its first or second move of the line (half-move *first*, or two later) and does not give back: (the half-move, the
    pieces taken, those given, the net) from *base*. Not where the line later wins as much again or more: then this is not what the move lost."""
    if r.winner is not None or any(m.promotion for m in r.moves) or r.boards[-1].is_stalemate():
        return None
    end = r.end(side, base)
    own = {j: r.bal(j + 1, side) - base for j in range(first, len(r.moves), 2)}
    for j in (first + 2, first):
        g = own.get(j)
        if g is None or g < 1 - T.EPS or g < end / 2 - T.EPS or (j > first and g <= own[first] + T.EPS and own[first] <= end + T.EPS):
            continue
        if end < g - T.EPS or any(h < g - T.EPS for k, h in own.items() if k > j) or not _stays(r, side, base, g):
            continue
        took = Counter(c.piece for c in r.captures if c.side == side and c.i <= j)
        gave = Counter(c.piece for c in r.captures if c.side != side and c.i <= j)
        took, gave = took - gave, gave - took
        got = sum(T.value(p) * k for p, k in took.items()) - sum(T.value(p) * k for p, k in gave.items())
        if took and abs(got - g) <= T.EPS:
            return j, _pieces(took), _pieces(gave), g
    return None


def _won_soon(r: T.Replay, side: bool, first: int, base: float) -> tuple[int, tuple[str, ...], tuple[str, ...], float] | None:
    """S1: `soon`, where the line settles on a gain at all (`settled`), or where its first move takes something and hits what falls next (his 7...Qd7: 8.Qxb7,
    9.Qxa8), whatever falls later. Elsewhere the slot stays as it was: nothing fills it."""
    got = soon(r, side, first, base)
    if got is None or settled(r, side, first, base) is not None:
        return got
    how = _how(r, side, first, got[0])
    return got if how is not None and how[1] is not None and any(c.i == first for c in r.captures) else None


def _how(r: T.Replay, side: bool, first: int, j: int) -> tuple[str, T.Capture | None, dict | None] | None:
    """S2: how the line's first move wins it: ("takes", None, None) where everything falls on the square it takes on; (a tactic's kind or "hits", the capture
    that follows, the tactic) where it attacks, as the detectors prove or by the exchange, the piece *side* takes next and could not win before. Else None."""
    from .cost import events1 as EV1
    from .why_now import sentence as SE
    from .why_now import tactic as TC
    mine = [c for c in r.captures if c.side == side and first <= c.i <= j]
    m = r.moves[first]
    if mine and mine[0].i == first and all(c.square == mine[0].square for c in mine):
        return "takes", None, None
    if any(c.side != side and first <= c.i <= j for c in r.captures) or not mine or mine[-1].i != first + 2:
        return None
    nxt, before, after = mine[-1], r.boards[first], r.boards[first + 1]
    if any(c.i == nxt.i + 1 and c.square == nxt.square and T.value(c.piece) >= T.value(nxt.piece) - T.EPS for c in r.captures):
        return None                                   # traded there, not won (round 2: "6.Nxc6", taken back)
    if after.piece_type_at(nxt.square) != nxt.piece or after.color_at(nxt.square) == side:
        return None                                   # it was put there after the move: the move did not win it
    if before.attackers(side, nxt.square) and SE.exchange(before, nxt.square, side) > 0:
        return None                                   # it could be taken already
    line = EV1.make_line(before.fen(), [x.uci() for x in r.moves[first:]], side)
    for t in TC.find_all(line):
        k = t["kind"]
        if t["i"] != 0:
            continue
        if k == "fork" and any(int(q) == nxt.square for q, _ in t["targets"]) or k == "pin" and t["square"] == nxt.square \
                or k == "discovered" and not t.get("check") and t["victim_square"] == nxt.square \
                or k == "skewer" and nxt.square in after.attacks(m.to_square) and nxt.piece in (t["front"], t["back"]):
            return k, nxt, t
    # (round 2 of SHIP-2's markers: "hit the knight on e5" where the piece that moved does not attack it: it took a defender, or stands behind another piece)
    return ("hits", nxt, None) if nxt.square in after.attacks(m.to_square) and SE.exchange(after, nxt.square, side) > 0 else None


def _both(t: dict, nxt: T.Capture, his: str) -> str:
    """The two pieces a fork or skewer names, the one that falls among them: "your king and rook", "your two knights"."""
    if "targets" in t:
        others = [int(p) for q, p in t["targets"] if int(q) != nxt.square]
        other = max(others, key=lambda p: 100 if p == chess.KING else T.value(p))
    else:
        other = t["back"] if nxt.piece == t["front"] else t["front"]
    if other == nxt.piece:
        return f"{his} two {_NAME[other]}s"
    name = {**_NAME, chess.KING: "king"}
    a, b = sorted((other, nxt.piece), key=lambda p: -100 if p == chess.KING else -T.value(p))
    return f"{his} {name[a]} and {name[b]}"


def _soon_words(r: T.Replay, side: bool, first: int, got: tuple, his: str, past: bool) -> tuple[str, tuple[tuple[str, str], ...]] | None:
    """S2: (the clause after the move's name, the other pieces named): "wins a pawn and hits your rook on a8, which falls next: 9.Qxa8"."""
    from .explain_text import _numbered_line, material_phrase
    j, took, gave, _ = got
    how = _how(r, side, first, j)
    if how is None:
        return None
    kind, nxt, t = how
    v = (lambda now, then: "would have " + then) if past else (lambda now, then: now)
    if kind == "takes":
        what = f"{his} {_NAME[chess.PIECE_SYMBOLS.index(took[0])]}" if len(took) == 1 and took[0] != "p" and not gave else material_phrase(took, gave)
        return f"{v('wins', 'won')} {what}", ()
    c1 = next((c for c in r.captures if c.i == first), None)
    if c1 is not None and chess.piece_symbol(c1.piece) not in took:
        return None                                   # it only takes back ("17...Bxe6 takes the queen and hits the pawn on a2")
    head = "" if c1 is None else f"{v('wins', 'won')} a pawn and " if c1.piece == chess.PAWN else f"{v('takes', 'taken')} {his} {_NAME[c1.piece]} and "
    if past and head:
        v = lambda now, then: then                    # noqa: E731  ("would have won a pawn and hit …")
    what, sq = _NAME[nxt.piece], chess.square_name(nxt.square)
    last = _numbered_line(r.boards[first + 2].fen(), [r.moves[first + 2].uci()])
    also = ((sq, chess.piece_symbol(nxt.piece).upper()),)
    if kind in ("fork", "skewer"):
        both = _both(t, nxt, his)
        falls = "one" if " two " in both else f"the {what}"
        words = (v("forks", "forked") if kind == "fork" else v("skewers", "skewered")) + f" {both}"
        if kind == "fork":
            also += tuple((chess.square_name(int(q)), chess.piece_symbol(int(p)).upper()) for q, p in t["targets"]
                          if int(q) != nxt.square and int(p) != chess.KING and _NAME[int(p)] in both)
    elif kind == "pin":
        words, falls = f"{v('pins', 'pinned')} {his} {what} on {sq} to {his} king", "it"
    else:
        verb = v("hits", "hit") if kind == "hits" else v("uncovers", "uncovered") + " an attack on"
        words, falls = f"{verb} {his} {what} on {sq}", "it"
        if not past:
            if kind == "hits" and T.value(nxt.piece) < 3:
                # the checker's 27.h3: a pawn that falls, and the rook the same move hits said first
                from types import SimpleNamespace

                from .cost.hits import all_hit
                line = SimpleNamespace(x=side, moves=r.moves[first:first + 1], boards=r.boards[first:first + 2])
                dear = [(q, p) for q, p in all_hit(line)[0] if T.value(p) >= 3 and q != nxt.square][:2]
                if dear:
                    hit = " and ".join(f"{his} {_NAME[p]} on {chess.square_name(q)}" for q, p in dear)
                    also += tuple((chess.square_name(q), chess.piece_symbol(p).upper()) for q, p in dear)
                    return f"{head}hits {hit}, and {his} {what} on {sq} falls next: {last}", also
            return f"{head}{words}, which falls next: {last}", also
    return (f"{head}{words} and won {falls} next: {last}" if past else f"{head}{words}, and {falls} falls next: {last}"), also


def _no_pawn_lost(rows: Mapping[int, Mapping], ply: int, r: T.Replay, best: T.Replay, x: bool, net: float) -> bool:
    """Round 1 of SHIP-2's markers, a pawn "won": the line goes on to win a piece (16.Nxd5 hits the queen, which falls), the pawn falls at once on the best line
    too, or it only takes back one the mover took within its last two moves."""
    if r.end(x, r.bal(0, x)) >= net + T.LARGER - T.EPS:
        return True
    first = next((c for c in r.captures if c.side == x), None)
    if first is not None and (soon_too := best.taken(first.unit, x)) is not None and soon_too.i <= 2:
        return True
    then = rows.get(ply - 4) or rows.get(ply - 2)
    return then is not None and T.balance(chess.Board(then["fen_before"]), x) >= r.bal(0, x) + 1 - T.EPS


def settled_loss(rows: Mapping[int, Mapping], ply: int, r: T.Replay, line: Sequence[str], player_color: str | None, tail: str) -> Loss | None:
    """SHIP-2 S1, S2 (EXPLAIN-FIX-2 X4, X6), on an error the card is silent on: what the other side wins with its first or second move of the stored line and
    keeps, counted from the board before the move, where the best line does not lose it too: "8.Qxb7 wins a pawn and hits your rook on a8, which falls next: 9.Qxa8."."""
    from .explain_text import _numbered_line, voice_for
    row = rows[ply]
    b, x = r.boards[0], not r.boards[0].turn
    if len(r.moves) < 2:
        return None
    got = _won_soon(r, x, 1, T.base_against(rows, ply, b, r.moves[0]))
    if got is None:
        return None
    pv = (row["pv_uci"] or "").split()
    best = T.replay(row["fen_before"], pv)
    if len(best.moves) < 4 or pv[0] == row["played_uci"] or best.winner is x:
        return None
    # both the gain said and the one the line settles on: a move that was silent stays silent, but for D9's kind
    for _, took, gave, net in (got, settled(r, x, 1, T.base_against(rows, ply, b, r.moves[0])) or got):
        if net - best.end(x, best.bal(0, x)) < max(1.0, net / 2) - T.EPS:
            return None
        if net < T.LARGER and set(took) & set("nb") and set(gave) & set("nb"):
            return None                               # a trade of pieces and a pawn: as for the engine line's claim
    if all(p == "p" for p in got[1]) and _no_pawn_lost(rows, ply, r, best, x, got[3]):
        return None
    his = "your" if voice_for(row["fen_before"], player_color).subject == "This" else "the"
    words = _soon_words(r, x, 1, got, his, past=False)
    if words is None:
        return None
    fall = next((c for c in r.captures if c.i == 3 and c.side == x), None)
    if words[1] and fall is not None and (same := best.taken(fall.unit, x)) is not None and same.i <= 4:
        return None                                   # it falls after the best move too (round 2: the queen a knight forks either way)
    cap = next((c for c in r.captures if c.i == 1), None)
    facts = {} if cap is None else dict(square=chess.square_name(cap.square), piece=chess.piece_symbol(cap.piece).upper(),
                                        # SHIP-3 B: a piece is given back for it, or the piece taken is not what is won ("5.Nxd4 wins a pawn")
                                        priced=bool(set(got[2]) & set("nbrq")) or chess.piece_symbol(cap.piece) not in got[1])
    return Loss(f"{_numbered_line(r.boards[1].fen(), line[:1])} {words[0]}{tail}", "settled", reply=line[0], line=tuple(line[:got[0]]), also=words[1], **facts)


def _just_took(r: T.Replay, cap: T.Capture, before: Mapping | None) -> int | None:
    """The piece the one that falls had itself just captured, by the move played or the mover's move before it, or None."""
    if r.captures and r.captures[0].i == 0 and r.moves[0].from_square == cap.unit:
        return r.captures[0].piece
    if before is None or r.moves[0].from_square == cap.unit:
        return None
    b, m = chess.Board(before["fen_before"]), chess.Move.from_uci(before["played_uci"])
    return b.piece_type_at(m.to_square) if m.to_square == cap.unit and m in b.legal_moves and b.is_capture(m) else None


def settled_miss(rows: Mapping[int, Mapping], ply: int, r: T.Replay) -> Loss | None:
    """The same reading of the best line (SHIP-2 S1, S2): "Qa4 would have hit the knight on c6 and won it next: 10.Qxc6.", where its first or second move wins
    at least two pawns' worth, a capture just made against the mover not counted as a gain, and the move played did not win half of it."""
    row = rows[ply]
    fen, pv = row["fen_before"], (row["pv_uci"] or "").split()
    if (row["score_before_mate"] or 0) > 0 or not pv or pv[0] == row["played_uci"]:
        return None
    best = T.replay(fen, pv)
    if len(best.moves) < 3 or len(r.moves) < 4:
        return None
    b, me = best.boards[0], best.boards[0].turn
    got = _won_soon(best, me, 0, best.bal(0, me))
    if got is None:
        return None
    j, took, gave, net = got
    owed = T.base_before(rows, ply, b, best.moves[0]) - best.bal(0, me)
    prev = rows.get(ply - 1)
    if prev is not None and prev["played_uci"]:       # taking the piece that has just taken is no gain of the whole of it (round 3 of the markers)
        pb, pm = chess.Board(prev["fen_before"]), chess.Move.from_uci(prev["played_uci"])
        if pm in pb.legal_moves and pb.is_capture(pm) and best.taken(pm.to_square, me) is not None:
            net -= T.value(pb.piece_type_at(pm.to_square) or chess.PAWN)
    if all(p == "p" for p in took):
        return None                                   # pawns alone: 4 of the 13 faults of the three rounds, and none is the reason
    if net < T.LARGER - T.EPS or owed > T.EPS or net - r.end(me, r.bal(0, me)) < max(T.LARGER, net / 2) - T.EPS:
        return None
    if all(T.value(c.piece) < 3 or r.taken(c.unit, me) is not None for c in best.captures if c.side == me and c.i <= j) and any(p != "p" for p in took):
        return None                                   # the move played takes the same pieces
    nxt = rows.get(ply + 2)
    if nxt is not None and nxt["played_uci"]:         # AUDIT Q2: the player took that piece on the next move
        nb, nm = chess.Board(nxt["fen_before"]), chess.Move.from_uci(nxt["played_uci"])
        fell = nb.piece_type_at(nm.to_square)
        if fell is not None and nm in nb.legal_moves and chess.piece_symbol(fell) == took[0]:
            return None
    shown = pv[:j + 1]
    if row["score_before_cp"] is None or row["score_before_cp"] / 100 < best.bal(0, me) + net - PAID:
        return None                                   # the other side has play for it (round 2 of the markers: a sacrifice, the score level)
    words = _soon_words(best, me, 0, got, "the", past=True)
    return None if words is None else Loss(f"{b.san(best.moves[0])} {words[0]}.", "missed", line=tuple(shown), also=words[1])


def _taken(r: T.Replay, v, san: str, cap: T.Capture, just: int | None, player_color: str | None, tail: str, facts: dict) -> Loss:
    """SHIP-2 S10: whose piece is taken and, as far as the whole line proves, what comes back: "White takes your queen and you get only a rook back:
    11.Bxc7.", "White takes your knight for a pawn: 20.Nxd3."; a like piece traded, "The queens come off and you are left a piece down: 18...Qxc7."; else the
    capture alone, "White now takes your queen: 11.Bxc7."."""
    from .explain_text import owned_phrase, piece_list, price_said
    me = r.boards[0].turn
    x, what, letter = not me, _NAME[cap.piece], chess.piece_symbol(cap.piece)
    winner, loser = ("White", "Black") if x else ("Black", "White")
    you = player_color == winner.lower()
    his = "your" if v.subject == "This" else "the"
    led = ledger(r, x)
    dear = next((c for c in r.captures if c.i == 3 and c.side == x and T.value(c.piece) >= T.value(cap.piece) + T.LARGER - T.EPS), None)
    back = sum(T.value(c.piece) for c in r.captures if c.i == 4 and dear is not None and c.square == dear.square)
    if dear is not None and back >= 3 and T.value(cap.piece) + T.value(dear.piece) - back < T.value(dear.piece) - 2 - T.EPS:
        dear = None                                   # given for another piece (round 2: a queen for a rook); not where the first piece pays for it (the
        # checker's 7...d6: a knight, then the queen for a knight)
    if dear is not None and any(c.side == me and c.piece == dear.piece and c.i <= dear.i + 1 and not (c.i == 2 and c.square == cap.square and T.value(c.piece) <= T.value(cap.piece) + 1)
                                for c in r.captures):
        dear = None                 # its like was given for it (rook for rook), not for the first piece: that one is what is lost
    paid = just is not None and T.value(just) >= T.value(cap.piece) - T.EPS or \
        any(c.i == 2 and c.square == cap.square and T.value(c.piece) >= T.value(cap.piece) - T.EPS for c in r.captures)
    again = False
    if dear is None and paid:
        # round 2: the first capture is a trade, or only takes back; what is lost is the piece that falls next and is not paid for
        dear = next((c for c in r.captures if c.i in (3, 5) and c.side == x and T.value(c.piece) >= 3
                     and not any(d.i == c.i + 1 and d.square == c.square and T.value(d.piece) >= 3 for d in r.captures)), None)
        if dear is not None and r.end(x, r.bal(0, x)) < T.value(dear.piece) - 1 - T.EPS:
            dear = None
        again = dear is not None and just is not None and T.value(just) >= T.value(cap.piece) - T.EPS
    if dear is not None and r.winner is None and r.end(x, r.bal(0, x)) >= T.value(dear.piece) - 3 - T.EPS:
        # round 1 of the markers: "You can now take the knight: 21.Bxg5+." where the queen falls next
        wins = "You can now win" if you else f"{winner} now wins"
        if again:                                     # the checker's 34.Kg2: the queen taken back first, named
            both = f"You can take back the {what} and then win" if you else f"{winner} takes back the {what} and then wins"
            other = "other " if dear.piece == cap.piece else ""
            rest = led[0] - Counter([cap.piece]) if led is not None else Counter()
            if not other and rest[dear.piece] and price_said(_pieces(rest), _pieces(led[1])):
                return Loss(f"{both} {owned_phrase(_pieces(rest), _pieces(led[1]), his)}: {san}{tail}", "loses", priced=True, **facts)
            return Loss(f"{both} {his} {other}{_NAME[dear.piece]}: {san}{tail}", "loses", priced=True, **facts)
        if led is not None and led[0][dear.piece] and price_said(_pieces(led[0]), _pieces(led[1])):
            return Loss(f"{wins} {owned_phrase(_pieces(led[0]), _pieces(led[1]), his)}, starting with {san}{tail}", "loses", priced=True, **facts)
        return Loss(f"{wins} {his} {_NAME[dear.piece]}, starting with {san}{tail}", "loses", priced=True, **facts)
    if r.winner is None and (just == cap.piece or any(c.i == 2 and c.piece == cap.piece for c in r.captures)):      # traded at once, on this square or another
        base = r.bal(0, me)
        down = max(-max(_own(r, me, base)), r.end(x, r.bal(0, x)))
        # (the read of 40 pairs: "a rook down" where a knight and two pawns fell: the unit named is one the line takes)
        fell = Counter(c.piece for c in r.captures if c.side == x) - Counter(c.piece for c in r.captures if c.side == me)
        soon = {c.piece for c in r.captures if c.side == x and c.i <= 5}              # not a queen that falls eight moves on (the third check's 14.Qf4)
        unit = "a queen" if down >= 9 - T.EPS and fell[chess.QUEEN] and chess.QUEEN in soon else "a rook" if down >= 5 - T.EPS and fell[chess.ROOK] and chess.ROOK in soon else "a piece"
        left = "you are" if his == "your" else f"{loser} is"
        ahead = T.balance(r.boards[0], me) + max(_own(r, me, base)) > 1 - {"a queen": 9, "a rook": 5, "a piece": 3}[unit] + T.EPS      # not down on the board: he was ahead before
        gave = _pieces(led[1]) if led is not None else []
        if fell[chess.QUEEN] and chess.QUEEN in soon and just != chess.QUEEN and unit != "a queen" and gave and "q" not in gave:       # the check of B, E, F, its 4th: a queen for a bishop is no rook down
            lose = "you lose your" if his == "your" else f"{loser} loses the"
            return Loss(f"The {what}s come off and {lose} queen for {piece_list(gave)}: {san}{tail}", "loses", **facts)
        if ahead:
            return Loss(f"The {what}s come off and {'you lose' if his == 'your' else f'{loser} loses'} {unit if unit != 'a queen' else his + ' queen'}: {san}{tail}", "loses", **facts)
        return Loss(f"The {what}s come off and {left} left {unit} down: {san}{tail}", "loses", **facts)
    takes = f"You can take the {what}" if you else f"{winner} takes {his} {what}"
    if led is not None and r.winner is None and just is None and [p for p in _pieces(led[0]) if p != "p"] == [letter]:       # the one piece the line wins
        back = _pieces(led[1])
        if back and all(p == "p" for p in back):
            return Loss(f"{takes} for {piece_list(back)}: {san}{tail}", "loses", priced=True, **facts)
        if back and sum(T.value(chess.PIECE_SYMBOLS.index(p)) for p in back) <= T.value(cap.piece) - T.LARGER:
            gets = "you get" if his == "your" else f"{loser} gets"
            return Loss(f"{takes} and {gets} only {piece_list(back)} back: {san}{tail}", "loses", priced=True, **facts)
    now = f"You can now take the {what}" if you else f"{winner} now takes {his} {what}"
    return Loss(f"{now}: {san}{tail}", "loses", priced=True, **facts)


def loss_of(rows: Mapping[int, Mapping], ply: int, player_color: str | None, final_lines=None) -> Loss | None:
    """The sentence of X1's class at *ply*, or None where the move is not in it."""
    from .explain_text import LOST, QUAL_LOST, _numbered_line, voice_for
    row = rows[ply]
    if not PLAIN or not T.CHECKS or row["classification"] not in ERRORS:
        return None
    nxt = rows.get(ply + 1)
    line = (nxt["pv_uci"] or "").split() if nxt is not None else list(final_lines[0].get("uci") or []) if final_lines else []
    if not line:
        return None
    fen, played = row["fen_before"], row["played_uci"]
    r = T.replay(fen, [played, *line])
    cap = plainly_lost(r) if len(r.boards) > 2 else None
    if cap is None and not SETTLED:
        return None
    v = voice_for(fen, player_color)
    from .classification import win_prob
    cp, mate = row["score_before_cp"], row["score_before_mate"]
    gone = (cp is not None or mate is not None) and win_prob(cp, mate) <= LOST
    tail = (QUAL_LOST if gone else "") + "."
    said = mate_text(rows, ply, final_lines, v, line, player_color)
    if said is not None:
        if T.mate_was_there(row):
            tail = QUAL_LOST + "."                    # no defence to miss (round 1 of the markers): the mate was there whatever was played
        return Loss(said.text[:-1] + tail, said.form, said.reply, line=said.line)
    if cap is None:
        return settled_loss(rows, ply, r, line, player_color, tail) or settled_miss(rows, ply, r)
    me = r.boards[0].turn
    his = "your" if v.subject == "This" else "the"
    what = _NAME[cap.piece]
    after = r.boards[1]
    san = _numbered_line(after.fen(), line[:1])
    facts = dict(reply=line[0], square=chess.square_name(cap.square), piece=chess.piece_symbol(cap.piece).upper(), line=tuple(line))
    x, unit = not me, cap.unit
    moved = chess.Move.from_uci(played)
    pv = (row["pv_uci"] or "").split()
    just = _just_took(r, cap, rows.get(ply - 2))
    colour = "White" if x else "Black"
    who = "You can now" if player_color == colour.lower() else f"{colour} now"
    s = "" if who.startswith("You") else "s"
    if r.moves[1].promotion:
        return Loss(f"{who} take{s} {his} {what} and get{s} a {_NAME[r.moves[1].promotion]}: {san}{tail}", "loses", priced=True, **facts)
    if pv and pv[0] != played:
        best = T.replay(fen, pv)
        lost = best.taken(unit, x)
        # (round 3 of the markers: "either way" only where it falls as soon on the best line, and nothing comes back for it there)
        if lost is not None and lost.i <= 4 and best.end(x, best.bal(0, x)) >= r.end(x, r.bal(0, x)) - 1 - T.EPS and not T.cost_it(best, x, T.value(cap.piece)) \
                and not any(c.side == me and T.value(c.piece) >= 3 for c in best.captures):       # (the checker: the best line got a piece back, 5 of 23)
            # round 1 of the markers: "does not save" only what was in danger before the move and what the move did not touch
            if unit != moved.from_square and just is None and r.boards[0].attackers(x, unit) and T.loose_before(fen, unit, x) \
                    and moved.from_square not in r.boards[0].attackers(me, unit):
                return Loss(f"{v.subject} does not save {his} {what}: {san}{tail}", "not saved", **facts)
            return Loss(f"{his.capitalize()} {what} falls either way: {san}{'.' if gone else tail}", "not saved", **facts)
    # round 2 of the markers: "loses your rook" only where the line's whole count is that piece; what comes back or falls later is part of it
    base = T.base_against(rows, ply, r.boards[0], r.moves[0])
    got, end, worth = settled(r, x, 1, base), r.end(x, base), T.value(cap.piece)
    letter = chess.piece_symbol(cap.piece)
    # traded where it stood, and another piece falls next elsewhere: that one is what is lost (`_taken` names it)
    traded = any(c.i == 2 and c.square == cap.square and T.value(c.piece) >= worth - T.EPS for c in r.captures) and \
        any(c.i == 3 and c.side == x and c.square != cap.square and T.value(c.piece) >= 3 and not any(d.i == 4 and d.square == c.square for d in r.captures) for c in r.captures)
    if got is not None and not traded:
        big = [p for p in got[1] if p != "p"]
        if big == [letter] and all(p == "p" for p in got[2]) and abs(got[3] - worth) <= 1 + T.EPS:
            if T.was_there(fen, played, line, 1) and see(after, r.moves[1]) >= worth - T.EPS:
                return Loss(f"{v.subject} leaves {his} {what} on {chess.square_name(cap.square)} hanging: {san}{tail}", "leaves", **facts)
            return Loss(f"{v.subject} loses {his} {what}: {san}{tail}", "loses", **facts)
    kept = just is not None and just != cap.piece and abs(end - (worth - T.value(just))) <= 1 + T.EPS
    if kept:
        return Loss(f"{v.subject} loses {his} {what} for the {_NAME[just]} it just took: {san}{tail}", "loses", priced=True, **facts)
    return _taken(r, v, san, cap, just, player_color, tail, facts)
