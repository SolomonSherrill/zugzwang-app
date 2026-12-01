"""EXPLAIN-2 B: the set-up record in plain words (TIMELINE.md "The set-up fixes"; the owner's wording fixes 2–4).

Fixed templates over the stored record's own fields (an Idea and a SET_UP Event, or their stored dicts) and the boards its
evidence names; nothing here decides anything new:
- a capture of a guard says so ("took the bishop that guarded g2"), a guard moved away says so, and only otherwise "left
  nothing guarding";
- a forced move's credit names the forcing move and the reply ("21.Rxe8+ forced 21...Rxe8 (a recapture), which took the rook
  that guarded e1");
- when the tactic became possible is worded from the move ("from 20...Qg3 on"), never the next move number;
- a threat in plain words ("White threatened Rxb3, winning the queen on b3"), never "if the other side had passed".

The card's set-up sentence (`setup_sentence`) is shown only behind core/card.py's EXPLAIN_SETUP: on since EXPLAIN-4 C for
"allowed by" (the record holds no "set up by", timeline.ENABLED_ACTORS).
"""
from __future__ import annotations

import re
from typing import Mapping, Sequence

import chess

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
         chess.QUEEN: "queen", chess.KING: "king"}
_LETTER = {"p": chess.PAWN, "n": chess.KNIGHT, "b": chess.BISHOP, "r": chess.ROOK, "q": chess.QUEEN, "k": chess.KING}
_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
FORCED_WORDS = {"recapture": "a recapture", "reply to check": "the reply to check", "only move": "the only move"}
#: The coach themes named as a tactic in plain words; any other theme is described by what the line wins.
TACTIC_NAMES = {"fork": "fork", "knightFork": "knight fork", "pin": "pin", "skewer": "skewer",
                "discoveredAttack": "discovered attack", "doubleCheck": "double check", "backRankMate": "back-rank mate",
                "smotheredMate": "smothered mate", "trappedPiece": "trap"}


def _g(x, k, default=None):
    return x.get(k, default) if isinstance(x, Mapping) else getattr(x, k, default)


def numbered(fen: str, uci: str) -> str:
    """"16...Bb5" / "17.e4"."""
    b = chess.Board(fen)
    mv = chess.Move.from_uci(uci)
    return f"{b.fullmove_number}{'.' if b.turn == chess.WHITE else '...'}{b.san(mv)}"


def side_name(side: str | bool) -> str:
    if isinstance(side, bool):
        return "White" if side == chess.WHITE else "Black"
    return side.capitalize()


def _evidence(event, kind: str) -> list[dict]:
    out = []
    for e in _g(event, "evidence") or []:
        d = e if isinstance(e, Mapping) else e.to_dict()
        if d.get("type") == kind:
            out.append(d)
    return out


def _squares(fact: str) -> list[str]:
    return re.findall(r"\b[a-h][1-8]\b", fact)


def _guard_words(board: chess.Board, mv: chess.Move, sq: str, mover: str, defender: bool) -> str | None:
    """A capture of a piece of the defender's (the side the tactic hits) that guarded *sq*: the plain words, or None."""
    s = chess.parse_square(sq)
    cap = board.piece_at(mv.to_square) if not board.is_en_passant(mv) else chess.Piece(chess.PAWN, not board.turn)
    if cap is not None and cap.color == defender and cap.color != board.turn and board.is_capture(mv):
        cap_sq = mv.to_square if not board.is_en_passant(mv) else chess.square(chess.square_file(mv.to_square),
                                                                               chess.square_rank(mv.from_square))
        if s in board.attacks(cap_sq) or cap_sq == s:
            if cap_sq != s:
                return f"{mover} took the {NAMES[cap.piece_type]} that guarded {sq}"
    pc = board.piece_at(mv.from_square)
    if pc is not None and s in board.attacks(mv.from_square):
        after = board.copy(stack=False)
        after.push(mv)
        if s not in after.attacks(mv.to_square) and pc.color != board.turn:
            return None
    return None


def _moved_guard(board: chess.Board, mv: chess.Move, sq: str, defender: bool) -> str | None:
    """The move took a guard of *sq* away from it (the guard belongs to *defender*, the side the tactic hits)."""
    s = chess.parse_square(sq)
    pc = board.piece_at(mv.from_square)
    if pc is None or pc.color != defender or s not in board.attacks(mv.from_square) or mv.to_square == s:
        return None
    after = board.copy(stack=False)
    after.push(mv)
    if s in after.attacks(mv.to_square):
        return None
    return NAMES[pc.piece_type]


