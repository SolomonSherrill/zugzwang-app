"""POS-2 C: the engine's plans on Review's card (POSITIONAL.md "POS-2", C), behind core/card.py's POS_PLANS (off until the
owner's read). Imported by core/card.py only while the switch is on.

One short line beside the card's sentence, worded as what the engine's line does, for the features that passed L5 on the
fresh sample (PLAN_RULES), drawn from the stored line and the board (never from the feature alone): the move's stored best
line (`move_analyses.pv_uci`, rank 1, the run's depth) from the position before the move, whose beneficiary is the mover; the
feature must hold on that board (zugzwang/positional/tight.py's targets) and the line's move must do what the rule says within
K = 10 plies (`tight.hit_at`). One at most per card: the first by the line's order, ties by PLAN_RULES' order.

Gates on every plan line (POSITIONAL.md "Gates on every plan line"):
- gate P's conditions that apply to a line: the position not already decided (`pv_reading.decided` on the ply's stored scores);
  the line legal from the position, the move within it (hit_at replays it);
- the conditions L5 judged the sentences under: T1 (POS-1's tactics proxy) silent from the start through the line's first K
  plies (the quiet positions);
- the stored next ply must not contradict it: where the line's first move is the move played and the plan's move comes after
  the opponent's reply, that reply must be ply N+1's stored best, or, played, not labelled an error, or, not played, within
  the non-error band of ply N+1's stored lines (`explain_text.capture_is_an_error`, `next_ply_contradicts`'s test); on the
  game's last ply the run's final lines. Where the move played differs from the line's first move the line is a better move's
  and ply N+1 is another position: nothing to check against, the line stands on the gates above.
"""
from __future__ import annotations

from typing import Mapping, Sequence

import chess

from zugzwang.positional import context as Cx
from zugzwang.positional import tight as T

#: The rules whose sentences passed L5 on fresh B (POSITIONAL.md "POS-2", B's ladder), in the order that breaks ties.
PLAN_RULES: tuple[str, ...] = ("P", "Wa", "Ka")

#: EXPLAIN-2 E (POSITIONAL.md "EXPLAIN-2 E", owner 2026-11-30 "yes, i agree"): no plan line in a tactical or defensive moment.
#: How many plies past the plan's move the line (and the event record) is searched for a forcing gain or a mate: chosen on
#: half A of the owner's games (coach.half_of), judged on half B (review/scratch/explain2/plans_measure.out): on half A's 261
#: card lines, W = 0, 2, 4, 6, 8 silenced 173, 192, 197, 200, 204; 2 is the smallest after which two more plies add under 5%.
TACTIC_WINDOW = 2
#: The silencing conditions, in the order they are tested (the measurement counts the first that fires).
SILENCE = ("the plan's move is a check or a mate", "the piece that moves was attacked",
           "the move answers a threat", "the line holds a forcing gain or a mate")


def quiet_line(board: chess.Board, line: Sequence[str], k: int = T.K) -> bool:
    """T1 fires at no position from the start through the line's first k plies (before each move): L5's quiet positions
    (tools/pos2/l4_tight.py `quiet`, the same definition)."""
    b = board.copy(stack=False)
    if Cx.tactical_flags(b)["T1"]:
        return False
    for u in list(line)[:k]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        if b.is_game_over():
            break
        if Cx.tactical_flags(b)["T1"]:
            return False
    return True


def _opp_threat(board: chess.Board) -> tuple[str, int]:
    """The other side's threat on *board* (the mover to move), as if the mover passed: ("mate", 0) for a mate in one,
    ("capture", gain) for its best capture by SEE (gain >= 1), else ("", 0). None of it with the mover in check."""
    if board.is_check():
        return "", 0
    b = board.copy(stack=False)
    b.turn = not b.turn
    b.ep_square = None
    if not b.is_valid():
        return "", 0
    for m in b.legal_moves:
        b.push(m)
        mate = b.is_checkmate()
        b.pop()
        if mate:
            return "mate", 0
    g = Cx.best_see(b)
    return ("capture", g) if g >= 1 else ("", 0)


