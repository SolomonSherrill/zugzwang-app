"""WHY-NOW-2: the core's sentence replayed on a test run's items (their stored fresh searches; no engine)."""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV1
from zugzwang.core.why_now import run as RUN
from zugzwang.core.why_now import sentence as SE
from zugzwang.core.why_now import verdict as V


def replay(it: dict) -> dict | None:
    """`run.judge`'s sentence step on an item whose move made it work and is not a recapture or an exchange (`sentence.say`, or the
    stored-mate silence); None for the others."""
    if it.get("verdict") not in RUN.MADE or it.get("recapture") or it.get("exchange") or "error" in it:
        return None
    b0 = chess.Board(it["prev_fen"])
    u = chess.Move.from_uci(it["prev_uci"])
    p_now = chess.Board(it["fen"])
    m = chess.Move.from_uci(it["uci"])
    line = EV1.make_line(it["fen"], it["line"], p_now.turn)
    t = it["tactic"]
    mate_n, why = RUN.mate_length(it, t, it["now"]["m"]["mate"])
    if why:
        return {"silent": why}
    return SE.say(b0, u, p_now, m, t, line, it.get("gain"), past=it["kind"] == "C", mate_n=mate_n, pb=V.null_board(it["prev_fen"]))
