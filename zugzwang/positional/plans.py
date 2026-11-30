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
                   rules: Sequence[str] = PLAN_RULES) -> tuple[dict | None, str]:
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
    return {"rule": rule, "feature": T.FEATURE_OF[rule], "text": T.sentence(rule, b, pv, ben, t, at),
            "ucis": pv[:at + 1], "line": T.numbered(b, pv, at), "depth": depth, "at": at,
            "target": chess.square_name(t)}, ""


def plan_for(rows: Mapping[int, Mapping], ply: int, *, depth: int | None, final_lines=None) -> dict | None:
    """The card's plan line, or None."""
    return plan_candidate(rows, ply, depth=depth, final_lines=final_lines)[0]