def _attacked(board: chess.Board, square: int) -> bool:
    """The piece on *square* (the side to move's) is attacked so that the other side wins material taking it (SEE >= 1)."""
    b = board.copy(stack=False)
    b.turn = not b.turn
    b.ep_square = None
    return any(m.to_square == square and Cx.see(b, m) >= 1 for m in b.generate_legal_captures())


def tactical_moment(row: Mapping, pv: Sequence[str], at: int, *, ply: int | None = None, record=None,
                    window: int = TACTIC_WINDOW) -> str | None:
    """Why the plan line is silent here (EXPLAIN-2 E, POSITIONAL.md "EXPLAIN-2 E"), or None: the first of SILENCE that
    holds. The plan's move is pv[at], from the position before the move (row's fen_before) along the stored line."""
    from zugzwang.core import coach as CO
    from zugzwang.core.pv_reading import read_line
    b = chess.Board(row["fen_before"])
    mover = b.turn
    for u in pv[:at]:
        b.push_uci(u)
    mv = chess.Move.from_uci(pv[at])
    # 1. a check or a mate
    if b.gives_check(mv):
        return SILENCE[0]
    # 2. the piece or pawn that moves was attacked before it moved (SEE on its square)
    if _attacked(b, mv.from_square):
        return SILENCE[1]
    # 3. the move answers a threat: the other side's null-move threat before it (a mate in one, or a capture winning
    #    material) that is gone after it; or the event record's idea of the other side's in the window
    kind, gain = _opp_threat(b)
    if kind:
        after = b.copy(stack=False)
        after.push(mv)
        if after.turn != mover:
            # the threat as it stands with the mover to move again: after the opponent's reply in the line, or by a pass
            a2 = after.copy(stack=False)
            a2.turn = mover
            a2.ep_square = None
            k2, g2 = _opp_threat(a2) if a2.is_valid() else ("", 0)
            if kind == "mate" and k2 != "mate":
                return SILENCE[2]
            if kind == "capture" and (k2 == "" or (k2 == "capture" and g2 < gain)):
                return SILENCE[2]
    first, last = (ply or 0), (ply or 0) + at + window
    if record is not None:
        side = "white" if mover == chess.WHITE else "black"
        ideas = {i.key: i for i in getattr(record, "ideas", [])}
        for e in getattr(record, "events", []):
            if not first <= e.ply <= (ply or 0) + at:
                continue
            idea = ideas.get(e.idea)
            if idea is not None and idea.side != side and e.kind in ("AVAILABLE", "PARRIED", "UNADDRESSED"):
                return SILENCE[2]
    # 4. the line holds a forcing gain or a mate, for either side (gate P); or the record has an idea in the window
    seg = list(pv[:at + 1 + window])
    sb = chess.Board(row["fen_before"])
    for s in range(len(seg)):
        # a forcing sequence starting at any move of the window, for the side to move there (gate P: coach.proven)
        lr = read_line(sb.fen(), seg[s:], sb.turn, 0)
        if CO.proven(lr):
            return SILENCE[3]
        m = chess.Move.from_uci(seg[s])
        if m not in sb.legal_moves:
            break
        sb.push(m)
    if record is not None:
        for e in getattr(record, "events", []):
            if first <= e.ply <= last and e.kind == "AVAILABLE":
                return SILENCE[3]
    return None


def reply_contradicted(rows: Mapping[int, Mapping], ply: int, reply: str, final_lines=None) -> str | None:
    """Why ply N+1's stored analysis contradicts the opponent's reply in the line, or None (next_ply_contradicts' test)."""
    from zugzwang.core.explain_text import ERROR_CLASSES, _lines_of, capture_is_an_error
    nxt = rows.get(ply + 1)
    if nxt is None:
        lines = [ln for ln in (final_lines or ()) if ln.get("uci")]
        if not lines:
            return None
        if lines[0]["uci"][0] == reply:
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


