"""WHY-NOW W3-W6: the move tested in the position before the opponent's last move; the change named; the sentence.

    python tools/whynow/test.py                          # every item in population.jsonl: .work/whynow/items.jsonl

Stockfish 18 in at most 2 worker processes (W10), each with one engine (nice 5), its process ID appended to .work/whynow/pids.txt.
Searches at depth 14, 16 MB, one thread, 20 s cap, cached by (FEN, move) within a worker. One JSON line per item; the counts are
derived from it with no engine (counts.py).
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.whynow import common as C  # noqa: E402

_ENGINE = None
_CACHE: dict = {}


def _init() -> None:
    global _ENGINE
    os.nice(5)
    import chess.engine
    _ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    _ENGINE.configure({"Threads": 1, "Hash": C.HASH_MB})
    with open(C.PIDS, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} test.py worker {os.getpid()} stockfish {_ENGINE.transport.get_pid()}\n")


def search(board, move=None) -> dict:
    """{cp, mate, pv}: the side to move's view (him, in both positions), the best move's or *move*'s."""
    import chess.engine
    k = (board.fen(), move.uci() if move else None)
    if k not in _CACHE:
        info = _ENGINE.analyse(board, chess.engine.Limit(depth=C.DEPTH, time=C.SECONDS), game=object(),
                               root_moves=[move] if move else None)
        s = info["score"].relative
        _CACHE[k] = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
    return _CACHE[k]


def pair(board, m) -> tuple[dict, dict]:
    best = search(board)
    mm = best if best["pv"] and best["pv"][0] == m.uci() else search(board, m)
    return best, mm


def pawns(s: dict) -> float | None:
    if s["mate"] is not None:
        return float("inf") if s["mate"] > 0 else float("-inf")
    return None if s["cp"] is None else s["cp"] / 100.0


def wp(s: dict) -> float:
    from zugzwang.core.classification import win_prob
    return win_prob(s["cp"], s["mate"])


#: WHY-NOW C round 2 (round 1's 4, 15, 26, 32, 35, 60: the move scored as well or better before their move): "now" holds only where the
#: move itself scores worse for him before their move (its win probability lower by more than WPL_GOOD), and "wins less" by material
#: never where the move mated before. False keeps round 1's verdict.
ROUND2 = True


def verdict(loss_before: float, loss_now: float, mate_now: bool, mate_before: bool, gain_now: int, gain_before: int,
            wp_now: float | None = None, wp_before: float | None = None) -> str:
    """W3, for a move legal in P_before (round 2: wp_now and wp_before, the move's own win probability in each position)."""
    from zugzwang.core.classification import WPL_GOOD, WPL_INACCURACY
    if ROUND2:
        if wp_now is not None and wp_before is not None and wp_before >= wp_now - WPL_GOOD:
            return "already"
        if mate_before:
            gain_now = gain_before
    d = loss_before - loss_now
    if loss_before > WPL_INACCURACY and d > WPL_GOOD:
        return "fails"
    if d > WPL_GOOD or (mate_now and not mate_before) or gain_now - gain_before >= 2:
        return "less"
    return "already"


def null_board(prev_fen: str):
    """W3: P_before, the board before their move with the move given to him; None when not valid (the opponent in check)."""
    import chess
    b = chess.Board(prev_fen)
    if b.is_check():
        return None
    b.push(chess.Move.null())
    b = chess.Board(b.fen())
    b.ep_square = None
    return b if b.is_valid() else None


