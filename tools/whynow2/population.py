"""WHY-NOW-2 Y1 (= WHY-NOW W2): the population, from the stored analysis on the copy (no engine), with the core's tactic reader.

    python tools/whynow2/population.py                   # every game: .work/whynow2/population.jsonl

Per his move (not book, his side): G (labelled best, excellent, great or brilliant) and C (after an opponent's move labelled mistake or
blunder, his own labelled inaccuracy, miss, mistake or blunder). Each with the reason it is in or out of the tested set: no move before it,
no line, no tactic that wins. The G moves the app's card explains (`explain_ideas.good_move`, ENABLED_RULES) are flagged, not filtered.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.whynow2 import common as C  # noqa: E402

GOOD = frozenset({"best", "excellent", "great", "brilliant"})
MISTAKES = frozenset({"mistake", "blunder"})
BAD = frozenset({"inaccuracy", "miss", "mistake", "blunder"})


def his_pawns(cp, mate) -> float | None:
    """His score in pawns (the stored rows are the mover's view); a mate +-inf."""
    if mate is not None:
        return float("inf") if mate > 0 else float("-inf")
    return None if cp is None else cp / 100.0


def game_items(row) -> list[dict]:
    try:
        return _game_items(row)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        return [{"error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-800:], "key": str(row[2])}]


def _game_items(row) -> list[dict]:
    import chess

    from zugzwang.core.why_now import tactic as TC
    from tools.why0 import common as W
    from zugzwang.core.cost import events1 as EV1
    g = W.owner_game(row, C.COPY)
    if g.player not in ("white", "black"):
        return [{"key": g.key, "no_side": True}]
    want = chess.WHITE if g.player == "white" else chess.BLACK
    rows = None
    phases = g.phases()
    out = []
    for i, m in enumerate(g.plies):
        if m.is_book or not m.played_uci or chess.Board(m.fen_before).turn != want:
            continue
        prev = g.plies[i - 1] if i > 0 and g.plies[i - 1].ply == m.ply - 1 else None
        kinds = []
        if m.classification in GOOD:
            kinds.append("G")
        if prev is not None and prev.classification in MISTAKES and m.classification in BAD:
            kinds.append("C")
        for kind in kinds:
            it = {"key": g.key, "ply": m.ply, "kind": kind, "half": C.half(g.key), "phase": phases[i], "label": m.classification,
                  "prev_label": prev.classification if prev is not None else None, "fen": m.fen_before,
                  "played": m.played_uci, "best": m.best_uci, "prev_fen": prev.fen_before if prev is not None else None,
                  "prev_uci": prev.played_uci if prev is not None else None, "order": C.item_order(g.key, m.ply, kind)}
            if prev is None:
                it["out"] = "no move before"
                out.append(it)
                continue
            if kind == "G":
                ucis = [m.played_uci, *W.stored_after(g, m.ply, "played")]
                sc = his_pawns(m.score_after_cp, m.score_after_mate)
                it["uci"] = m.played_uci
            else:
                pv = (m.pv_uci or "").split()
                if not pv or pv[0] != m.best_uci or m.best_uci == m.played_uci:
                    it["out"] = "no line"
                    out.append(it)
                    continue
                ucis = pv
                sc = his_pawns(m.score_before_cp, m.score_before_mate)
                it["uci"] = m.best_uci
            line = EV1.make_line(m.fen_before, ucis, want)
            t, gn = TC.winning(line, sc)
            it["line"] = [mv.uci() for mv in line.moves]
            it["sc"] = None if sc is None else (sc if abs(sc) != float("inf") else (1e9 if sc > 0 else -1e9))
            if t is None:
                it["out"] = "no tactic that wins"
                out.append(it)
                continue
            it["tactic"] = TC.to_json(t)
            it["gain"] = gn
            if kind == "G":
                if rows is None:
                    rows = g.rows
                it["card"] = W.explained_played(g, rows, i)
            out.append(it)
    return out


def main() -> int:
    from tools.why0 import common as W
    C.refuse_live(C.COPY)
    runs = W.owner_runs(C.COPY)
    t0 = time.time()
    print(f"population: {len(runs)} games, {C.WORKERS} workers, load {C.load_avg()}", flush=True)
    out = C.DATA / "population.jsonl"
    n = Counter()
    with open(out, "w") as f, ProcessPoolExecutor(C.WORKERS) as ex:
        for items in ex.map(game_items, runs, chunksize=8):
            for it in items:
                f.write(json.dumps(it) + "\n")
                n["error" if "error" in it else ("no_side" if it.get("no_side") else it["kind"])] += 1
    print(f"done in {time.time() - t0:.0f} s, load {C.load_avg()}: {dict(n)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