def plan_candidate(rows: Mapping[int, Mapping], ply: int, *, depth: int | None, final_lines=None,
                   rules: Sequence[str] = PLAN_RULES, record=None, moments: bool = True,
                   window: int = TACTIC_WINDOW) -> tuple[dict | None, str]:
    """(the plan line or None, why not: "" when there is one). The why is for the measurement (by reason)."""
    from zugzwang.core.pv_reading import decided
    row = rows[ply]
    pv = (row.get("pv_uci") or "").split()
    if not pv:
        return None, "no stored line"
    b = chess.Board(row["fen_before"])
    ben = b.turn
    found = None
    for order, rule in enumerate(rules):
        for t in T.targets(rule, b, ben)[0]:
            at = T.hit_at(rule, b, pv, ben, t)
            if at >= 0 and (found is None or (at, order) < (found[0], found[1])):
                found = (at, order, rule, t)
    if found is None:
        return None, "no plan in the line"
    at, _order, rule, t = found
    if decided(row["score_before_cp"], row["score_before_mate"], row["score_after_cp"], row["score_after_mate"]):
        return None, "gate P: the position was already decided"
    if not quiet_line(b, pv):
        return None, "not quiet (T1 along the line)"
    if pv[0] == row["played_uci"] and at >= 2:
        why = reply_contradicted(rows, ply, pv[1], final_lines)
        if why is not None:
            return None, f"next ply: the line's reply {why}"
    if moments:
        why = tactical_moment(row, pv, at, ply=ply, record=record, window=window)
        if why is not None:
            return None, f"EXPLAIN-2 E: {why}"
    return {"rule": rule, "feature": T.FEATURE_OF[rule], "text": T.sentence(rule, b, pv, ben, t, at),
            "ucis": pv[:at + 1], "line": T.numbered(b, pv, at), "depth": depth, "at": at,
            "target": chess.square_name(t)}, ""


def is_best(row: Mapping) -> bool:
    """EXPLAIN-2 E's placement (orchestrator's default, the owner may change it): the move played is the engine's best, or
    ties it (a stored line starting with it scores the same as the first)."""
    played = row["played_uci"]
    if played == row.get("best_uci"):
        return True
    lines = row.get("lines") or []
    if not lines:
        return False

    def first(ln):
        u = ln.get("uci")
        return (u[0] if isinstance(u, list) else str(u).split()[0]) if u else None

    top = (lines[0].get("cp"), lines[0].get("mate"))
    return any(first(ln) == played and (ln.get("cp"), ln.get("mate")) == top for ln in lines[1:])


def own_line(row: Mapping) -> str | None:
    """The stored line that starts with the move played: the best line, or a tied line of the stored MultiPV."""
    pv = (row.get("pv_uci") or "").split()
    if pv and pv[0] == row["played_uci"]:
        return row["pv_uci"]
    for ln in row.get("lines") or []:
        u = ln.get("uci")
        u = u if isinstance(u, list) else (str(u).split() if u else [])
        if u and u[0] == row["played_uci"]:
            return " ".join(u)
    return None


def plan_for(rows: Mapping[int, Mapping], ply: int, *, depth: int | None, final_lines=None, record=None) -> dict | None:
    """The card's plan line, or None: only on a move that is the engine's best or ties it (EXPLAIN-2 E, placement), read
    from the move's own stored line (the best line, or for a tie the tied line), so it is about the move played."""
    row = rows[ply]
    if not is_best(row):
        return None
    line = own_line(row)
    if line is None:
        return None
    if line != row.get("pv_uci"):
        rows = {**rows, ply: {**row, "pv_uci": line}}
    return plan_candidate(rows, ply, depth=depth, final_lines=final_lines, record=record)[0]
