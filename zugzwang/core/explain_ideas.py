"""EXPLAIN-2 C: good moves explained by their ideas (EXPLANATIONS.md "EXPLAIN-2", C; ROADMAP 6a), behind core/card.py's
EXPLAIN_IDEAS: on since EXPLAIN-3 E (2026-12-01; EXPLANATIONS.md "EXPLAIN-3 E as built") for the rules in ENABLED_RULES only:
the mate sentence (EXPLAIN-3 E), and since EXPLAIN-4 C the win and the parry (the owner's read 20 of 20, fresh markers 30/30 each).

A good-or-better move with no card today gets one sentence, from one of these and nothing else (the ruling's item 1):
- **a forcing gain proven from the stored line** (gate P): the move is the stored best, and its stored line from the move
  - `good_mates`: mates, every one of the mover's moves to the mate a check, capture or promotion (coach.proven), in at most
    explain.MATE_CUTOFF moves: "This forces mate in 3."
  - `good_wins`: holds a gain of at least PV_MATERIAL_THETA, forcing to the hold (coach.proven), the position not already
    decided (pv_reading.decided): "This wins the knight on b4." / "This fork wins the rook on a8."
  - `good_traps`: a quiet move that traps a piece: after it, a knight, bishop, rook or queen of the other side is attacked
    and every move it has lands on an attacked square (explain._trapped_candidates' board test: not by check, not a pinned
    piece, not one that captures its way out, not one already trapped before the move), and the stored line from the move
    takes that piece and holds a gain of at least PV_MATERIAL_THETA: "This traps the queen on h4." The board proves it has
    no safe square; the stored line proves it falls (the defender's other moves are not checked: no "by force").
- **an idea in the event record** (core/timeline.py):
  - `good_parries`: a PARRIED event at the ply (the mover stopped the other side's threat found by a null-move search):
    "This stops White's fork Nc7+, which threatened to win the rook." (the record's inference, worded as a threat);
  - `good_setup`: a SET_UP the mover's own move completed, only with EXPLAIN_SETUP on (core/explain_setup.py).
- **POS-2's plan line**, only with POS_PLANS on (core/card.py; EXPLAIN-2 E's gates and placement).

Nothing from the engine's preference alone. Claims about the opponent's reply are checked against ply N+1's stored analysis
(the reply in the line must not itself be an error there, next_ply_contradicts' test). Each sentence carries the evidence it
rests on, by type, for the card's "Why?" (EXPLAIN-2 D).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

import chess

from zugzwang import config as C
from zugzwang.core import explain as X
from zugzwang.core.pv_reading import _attacker_gain, _hold_index, decided, forcing_to_hold, read_line

GOOD_LABELS = X.GOOD_LABELS
NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
         chess.QUEEN: "queen", chess.KING: "king"}
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
RULES = ("good_mates", "good_traps", "good_wins", "good_parries", "good_setup")
#: The rules at or above the 0.90 bar by the independent markers (EXPLANATIONS.md "EXPLAIN-2 as built", C; the marks in
#: review/scratch/explain2/ideas_precision_marks_round*.tsv): a rule below it is dropped and listed. good_parries 22/30 in
#: round 1 (a check that only delays the threat, a recapture called a defence, a counter-attack): dropped. good_wins 26/30 in
#: round 1, 23/30 in round 2 after its fixes (an exchange's count misread, the piece's square, a trade): dropped. good_traps
#: 23/30 in round 1; after its fixes 37/44 over all of today's trap sentences (a piece already stuck before a reply to check,
#: a double attack, a defended piece): dropped. Kept: good_mates (29/30); good_setup behind EXPLAIN_SETUP.
#: EXPLAIN-3 B (EXPLANATIONS.md "EXPLAIN-3 B as built"; review/scratch/explain3/ideas_marks_round*.tsv): tightened on EXPLAIN-2's
#: marks, judged by independent markers on games no EXPLAIN-2 round or read drew: good_mates 30/30, good_wins 30/30,
#: good_parries 27/30 then 30/30 after its wording fix (on games no earlier round drew); good_traps had no sentence in those
#: games (17 on the whole copy, every one in a game EXPLAIN-2 marked), so it is not judged and stays out. The owner's read
#: (review/reads/EXPLAIN-3-good-moves.md) comes before good_wins and good_parries join this set: they stay off until 18 of 20.
#: EXPLAIN-4 C (EXPLANATIONS.md "EXPLAIN-4 C as built"): the owner's read passed, 20 of 20 ("these are great"), and a fresh
#: marker round on games no round or read of TIMELINE-1, EXPLAIN-2 or EXPLAIN-3 drew gave good_wins 30/30 and good_parries
#: 30/30 (review/scratch/explain4/c_marks_round1.tsv): both join. good_traps stays out (never judged).
ENABLED_RULES: frozenset[str] = frozenset({"good_mates", "good_wins", "good_parries", "good_setup"})


@dataclass
class GoodMove:
    rule: str
    text: str
    certainty: str                      # "engine" | "board+engine" | "inference" (the record's)
    line: list[str] = field(default_factory=list)      # the proof's line, UCI, from the position BEFORE the move
    start_fen: str = ""
    took: list[dict] = field(default_factory=list)     # [{square, piece, colour, index}] pieces the line takes, named
    squares: list[str] = field(default_factory=list)   # board squares the sentence rests on (a trapped piece's flights)
    evidence: list[dict] = field(default_factory=list)  # [{type: BOARD|ENGINE|GAME|INFERENCE, ...}] what it rests on
    # EXPLAIN-4 D: a stopped threat's attackers as it stood before the move, [{from, to}] (the card draws them)
    attackers: list[dict] = field(default_factory=list)


def _pv(row: Mapping) -> list[str]:
    pv = row.get("pv_uci") or ""
    return pv.split() if isinstance(pv, str) else list(pv)


def _reply_contradicted(rows: Mapping[int, Mapping], ply: int, reply: str, final_lines=None) -> str | None:
    """Why ply N+1's stored analysis contradicts the opponent's reply in the line (next_ply_contradicts' test)."""
    from zugzwang.core.explain_text import ERROR_CLASSES, _lines_of, capture_is_an_error
    nxt = rows.get(ply + 1)
    if nxt is None:
        lines = [ln for ln in (final_lines or ()) if ln.get("uci")]
        if not lines:
            return None
        first = lines[0]["uci"]
        first = first[0] if isinstance(first, list) else str(first).split()[0]
        if first == reply:
            return None
        err = capture_is_an_error(reply, lines)
        return None if err is False else ("would itself be an error" if err else "not among the engine's top replies")
    if nxt["played_uci"] == reply:
        return "played, and labelled an error" if nxt["classification"] in ERROR_CLASSES else None
    if not nxt.get("best_uci"):
        return "no best reply stored"
    if nxt["best_uci"] == reply:
        return None
    err = capture_is_an_error(reply, _lines_of(nxt))
    if err is None:
        return "not among the engine's top replies"
    return "would itself be an error" if err else None


def _engine_ev(row: Mapping, line: Sequence[str], depth: int | None, what: str, ply: int | None = None) -> dict:
    return {"type": "ENGINE", "ply": ply, "depth": depth, "rank": 1, "line": list(line),
            "score": {"cp": row.get("score_before_cp"), "mate": row.get("score_before_mate")}, "what": what}


def _net_from_before_capture(rows: Mapping[int, Mapping], ply: int, lr) -> float | None:
    """The line's gain counted from the board before the previous move, when that move was the other side's capture (the
    event record's own bar, timeline.net_from_before): a recapture that only takes back what that capture took is an
    exchange, not a win. None when the previous move was no capture by the other side. The sentence needs it to reach
    PV_MATERIAL_THETA, as the gain it names does."""
    from zugzwang.core.pv_reading import balance
    prev = rows.get(ply - 1)
    if prev is None:
        return None
    pb = chess.Board(prev["fen_before"])
    mv = chess.Move.from_uci(prev["played_uci"])
    side = chess.Board(rows[ply]["fen_before"]).turn
    if pb.turn == side or not pb.is_capture(mv):
        return None
    return round(lr.settled_end - balance(pb, side), 1)


def _escapes(after: chess.Board, square: int) -> bool:
    """The piece on *square* (its side to move) is not lost: it has a move (a capture included) to a square where the
    other side cannot win material taking it (static exchange), or the defender can take one of its attackers without
    losing material."""
    from zugzwang.core.explain import see
    pc = after.piece_at(square)
    if pc is None:
        return True
    for m in after.legal_moves:
        if m.from_square != square:
            continue
        got = 0
        cap = after.piece_at(m.to_square)
        if cap is not None:
            got = VALUE[cap.piece_type]
        b = after.copy(stack=False)
        b.push(m)
        loss = max([0] + [see(b, r) for r in b.generate_legal_captures() if r.to_square == m.to_square])
        if loss - got < 1:
            return True                  # it gets out, or trades itself for as much
    for a in after.attackers(not pc.color, square):
        for m in after.legal_moves:
            if m.to_square == a and after.is_capture(m) and see(after, m) >= 0:
                return True              # one of its attackers can be taken
    return False


def _took(fen: str, line: Sequence[str], upto: int, attacker: bool) -> list[dict]:
    """The other side's pieces the attacker takes in line[:upto+1], in order: {square, piece, colour, index}."""
    b = chess.Board(fen)
    out = []
    for i, u in enumerate(line[:upto + 1]):
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        if b.turn == attacker and b.is_capture(mv) and not b.is_en_passant(mv):
            pc = b.piece_at(mv.to_square)
            out.append({"square": chess.square_name(mv.to_square), "piece": pc.symbol().upper(),
                        "colour": "white" if pc.color else "black", "index": i})
        b.push(mv)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# EXPLAIN-3 B (EXPLANATIONS.md "EXPLAIN-3", B; owner 2026-12-01): the three rules EXPLAIN-2's markers failed, tightened on
# EXPLAIN-2's marks (the reasons counted in EXPLANATIONS.md "EXPLAIN-3 B as built"): every claim of a win or a trap is now
# also checked on the board against EVERY legal reply (not only the stored line's), two plies deep by static exchange.

def _net_capture(b: chess.Board, c: chess.Move) -> float:
    """What capture *c* nets the side to move on *b*: its static exchange on the square, less the other side's best
    capture anywhere else afterwards (a counter-attack the capture walks into)."""
    gain = X.see(b, c)
    b2 = b.copy(stack=False)
    b2.push(c)
    if b2.is_checkmate():
        return 99.0
    counter = 0.0
    for d in b2.generate_legal_captures():
        if d.to_square != c.to_square:
            counter = max(counter, X.see(b2, d))
    return gain - counter


def _best_net(b: chess.Board, target: int | None = None, counters: bool = True) -> float:
    """The side to move's best capture on *b*, counted as _net_capture does (only captures of the piece on *target*
    when given; with counters False, by static exchange alone); 99 for a mate in one; 0 with none."""
    best = 0.0
    for m in b.legal_moves:
        if target is not None and m.to_square != target:
            continue
        if b.is_capture(m):
            best = max(best, _net_capture(b, m) if counters else X.see(b, m))
        elif target is None and b.gives_check(m):
            b2 = b.copy(stack=False)
            b2.push(m)
            if b2.is_checkmate():
                return 99.0
    return best


def _against_every_reply(after: chess.Board, target: int | None = None,
                         counters: bool = True) -> tuple[float | None, str]:
    """*after* with the defender to move: the least the attacker wins against every legal reply that is not a check (its
    best capture next move, less what the reply itself won), following the piece on *target* if it moves; a checking
    reply is left to the stored line (the engine's search saw it), as no static count can follow it. (None, why) when
    every reply checks or there is none."""
    worst: float | None = None
    for r in after.legal_moves:
        if after.gives_check(r):
            continue
        took = max(0.0, X.see(after, r)) if after.is_capture(r) else 0.0
        b = after.copy(stack=False)
        b.push(r)
        if b.is_game_over():
            return None, f"the reply {after.san(r)} ends the game"
        tgt = target
        if target is not None and r.from_square == target:
            tgt = r.to_square
        g = _best_net(b, tgt, counters) - took
        worst = g if worst is None else min(worst, g)
    if worst is None:
        return None, "no reply that is not a check"
    return worst, ""


def _null(board: chess.Board) -> chess.Board | None:
    """*board* with the side to move passing (the other side to move), or None where that is not a legal position."""
    if board.is_check():
        return None
    b = board.copy(stack=False)
    b.turn = not b.turn
    b.ep_square = None
    return b if b.is_valid() else None


def _prev_capture_by_other(rows: Mapping[int, Mapping], ply: int) -> bool:
    """The other side's last move was a capture, or the move captures on a square a capture of the last three plies
    landed on: the move is part of an exchange (EXPLAIN-2's G090, J032)."""
    prev = rows.get(ply - 1)
    if prev is None:
        return False
    pb = chess.Board(prev["fen_before"])
    if pb.is_capture(chess.Move.from_uci(prev["played_uci"])):
        return True
    to = chess.Move.from_uci(rows[ply]["played_uci"]).to_square
    for p in (ply - 2, ply - 3):
        r = rows.get(p)
        if r is not None:
            m = chess.Move.from_uci(r["played_uci"])
            if m.to_square == to and chess.Board(r["fen_before"]).is_capture(m):
                return True
    return False


def _good_line(rows: Mapping[int, Mapping], ply: int, depth: int | None, final_lines) -> GoodMove | None:
    """good_mates / good_wins: the stored best line from the move, proven (gate P)."""
    from zugzwang.core import coach as CO
    row = rows[ply]
    pv = _pv(row)
    if not pv or pv[0] != row["played_uci"]:
        return None
    fen = row["fen_before"]
    mover = chess.Board(fen).turn
    lr = read_line(fen, pv, mover, 0)
    if not CO.proven(lr):
        return None
    h = _hold_index(lr)
    core = pv[:h + 1]
    mated = bool(lr.mate and lr.mated is not None and lr.mated != lr.attacker)
    reply = pv[1] if len(core) >= 2 else None
    if reply is not None:
        why = _reply_contradicted(rows, ply, reply, final_lines)
        if why is not None:
            return None
    ev = [_engine_ev(row, core, depth, "the stored best line from the position before the move, which starts with it", ply),
          {"type": "INFERENCE", "rule": "gate P (coach.proven)", "facts": {
              "forcing_to_hold": forcing_to_hold(lr), "mate": mated, "gain": round(_attacker_gain(lr), 1),
              "theta": C.PV_MATERIAL_THETA, "reply_checked_against_next_ply": reply is not None}}]
    if mated:
        n = lr.mate_on
        if n is None or n < 2 or n > X.MATE_CUTOFF:
            return None
        return GoodMove("good_mates", f"This forces mate in {n}.", "engine", core, fen, [], [], ev)
    if decided(row["score_before_cp"], row["score_before_mate"], row["score_after_cp"], row["score_after_mate"]):
        return None
    # EXPLAIN-3 B (EXPLAIN-2's marks: a recapture called a win, an exchange miscounted, the piece's square, a reply that
    # saves the piece): no win after the other side's capture (it is an exchange), none in reply to a check; the piece
    # named stands on its square after the move and is taken there; and the board, against EVERY legal reply, gives at
    # least its value (_against_every_reply), not only the stored line's reply.
    board = chess.Board(fen)
    move = chess.Move.from_uci(pv[0])
    if board.is_check() or _prev_capture_by_other(rows, ply):
        return None
    after = board.copy(stack=False)
    after.push(move)
    theta = C.PV_MATERIAL_THETA - 0.05
    if board.is_capture(move):
        if board.is_en_passant(move):
            return None
        cap = board.piece_at(move.to_square)
        v = VALUE[cap.piece_type]
        if v < theta or X.see(board, move) < v - 0.05:
            return None                   # a pawn, or not won outright
        if any(after.gives_check(r) for r in after.legal_moves) or _best_net(after) >= 1:
            return None                   # the other side has a check or a capture of its own to answer with
        sq = chess.square_name(move.to_square)
        big = {"square": sq, "piece": cap.symbol().upper(), "colour": "white" if cap.color else "black", "index": 0}
        ev.append({"type": "BOARD", "fen": after.fen(), "squares": [sq],
                   "fact": f"the move takes the {NAMES[cap.piece_type]} on {sq} and nothing wins it back: no reply "
                           f"checks, and no capture of the other side's wins material"})
        return GoodMove("good_wins", f"This wins the {NAMES[cap.piece_type]} on {sq}.", "board+engine", core, fen,
                        [big], [sq], ev)
    took = _took(fen, core, len(core) - 1, mover)
    if not took:
        return None
    big = max(took, key=lambda t: VALUE[chess.Piece.from_symbol(t["piece"]).piece_type])
    pt = chess.Piece.from_symbol(big["piece"]).piece_type
    v = VALUE[pt]
    if v < theta:
        return None
    s = chess.parse_square(big["square"])
    here = after.piece_at(s)
    if here is None or here.piece_type != pt or here.color == mover:
        return None                       # the piece reached that square in the line: not where it stands (J020)
    if _best_net(board) >= v - 0.05:
        return None                       # as much was already to be taken before the move
    worst, _why = _against_every_reply(after)
    if worst is None or worst < max(theta, v - 0.05):
        return None                       # some reply saves it (or checks: not checked statically)
    ev.append({"type": "BOARD", "fen": after.fen(), "squares": [big["square"]],
               "fact": f"after the move, every legal reply of the other side still loses at least {v:g} points by "
                       f"static exchange on the next move"})
    return GoodMove("good_wins", f"This wins the {NAMES[pt]} on {big['square']}.", "board+engine", core, fen, [big],
                    [big["square"]], ev)

def _good_trap(rows: Mapping[int, Mapping], ply: int, depth: int | None, final_lines) -> GoodMove | None:
    """good_traps: a quiet move that traps a piece (the board), which the stored line then takes (the engine)."""
    row = rows[ply]
    pv = _pv(row)
    if not pv or pv[0] != row["played_uci"]:
        return None
    fen = row["fen_before"]
    board = chess.Board(fen)
    mover = board.turn
    move = chess.Move.from_uci(row["played_uci"])
    if board.is_capture(move) or board.gives_check(move) or board.is_check():
        return None                       # EXPLAIN-3 B: not in reply to a check (G105, J003, K006, K008: already stuck)
    if decided(row["score_before_cp"], row["score_before_mate"], row["score_after_cp"], row["score_after_mate"]):
        return None
    cands = X._trapped_candidates(board, move)
    if not cands:
        return None
    lr = read_line(fen, pv, mover, 0)
    if lr.stopped_at is not None and lr.stopped_at <= 2:
        return None
    gain = _attacker_gain(lr)
    if gain < C.PV_MATERIAL_THETA or lr.gain_held_from is None:
        return None
    net = _net_from_before_capture(rows, ply, lr)
    if net is not None and net < C.PV_MATERIAL_THETA - 0.05:
        return None
    after = board.copy(stack=False)
    after.push(move)
    for square, flights in cands:
        pc = after.piece_at(square)
        if pc is None or VALUE[pc.piece_type] < C.PV_MATERIAL_THETA:
            continue
        if _escapes(after, square):
            continue                     # round 1 of the markers: an escape, a trade of itself, or its attacker taken
        # EXPLAIN-3 B: against EVERY legal reply (a pawn that defends it, a trade, a block) the piece still falls for at
        # least its value less a pawn (G015, G110, K003, K020: defended or with a safe square; G067, G068: traded) ...
        # the piece falls for at least PV_MATERIAL_THETA (a knight or bishop: for at least 2, its value less a pawn it may take
        # on its way): 16...Rh6's queen goes for a rook (4), still a trapped queen (the run's named case)
        thr = min(C.PV_MATERIAL_THETA, VALUE[pc.piece_type] - 1) - 0.05
        worst, _why = _against_every_reply(after, target=square, counters=False)
        if worst is None or worst < thr:
            continue
        # ... and it was not lost already before the move (the mover passing instead)
        nb = _null(board)
        if nb is not None:
            w0, _ = _against_every_reply(nb, target=square, counters=False)
            if w0 is not None and w0 >= thr:
                continue
        # follow the piece through the stored line: the mover must take it (where it stands or where it ran)
        b = board.copy(stack=False)
        where = square
        taken_at = None
        for i, u in enumerate(pv[:12]):
            mv = chess.Move.from_uci(u)
            if mv not in b.legal_moves:
                break
            if b.turn != mover and mv.from_square == where:
                where = mv.to_square
            elif b.turn == mover and i > 0 and mv.to_square == where and b.is_capture(mv):
                taken_at = i
                break
            b.push(mv)
        if taken_at is None:
            continue
        reply = pv[1] if len(pv) >= 2 else None
        if reply is not None and _reply_contradicted(rows, ply, reply, final_lines) is not None:
            return None
        line = pv[:taken_at + 1]
        sq = chess.square_name(square)
        took = [{"square": chess.square_name(where), "piece": pc.symbol().upper(),
                 "colour": "white" if pc.color else "black", "index": taken_at}]
        exits = sorted(chess.square_name(s) for s in flights if s != square)
        ev = [{"type": "BOARD", "fen": after.fen(), "squares": [sq, *exits],
               "fact": f"after the move the {NAMES[pc.piece_type]} on {sq} is attacked and every square it can go to "
                       f"({', '.join(exits) or 'none'}) is attacked"},
              _engine_ev(row, line, depth, "the stored best line from the position before the move: it takes the piece", ply),
              {"type": "INFERENCE", "rule": "trapped piece (explain._trapped_candidates) + the stored line takes it",
               "facts": {"gain": round(gain, 1), "theta": C.PV_MATERIAL_THETA, "taken_at_move": taken_at + 1,
                         "reply_checked_against_next_ply": reply is not None}}]
        return GoodMove("good_traps", f"This traps the {NAMES[pc.piece_type]} on {sq}.", "board+engine", line, fen,
                        took, [sq, *exits], ev)
    return None


def _record_events(record, ply: int) -> list:
    if record is None:
        return []
    return [e for e in getattr(record, "events", []) if e.ply == ply]


def _threat_holds(b: chess.Board, idea) -> bool | None:
    """Does the idea's threat work on *b* (the threatening side to move)? Statically: a mate idea's line replays legally to
    mate; a material idea's first move is a capture winning at least PV_MATERIAL_THETA by static exchange. None where the
    key move is not legal on *b*."""
    k = chess.Move.from_uci(idea.line[0])
    if k not in b.legal_moves:
        return None
    if idea.mate:
        bb = b.copy(stack=False)
        for u in idea.line:
            m = chess.Move.from_uci(u)
            if m not in bb.legal_moves:
                return False
            bb.push(m)
        return bb.is_checkmate()
    return b.is_capture(k) and X.see(b, k) >= C.PV_MATERIAL_THETA - 0.05


def _threat_gain_before(b: chess.Board, idea) -> str:
    """"mate", "to win the knight": the most valuable piece the threat's line (from *b*, the threatening side to move) takes
    whose value the idea's net value covers; else "to win material"."""
    if idea.mate:
        return "mate"
    bb = b.copy(stack=False)
    attacker = bb.turn
    best = None
    for u in list(idea.line) + list(idea.follow_up or []):
        mv = chess.Move.from_uci(u)
        if mv not in bb.legal_moves:
            break
        if bb.turn == attacker and bb.is_capture(mv) and not bb.is_en_passant(mv):
            pc = bb.piece_at(mv.to_square)
            if pc is not None and VALUE[pc.piece_type] <= (idea.value or 0) + 0.5 and VALUE[pc.piece_type] >= 3 \
                    and (best is None or VALUE[pc.piece_type] > VALUE[best.piece_type]):
                best = pc
        bb.push(mv)
    return f"to win the {NAMES[best.piece_type]}" if best is not None else "to win material"


def _threat_gain(b: chess.Board, idea) -> str:
    """"mate", "to win the knight": the piece the threat's first move takes, on its square on *b* (the threatening side to move), where
    the exchange there nets its value; else "to win material" (EXPLAIN-FIX F6, 2026-12-26: a piece the threat only attacks next was
    named, "Rdxe5, which threatened to win the rook")."""
    if idea.mate:
        return "mate"
    from zugzwang.core import claim_truth as T
    if not T.PARRIES:
        return _threat_gain_before(b, idea)
    k = chess.Move.from_uci(idea.line[0])
    pc = b.piece_at(k.to_square)
    if pc is not None and k in b.legal_moves and X.see(b, k) >= T.enough(T.value(pc.piece_type)) - 0.05:
        return f"to win the {NAMES[pc.piece_type]}"
    return "to win material"


def _still_falls(rows: Mapping[int, Mapping], ply: int, idea, final_lines=None) -> str | None:
    """EXPLAIN-FIX F7: why the stored line after the move shows the threat was not stopped, or None: the same capture is played later on
    it, the piece the threat was on is taken at a loss, or the threatened side is mated."""
    from zugzwang.core import claim_truth as T
    if not T.PARRIES:
        return None
    row, nxt = rows[ply], rows.get(ply + 1)
    line = _pv(nxt) if nxt is not None else list(final_lines[0]["uci"]) if final_lines and final_lines[0].get("uci") else []
    if not line:
        return None
    r = T.replay(row["fen_before"], [row["played_uci"], *line])
    them = not r.boards[0].turn
    if r.winner == them:
        return "mated on the line"
    if idea.mate:
        return None
    k = chess.Move.from_uci(idea.line[0])
    if any(m == k and r.boards[i].turn == them for i, m in enumerate(r.moves)):
        return "the same capture comes later on the line"
    m0 = r.moves[0] if r.moves else None
    unit = m0.from_square if m0 is not None and m0.to_square == k.to_square else k.to_square
    cap = r.taken(unit, them, 1)
    if cap is not None and r.kept(them, cap.i, r.bal(0, them)) >= 1 - T.EPS:
        return "the piece falls later on the line"
    return None


def parry_silenced(rows: Mapping[int, Mapping], ply: int, record, final_lines=None) -> bool:
    """Whether F7 silenced "This stops ..." at *ply*: the effects line stays what it was beside it (`move_effects.line.game_line`)."""
    from zugzwang.core import claim_truth as T
    return (T.PARRIES and "good_parries" in ENABLED_RULES and rows[ply].get("classification") in GOOD_LABELS
            and _good_parry(rows, ply, record, final_lines) is None
            and _good_parry(rows, ply, record, final_lines, f7=False) is not None)


def _good_parry(rows: Mapping[int, Mapping], ply: int, record, final_lines=None, f7: bool = True) -> GoodMove | None:
    """good_parries: the record's PARRIED at this ply, the mover being the defender. EXPLAIN-3 B (EXPLAIN-2's marks: a
    check that only delays, a recapture called a defence, a counter-attack, the wrong threat named): the move is no check
    and no capture; the threat works on the board before it (the mover passing) and is the biggest there; after the move
    it no longer works, nothing else of the mover's hangs, the move creates no threat of its own, and the other side's
    next move (played or the stored best) is not the threat's move anyway."""
    from zugzwang.core import explain_setup as W
    row = rows[ply]
    board = chess.Board(row["fen_before"])
    move = chess.Move.from_uci(row["played_uci"])
    if board.gives_check(move) or board.is_capture(move) or board.is_check():
        return None
    after = board.copy(stack=False)
    after.push(move)
    before_null = _null(board)
    if before_null is None:
        return None
    mover = "white" if board.turn == chess.WHITE else "black"
    nxt = rows.get(ply + 1)
    ideas = {i.key: i for i in getattr(record, "ideas", [])} if record is not None else {}
    for e in _record_events(record, ply):
        if e.kind != "PARRIED" or e.side != mover:
            continue
        idea = ideas.get(e.idea)
        if idea is None or not idea.line:
            continue
        if _threat_holds(before_null, idea) is not True:
            continue                      # not a threat on the board before the move
        if not idea.mate and _best_net(before_null) > X.see(before_null, chess.Move.from_uci(idea.line[0])) + 0.05:
            continue                      # a bigger threat stood there: this one is not the point (G113)
        if _threat_holds(after, idea):
            continue                      # it still works after the move (G013, G069, G081)
        if f7 and _still_falls(rows, ply, idea, final_lines) is not None:
            continue                      # EXPLAIN-FIX F7: the stored line shows it was not stopped
        if _best_net(after) >= 1:
            continue                      # the other side still wins material (or mates) after the move
        an = _null(after)
        if an is None or _best_net(an) >= 1:
            continue                      # the move attacks something itself: a counter-attack (G081)
        if nxt is not None and idea.line[0] in (nxt.get("played_uci"), nxt.get("best_uci")):
            continue                      # the other side plays it (or the engine would) anyway
        # EXPLAIN-3 B round 1 on the fresh sample (N082: "Rxd1#" named from an older board; N045, N079: "win the rook" where
        # the threat nets a knight): the threat's move is written on the board before this move, and what it threatened
        # is the piece its line takes that its net value covers
        text = f"This stops {W.side_name(idea.side)}'s {before_null.san(chess.Move.from_uci(idea.line[0]))}, which threatened " \
               f"{_threat_gain(before_null, idea)}."
        ev = [{"type": "ENGINE", "ply": ply, "depth": next((x.data.get("depth") for x in e.evidence
                                                                   if x.type == "ENGINE"), None),
               "rank": "null", "line": list(idea.anatomy), "fen": idea.fen,
               "what": "a null-move search: what the other side would play if this side passed"},
              {"type": "BOARD", "fen": after.fen(), "squares": [idea.line[0][2:4]],
               "fact": "on the board before the move (this side passing) the threat works; after it, it does not, and "
                       "nothing of this side's can be taken for material"},
              {"type": "GAME", "plies": [ply], "moves": [row["played_uci"]]},
              {"type": "INFERENCE", "rule": "the event record's PARRIED (timeline.py), checked on the board",
               "facts": {"idea": e.idea, "certainty": e.certainty}}]
        tsq = chess.Move.from_uci(idea.line[0]).to_square
        att = [{"from": chess.square_name(s), "to": chess.square_name(tsq)}
               for s in sorted(before_null.attackers(before_null.turn, tsq))]
        return GoodMove("good_parries", text, "inference", list(idea.line), idea.fen, [], [], ev, attackers=att)
    return None

def _good_setup(rows: Mapping[int, Mapping], ply: int, record) -> GoodMove | None:
    """good_setup (EXPLAIN_SETUP on only): the mover's own move completed the set-up of its idea."""
    from zugzwang.core import explain_setup as W
    ideas = {i.key: i for i in getattr(record, "ideas", [])} if record is not None else {}
    for e in _record_events(record, ply):
        if e.kind != "SET_UP" or e.actor != "set_up_by" or not e.completes:
            continue
        idea = ideas.get(e.idea)
        if idea is None:
            continue
        ev = [x.to_dict() for x in e.evidence]
        return GoodMove("good_setup", W.setup_sentence(e, idea), "board+game+engine", list(idea.line), idea.fen, [],
                        sorted({s for x in ev if x.get("type") == "BOARD" for s in x.get("squares", [])}), ev)
    return None


def good_move(rows: Mapping[int, Mapping], ply: int, *, depth: int | None = None, final_lines=None, record=None,
              setup: bool = False) -> GoodMove | None:
    """The one sentence a good-or-better move gets from its idea, or None (precedence: mates, traps, wins, parries, the
    set-up)."""
    row = rows[ply]
    if row.get("classification") not in GOOD_LABELS:
        return None
    got = _good_line(rows, ply, depth, final_lines)
    if got is not None and got.rule == "good_mates":
        return got
    trap = _good_trap(rows, ply, depth, final_lines) if "good_traps" in ENABLED_RULES else None
    if trap is not None:
        return trap
    if got is not None and got.rule in ENABLED_RULES:
        return got
    parry = _good_parry(rows, ply, record, final_lines) if "good_parries" in ENABLED_RULES else None
    if parry is not None:
        return parry
    if setup:
        return _good_setup(rows, ply, record)
    return None