def one(it: dict) -> dict:
    try:
        return _one(it)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        return {**it, "error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-800:]}


def _one(it: dict) -> dict:
    import chess

    from tools.whynow import change as CH
    from tools.whynow import sentences as SE
    from tools.whynow import tactic as TC
    from zugzwang.core.cost import events1 as EV1
    t0 = time.time()
    out = dict(it)
    p_now = chess.Board(it["fen"])
    m = chess.Move.from_uci(it["uci"])
    b0 = chess.Board(it["prev_fen"])
    u = chess.Move.from_uci(it["prev_uci"])
    after = b0.copy(stack=False)
    after.push(u)
    if after.board_fen() != p_now.board_fen():
        out["verdict"] = "untestable"
        out["why"] = "the stored boards do not join"
        return out
    x = p_now.turn
    line = EV1.make_line(it["fen"], it["line"], x)
    t = it["tactic"]
    out["recapture"] = CH.recapture(b0, u, m)
    out["u_capture"] = b0.is_capture(u)
    out["exchange"] = CH.exchange(b0, u, line, t)
    fits = CH.name(b0, u, line, t)
    out["fits"] = fits
    pb = null_board(it["prev_fen"])
    if pb is None:
        out["verdict"] = "untestable"
        out["why"] = "the opponent in check before their move"
    elif m not in pb.legal_moves:
        out["verdict"] = "illegal"
        if ROUND2:
            bn, mn = pair(p_now, m)
            out["now"] = {"best": bn, "m": mn}
    else:
        bn, mn = pair(p_now, m)
        bb, mb = pair(pb, m)
        loss_now = max(0.0, wp(bn) - wp(mn))
        loss_before = max(0.0, wp(bb) - wp(mb))
        ln = EV1.make_line(p_now.fen(), mn["pv"], x)
        lb = EV1.make_line(pb.fen(), mb["pv"], x)
        g_now, _ = TC.best_gain(ln, pawns(mn))
        g_before, _ = TC.best_gain(lb, pawns(mb))
        mate_now = mn["mate"] is not None and mn["mate"] > 0
        mate_before = mb["mate"] is not None and mb["mate"] > 0
        out.update({"now": {"best": bn, "m": mn}, "before": {"best": bb, "m": mb, "fen": pb.fen()},
                    "loss_now": round(loss_now, 4), "loss_before": round(loss_before, 4), "gain_now": g_now,
                    "gain_before": g_before, "mate_now": mate_now, "mate_before": mate_before,
                    "verdict": verdict(loss_before, loss_now, mate_now, mate_before, g_now, g_before, wp(mn), wp(mb))})
    if out["verdict"] in ("illegal", "fails", "less"):
        if out["recapture"]:
            out["silent"] = "recapture"
        elif out["exchange"]:
            out["silent"] = "exchange"
        elif not fits:
            out["silent"] = "not named"
        else:
            mate_n = None
            if ROUND2 and t["kind"] == "mate":
                mm_ = out["now"]["m"]["mate"]
                mate_n = mm_ if mm_ is not None and mm_ > 0 else None
            if ROUND2 and t["kind"] == "mate" and mate_n is None:
                out["silent"] = "no mate in the fresh search"
            else:
                s = SE.sentence(b0, u, p_now, m, fits[0], t, line, it.get("gain"), past=it["kind"] == "C", mate_n=mate_n)
                if s is None:
                    out["silent"] = "tactic after the move"
                else:
                    out["change"] = fits[0]
                    out["sentence"] = s
    out["seconds"] = round(time.time() - t0, 3)
    return out


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--inp", default=str(C.DATA / "population.jsonl"))
    ap.add_argument("--out", default=str(C.DATA / "items.jsonl"))
    ap.add_argument("--half", choices=("A", "B"))
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    items = [json.loads(s) for s in open(a.inp)]
    items = [it for it in items if "error" not in it and not it.get("no_side") and "out" not in it]
    if a.half:
        items = [it for it in items if it["half"] == (0 if a.half == "A" else 1)]
    items.sort(key=lambda it: it["order"])
    if a.limit:
        items = items[:a.limit]
    t0 = time.time()
    print(f"test: {len(items)} items, {C.WORKERS} engines, load at start {C.load_avg()}", flush=True)
    with open(a.out, "w") as f, ProcessPoolExecutor(C.WORKERS, initializer=_init) as ex:
        for r in ex.map(one, items, chunksize=4):
            f.write(json.dumps(r) + "\n")
            f.flush()
        f.close()
        print(f"done in {time.time() - t0:.0f} s, load at end {C.load_avg()}", flush=True)
        from tools.why0.common import finish
        finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
