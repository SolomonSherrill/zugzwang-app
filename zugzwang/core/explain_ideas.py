"""EXPLAIN-2 C: good moves explained by their ideas (EXPLANATIONS.md "EXPLAIN-2", C; ROADMAP 6a), behind core/card.py's
EXPLAIN_IDEAS (off until the owner's read, review/reads/EXPLAIN-2-good-moves.md, 18 of 20).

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
#: Coach themes named as the tactic in a "wins" sentence ("This fork wins the rook on a8.").
TACTIC_WORD = {"fork": "fork", "knightFork": "fork", "pin": "pin", "skewer": "skewer",
               "discoveredAttack": "discovered attack", "doubleCheck": "double check"}
RULES = ("good_mates", "good_traps", "good_wins", "good_parries", "good_setup")
#: The rules at or above the 0.90 bar by the independent markers (EXPLANATIONS.md "EXPLAIN-2 as built", C; the marks in
#: review/scratch/explain2/ideas_precision_marks_round*.tsv): a rule below it is dropped and listed. good_parries 22/30 in
#: round 1 (a check that only delays the threat, a recapture called a defence, a counter-attack): dropped. good_wins 26/30 in
#: round 1, 23/30 in round 2 after its fixes (an exchange's count misread, the piece's square, a trade): dropped. good_traps
#: 23/30 in round 1; after its fixes 37/44 over all of today's trap sentences (a piece already stuck before a reply to check,
#: a double attack, a defended piece): dropped. Kept: good_mates (29/30); good_setup behind EXPLAIN_SETUP.
ENABLED_RULES: frozenset[str] = frozenset({"good_mates", "good_setup"})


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


def _exchange_pieces(rows: Mapping[int, Mapping], ply: int, core: Sequence[str]) -> tuple[list[str], list[str]]:
    """What the mover takes and gives over the other side's capture just before and the proof's line, the same kinds
    cancelled (a rook for a rook is no news), largest first: (took, gave) as piece letters."""
    from collections import Counter
    prev = rows[ply - 1]
    b = chess.Board(prev["fen_before"])
    mover = chess.Board(rows[ply]["fen_before"]).turn
    took, gave = Counter(), Counter()
    for u in [prev["played_uci"], *core]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        cap = chess.Piece(chess.PAWN, not b.turn) if b.is_en_passant(m) else b.piece_at(m.to_square)
        if cap is not None and b.is_capture(m):
            (took if b.turn == mover else gave)[cap.symbol().lower()] += 1
        b.push(m)
    t, g = took - gave, gave - took
    order = "qrbnp"
    return sorted(t.elements(), key=order.index), sorted(g.elements(), key=order.index)


def _escapes(after: chess.Board, square: int) -> bool:
    """The piece on *square* (its side to move) is not lost: it has a move (a capture included) to a square where the
    other side cannot win material taking it (static exchange), or the defender can take one of its attackers without
    losing material."""
    from zugzwang.core.explain import see
    pc = after.piece_at(square)
    if pc is None:
        return True
    val = VALUE[pc.piece_type]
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


def _themes(fen: str, line: Sequence[str], prev: Mapping | None) -> list[str]:
    from zugzwang.core import coach as CO
    setup = (prev["fen_before"], prev["played_uci"]) if prev else (None, None)
    try:
        return CO.line_themes(fen, list(line), *setup)
    except Exception:            # a theme tagger's failure must not cost the sentence's proof
        return []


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
    net = _net_from_before_capture(rows, ply, lr)
    if net is not None and net < C.PV_MATERIAL_THETA - 0.05:
        return None                       # it only takes back what the other side's capture took: an exchange
    took = _took(fen, core, len(core) - 1, mover)
    if not took:
        return None
    big = max(took, key=lambda t: VALUE[chess.Piece.from_symbol(t["piece"]).piece_type])
    pt = chess.Piece.from_symbol(big["piece"]).piece_type
    if VALUE[pt] < C.PV_MATERIAL_THETA:
        return None
    # round 1 of the markers (2026-11-30): the theme tagger's tactic names were wrong twice in 30, so no tactic is named;
    # after the other side's capture the move's gain is an exchange's, worded as one ("wins a queen for a rook")
    if net is not None:
        took_n, gave_n = _exchange_pieces(rows, ply, core)
        if not took_n:
            return None
        from zugzwang.core.explain_text import piece_list
        text = f"This wins {piece_list(took_n)}" + (f" for {piece_list(gave_n)}." if gave_n else ".")
        return GoodMove("good_wins", text, "engine", core, fen, [big], [], ev)
    text = f"This wins the {NAMES[pt]} on {big['square']}."
    return GoodMove("good_wins", text, "engine", core, fen, [big], [], ev)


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
    if board.is_capture(move) or board.gives_check(move):
        return None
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


def _good_parry(rows: Mapping[int, Mapping], ply: int, record) -> GoodMove | None:
    """good_parries: the record's PARRIED at this ply, the mover being the defender."""
    from zugzwang.core import explain_setup as W
    row = rows[ply]
    mover = "white" if chess.Board(row["fen_before"]).turn == chess.WHITE else "black"
    ideas = {i.key: i for i in getattr(record, "ideas", [])} if record is not None else {}
    for e in _record_events(record, ply):
        if e.kind != "PARRIED" or e.side != mover:
            continue
        idea = ideas.get(e.idea)
        if idea is None or not idea.line:
            continue
        threat = W.tactic_words(idea)                  # "White's fork Nc7+, which wins the rook"
        threat = threat.replace(", which mates", ", which threatened mate").replace(", which wins", ", which threatened to win")
        text = f"This stops {threat}."
        ev = [{"type": "ENGINE", "ply": ply, "depth": next((x.data.get("depth") for x in e.evidence
                                                                   if x.type == "ENGINE"), None),
               "rank": "null", "line": list(idea.line), "fen": idea.fen,
               "what": "a null-move search: what the other side would play if this side passed"},
              {"type": "GAME", "plies": [ply], "moves": [row["played_uci"]]},
              {"type": "INFERENCE", "rule": "the event record's PARRIED (timeline.py)",
               "facts": {"idea": e.idea, "certainty": e.certainty,
                         "after the move": "the stored line after it holds no forcing win for the other side"}}]
        return GoodMove("good_parries", text, "inference", list(idea.line), idea.fen, [], [], ev)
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
    parry = _good_parry(rows, ply, record) if "good_parries" in ENABLED_RULES else None
    if parry is not None:
        return parry
    if setup:
        return _good_setup(rows, ply, record)
    return None