def _change(board: chess.Board, mv: chess.Move, rule: str, fact: str, mover: str, beneficiary: str) -> str:
    """One precondition the move turned, in plain words, on the board the move was played from."""
    sq = _squares(fact)
    pcs = re.findall(r"\b(pawn|knight|bishop|rook|queen|king)\b", fact)
    defender = chess.WHITE if beneficiary.lower() == "black" else chess.BLACK
    if rule == "P1.arrival":
        # EXPLAIN-3 C round 1 (T027, T082): the arriving piece is the beneficiary's, whoever made the last move of a forced
        # chain; a capture on arrival says so (T007)
        who = beneficiary
        s0 = chess.parse_square(sq[0])
        if mv.to_square == s0 and board.is_capture(mv) and board.piece_at(s0) is not None:
            return (f"{who} took the {NAMES[board.piece_at(s0).piece_type]} on {sq[0]} with the {pcs[0]}, from where it "
                    f"goes to {sq[1]}")
        return f"{who} brought the {pcs[0]} to {sq[0]}, from where it goes to {sq[1]}"
    if rule == "P3.target":
        # the target is the side the tactic hits (T003's "White put the pawn" kept; a forced chain never misnames it)
        return f"{side_name(defender)} put the {pcs[0]} on {sq[0]}, where the tactic hits it"
    if rule in ("P4.loose", "P4.landing", "P4.landing_line", "P4.outnumbered"):
        target = sq[0]
        g = _guard_words(board, mv, target, mover, defender)
        if g is not None:
            return g
        moved = _moved_guard(board, mv, target, defender)
        if moved is not None:
            return f"{mover} moved away the {moved} that guarded {target}"
        if rule == "P4.loose":
            return f"{mover}'s move left nothing guarding the {pcs[0]} on {target}"
        return f"{mover}'s move left nothing guarding {target}, where the {pcs[0]} goes"
    if rule == "P7.line_works":
        used = set(sq[2:])
        pc = board.piece_at(mv.from_square)
        name = NAMES[pc.piece_type] if pc else "piece"
        if chess.square_name(mv.to_square) in used:
            return f"{mover} put the {name} on {chess.square_name(mv.to_square)}, which the tactic uses"
        if chess.square_name(mv.from_square) in used:
            return f"{mover}'s {name} left {chess.square_name(mv.from_square)}, which opened the way for the tactic"
        return f"{mover}'s move changed {' and '.join(sorted(used)) or 'a square'}, which the tactic uses"
    return fact


def what_changed(event, idea) -> str:
    """What the credited move changed, in plain words (fix 2: a capture of a guard says so; a forced move names the move
    that forced it)."""
    board_ev = _evidence(event, "BOARD")
    game_ev = _evidence(event, "GAME")
    inf = (_evidence(event, "INFERENCE") or [{}])[0].get("reasons", {})
    fen = board_ev[0]["fen"]
    moves = game_ev[0]["moves"]
    beneficiary = side_name(_g(idea, "side"))
    board = chess.Board(fen)
    mover = side_name(board.turn)
    forced = inf.get("forced_reply") or []
    pre = _g(event, "preconditions") or []
    # the change was made by the last move of the GAME evidence (the reply, when forced), on its own board
    b = board.copy(stack=False)
    for u in moves[:-1]:
        b.push_uci(u)
    last = chess.Move.from_uci(moves[-1])
    who = side_name(b.turn)
    # one phrase per distinct change, most specific first (a target's arrival, a guard, the launch square)
    order = {"P3.target": 0, "P4.loose": 1, "P4.landing": 2, "P4.landing_line": 3, "P1.arrival": 4, "P7.line_works": 5}
    seen, parts = set(), []
    for p in sorted(pre, key=lambda p: order.get(p["rule"], 9)):
        w = _change(b, last, p["rule"], p["fact"], who, beneficiary)
        if w not in seen:
            seen.add(w)
            parts.append(w)
        if len(parts) == 2:
            break
    parts = _merge_guards(parts)
    text = "; ".join(parts)
    if forced:
        chain = list(reversed(forced))          # oldest first: the move after the credited one
        lead = numbered(fen, moves[0])
        steps = []
        for i, c in enumerate(chain, 1):
            if i >= len(moves):
                break
            san = numbered(_board_before(board, moves, i).fen(), moves[i])
            steps.append(f"{san} ({FORCED_WORDS.get(c['why'], c['why'])})")
        return f"{lead} forced {', which forced '.join(steps)}; then {text}"
    return text


def _merge_guards(parts: list[str]) -> list[str]:
    """"took the rook that guarded e1" and "took the rook that guarded e2" as one: "took the rook that guarded e1 and e2"."""
    out: list[str] = []
    for p in parts:
        m = re.match(r"^(.* that guarded) ([a-h][1-8])$", p)
        if m and out:
            m0 = re.match(r"^(.* that guarded) (.+)$", out[-1])
            if m0 and m0.group(1) == m.group(1):
                out[-1] = f"{m0.group(1)} {m0.group(2)} and {m.group(2)}"
                continue
        out.append(p)
    return out


