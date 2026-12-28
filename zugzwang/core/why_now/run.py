"""WHY-NOW-2 (Y2): one item end to end, with the caller's search: the test, the silences (W6) and the sentence.

An item: {"fen" (before his move), "uci" (his move: G the move played, C the missed best move), "prev_fen", "prev_uci" (their move),
"line" (his move then the stored line), "tactic" and "gain" (`read_line`), "kind" ("G" or "C"), and where the caller has the stored
rows, "stored_mate" (`stored_mate`; C)}.
"""
from __future__ import annotations

import time

import chess

from zugzwang.core import claim_truth as CT
from zugzwang.core.cost import events1 as EV1

from . import change as CH
from . import rules
from . import sentence as SE
from . import tactic as TC
from . import verdict as V

#: the verdicts where their move made it work (W3)
MADE = frozenset({"illegal", "fails", "less"})


def read_line(fen: str, line_ucis: list[str], sc: float | None) -> dict | None:
    """W2: the tactic that wins on the stored line (no engine): {"line", "tactic", "gain"}, or None."""
    b = chess.Board(fen)
    line = EV1.make_line(fen, line_ucis, b.turn)
    t, g = TC.winning(line, sc)
    if t is None:
        return None
    return {"line": [mv.uci() for mv in line.moves], "tactic": TC.to_json(t), "gain": g}


def stored_mate(kind: str, row_mate: int | None, mate_on_board: bool) -> int | None:
    """WHY-NOW-2 C: the mate the stored analysis gives him, in his moves, or None. G: ply N's score after his move counts the moves
    after it (n - 1); a mate in 1 leaves the board checkmated (the row stores 0, "terminal"), so the board is read first; C: ply N's
    score before the move (n)."""
    if kind == "G":
        if mate_on_board:
            return 1
        return row_mate + 1 if row_mate is not None and row_mate > 0 else None
    return row_mate if row_mate is not None and row_mate > 0 else None


def mate_length(it: dict, t: dict, fresh: int | None) -> tuple[int | None, str | None]:
    """The mate length the sentence says, or a silence. With the stored mate given (`it["stored_mate"]`, the app's own score), it is
    that length, and no stored mate for him silences the mate (C: the corpus check found the fresh depth-14 length longer than the
    stored one); without it, the fresh search's (round 2)."""
    if t["kind"] != "mate":
        return None, None
    if "stored_mate" in it:
        sm = it["stored_mate"]
        return (sm, None) if sm is not None else (None, "no mate in the stored score")
    return (fresh if fresh is not None and fresh > 0 else None), None


def untrue(it: dict, r: dict) -> str | None:
    """EXPLAIN-FIX F2, F3 and F8 (EXPLANATIONS.md "EXPLAIN-FIX"): why the stored line does not bear out what the sentence says he wins."""
    w = r.get("won")
    if w is None:
        return None                                      # a mate: `sentence.say` names what it needs
    line = CT.replay(it["fen"], it["line"])
    x = line.boards[0].turn
    if line.winner is not None or it.get("stored_mate"):
        return "the line mates"
    if it.get("kind") == "C" and it.get("played"):
        cap = next((c for c in line.captures if c.i == w["j"]), None)
        if cap is not None and (CT.takes_same_unit(it["fen"], it["played"], cap.unit)
                                or (it.get("after") and CT.soon_takes(CT.replay(it["fen"], [it["played"], *it["after"]]), cap.unit, x))):
            return "the move played takes the same piece"
    base = line.bal(0, x)
    t = r["tactic"]
    named = [w["type"]]
    if r["named"] == "fork":
        named += [int(p) for _s, p in t["targets"] if int(p) != chess.KING]
    elif r["named"] == "skewer":
        named += [p for p in (t["front"], t["back"]) if p != chess.KING]
    if r["named"] == "takes and hits":
        named += [line.boards[1].piece_type_at(s) or chess.PAWN for s in (r["marks"]["red"] and [chess.parse_square(r["marks"]["red"][0])] or [])]
    kept = line.keeps(x, w["j"], base, CT.value(w["type"])) if r["named"] == "hanging" else line.kept(x, w["j"], base) >= SE.PLAIN_MIN - CT.EPS
    if not kept:
        return "the line gives it back"
    if r["named"] == "hanging" and line.end(x, base) < CT.enough(CT.value(w["type"])) - CT.EPS:
        return "the line gives it back by its end"       # round 1 of the markers: "would have won it" where a piece comes back later
    if it.get("kind") == "C" and it.get("played") and it.get("after"):
        if not CT.misses(line, CT.replay(it["fen"], [it["played"], *it["after"]]), x, float(w["net"])):
            return "the move played wins as much"
    most = max(CT.value(p) for p in named)
    if r["named"] in ("takes and hits", "plain"):
        most = max(most, float(w["net"]))
    if CT.bigger(line, x, line.end(x, base) - most, most):
        return "the line wins more"
    return None


def judge(it: dict, search: V.Search) -> dict:
    t0 = time.time()
    out = dict(it)
    p_now = chess.Board(it["fen"])
    m = chess.Move.from_uci(it["uci"])
    b0 = chess.Board(it["prev_fen"])
    u = chess.Move.from_uci(it["prev_uci"])
    after = b0.copy(stack=False)
    after.push(u)
    if after.board_fen() != p_now.board_fen():
        out.update(verdict="untestable", why="the stored boards do not join")
        return out
    line = EV1.make_line(it["fen"], it["line"], p_now.turn)
    t = it["tactic"]
    out["recapture"] = CH.recapture(b0, u, m)
    out["u_capture"] = b0.is_capture(u)
    out["exchange"] = CH.exchange(b0, u, line, t)
    out["fits"] = CH.name(b0, u, line, t)
    out.update(V.test(p_now, m, it["prev_fen"], search))
    if out["verdict"] in MADE:
        if out["recapture"]:
            out["silent"] = "recapture"
        elif out["exchange"]:
            out["silent"] = "exchange"
        else:
            mate_n, why = mate_length(it, t, out["now"]["m"]["mate"])
            r = {"silent": why} if why else SE.say(b0, u, p_now, m, t, line, it.get("gain"), past=it.get("kind") == "C", mate_n=mate_n,
                       pb=V.null_board(it["prev_fen"]))
            if "silent" not in r and rules.LINE_KEEPS:
                bad = untrue(it, r)
                if bad is not None:
                    r = {"silent": bad}
            if "silent" in r:
                out["silent"] = r["silent"]
            else:
                out.update(change=r["change"], sentence=r["sentence"], named=r["named"], said_tactic=TC.to_json(r["tactic"]),
                           won=r["won"], marks=r["marks"])
    out["seconds"] = round(time.time() - t0, 3)
    return out