def _board_before(board: chess.Board, moves: Sequence[str], i: int) -> chess.Board:
    b = board.copy(stack=False)
    for u in moves[:i]:
        b.push_uci(u)
    return b


def _mates_at_once(idea) -> bool:
    """The tactic's first move is itself mate (EXPLAIN-4 B, his R3: else the sentence says "which leads to mate")."""
    start = (_g(idea, "source") or {}).get("start") or {}
    if start.get("kind") == "line" and start.get("line") and start.get("fen"):
        fen, first = start["fen"], start["line"][0]
    else:
        fen, first = _g(idea, "fen"), (list(_g(idea, "line") or []) or [None])[0]
    if not fen or not first:
        return False
    b = chess.Board(fen)
    mv = chess.Move.from_uci(first)
    if mv not in b.legal_moves:
        return False
    b.push(mv)
    return b.is_checkmate()


def _gain_words(idea) -> str:
    """What the idea wins: "mates" (the tactic's first move mates) or "leads to mate" (it ends in mate later: EXPLAIN-4 B,
    the owner's R3), or the piece the tactic wins ("wins the queen"), else the material. EXPLAIN-3 C round 1: read from the
    tactic's own start line when it began earlier (T047, T089); the piece named is the first piece (a knight or more, never
    one promoted in the line: T008) the attacker takes after the tactic's first move, or that move's own capture, not the most
    valuable capture anywhere in the line (T077, T089) (timeline.named_gain). EXPLAIN-4 B (his R7): the piece the record
    checked against every reply (the tactic's "wins", timeline.gain_holds) when it has one."""
    if _g(idea, "mate"):
        return "mates" if _mates_at_once(idea) else "leads to mate"
    tac = (_g(idea, "source") or {}).get("tactic") or {}
    if tac.get("wins"):
        return f"wins the {tac['wins']}"
    from zugzwang.core.timeline import named_gain
    start = (_g(idea, "source") or {}).get("start") or {}
    if start.get("kind") == "line" and start.get("line") and start.get("fen"):
        fen, line = start["fen"], list(start["line"])
    else:
        fen = _g(idea, "fen")
        line = list(_g(idea, "line") or []) + list(_g(idea, "follow_up") or [])
    _at, got = named_gain(fen, line)
    if got is not None:
        return f"wins the {NAMES[got.piece_type]}"
    v = _g(idea, "value") or 0
    return f"wins {v:g} points of material"


def tactic_words(idea, named: bool = True) -> str:
    """"Black's fork Bxc4, which wins the rook" / "White's Qxa7#, which mates": the tactic's name as the board shows it
    (EXPLAIN-3 C: timeline.tactic_of, stored on the idea as source["tactic"]: fork, skewer, pin, discovered attack or
    check; never the theme tagger's), the key move, and what the line wins (fix 4: plain words)."""
    tac = (_g(idea, "source") or {}).get("tactic") if named else None
    name = tac["kind"] if tac and tac.get("kind") not in (None, "mate") else None
    fen = _g(idea, "fen")
    key = chess.Board(fen).san(chess.Move.from_uci(_g(idea, "line")[0]))
    start = (_g(idea, "source") or {}).get("start") or {}
    if start.get("kind") == "line" and start.get("line") and start.get("fen"):
        # the tactic began earlier (fix 1d): its own first move is the one named
        key = chess.Board(start["fen"]).san(chess.Move.from_uci(start["line"][0]))
    side = side_name(_g(idea, "side"))
    return f"{side}'s {name + ' ' if name else ''}{key}, which {_gain_words(idea)}"


def when_words(prev_fen: str | None, prev_uci: str | None, threat: bool, side: str) -> str:
    """When it became possible, worded from the move after which it was (fix 3): "from 20...Qg3 on". For a threat
    (fix 4): "threatened from 30.Rb1 on"."""
    if not prev_fen or not prev_uci:
        return "from the start"
    mv = numbered(prev_fen, prev_uci)
    return f"{side_name(side)} threatened it from {mv} on" if threat else f"possible from {mv} on"


def setup_sentence(event, idea) -> str:
    """The card's sentence for a SET_UP (behind EXPLAIN_SETUP): "This set up Black's fork Bxc4, which wins the rook." /
    "This allowed White's Qxa7#, which mates." / "This allowed White's Qxg6+, which leads to mate." A contributing move
    "helped set up"."""
    actor = _g(event, "actor")
    completes = bool(_g(event, "completes"))
    verb = ("set up" if completes else "helped set up") if actor == "set_up_by" else \
        ("allowed" if completes else "helped allow")
    return f"This {verb} {tactic_words(idea)}."
