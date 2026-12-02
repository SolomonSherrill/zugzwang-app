"""COACH-3 B: the coach's move as the app would choose it (Maia, then the engine's check, then the threat check), timed.

The pipeline for one position (the coach to move):
  1. Maia: the move probabilities at the coach's label (one position);
  2. the engine (Stockfish 18, one thread, depth DEPTH): MultiPV 8, then Maia's moves of at least EXTRA_P outside those
     8 (searchmoves); each move's loss against the best;
  3. the threat check: for each sound move (loss within the budget) that Maia gives at least the cut-off, the chance its
     line leaves him and the threat it sets (a search with his turn passed), proven as gate P proves (COACH-1's rule);
  4. the choice by the preference (report.py's definitions).

Run (timing, one process, the positions in sha1 order): ZUGZWANG_MAIA=1 .venv/bin/python -m tools.coach3.pointed
     --main <checkout> [--n 300]
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess  # noqa: E402
import chess.engine  # noqa: E402

DEPTH = 10
EXTRA_P = 0.01


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def wp(score, pov) -> float:
    from zugzwang.core.classification import win_prob
    s = score.pov(pov)
    return win_prob(s.score(), s.mate())


def candidates(engine, board: chess.Board, probs: dict[str, float], cutoff: float, budget: float,
               depth: int = DEPTH) -> tuple[list[dict], dict]:
    """The searched moves with their loss, and for the sound ones Maia gives at least *cutoff*, their themes."""
    from zugzwang.core import coach as CO
    from zugzwang.core.pv_reading import read_line
    t0 = time.perf_counter()
    coach, me = board.turn, not board.turn
    infos = list(engine.analyse(board, chess.engine.Limit(depth=depth), multipv=8))
    best = wp(infos[0]["score"], coach)
    seen = {i["pv"][0].uci() for i in infos if i.get("pv")}
    more = [chess.Move.from_uci(u) for u, p in probs.items() if p >= EXTRA_P and u not in seen]
    more = [m for m in more if m in board.legal_moves]
    if more:
        infos += [i for i in engine.analyse(board, chess.engine.Limit(depth=depth), multipv=len(more), root_moves=more)
                  if i.get("pv") and i["pv"][0].uci() not in seen]
    t1 = time.perf_counter()
    out = []
    for info in infos:
        pv = info.get("pv") or []
        if not pv:
            continue
        mv = pv[0]
        c = {"move": mv.uci(), "loss": max(0.0, best - wp(info["score"], coach)), "chance": [], "threat": []}
        if c["loss"] <= budget and probs.get(c["move"], 0.0) >= cutoff:
            after = board.copy()
            after.push(mv)
            if len(pv) > 1:
                lr = read_line(after.fen(), [m.uci() for m in pv[1:]], me, 0)
                if CO.proven(lr):
                    c["chance"] = CO.line_themes(after.fen(), CO.trimmed(lr), board.fen(), mv.uci())
            nf = CO.null_fen(after.fen())
            if nf is not None:
                ni = engine.analyse(chess.Board(nf), chess.engine.Limit(depth=depth))
                npv = [m.uci() for m in ni.get("pv", [])]
                if npv:
                    nl = read_line(nf, npv, coach, 0)
                    if CO.proven(nl):
                        c["threat"] = CO.line_themes(nf, CO.trimmed(nl), None, None)
        out.append(c)
    return out, {"engine": t1 - t0, "threat": time.perf_counter() - t1}


def main():
    from zugzwang.maia import models
    from zugzwang.maia.runtime import Runtime
    main_root = Path(arg("--main", str(ROOT)))
    wd = main_root / ".work" / "coach3"
    n = int(arg("--n", 300))
    label = int(arg("--label", 1900))
    cutoff = float(arg("--cutoff", 0.02))
    data = json.loads((wd / "positions.json").read_text())
    him = int(data["place"].get("lichessRating") or 1500)
    pos = sorted(data["positions"], key=lambda o: hashlib.sha1(f"coach3-time:{o['key']}:{o['ply']}".encode()).hexdigest())[:n]
    rt = Runtime(path_for=lambda m: main_root / ".work" / "maia1" / "release" / models.spec("23m").file)
    eng = chess.engine.SimpleEngine.popen_uci(str(main_root / "stockfish" / "stockfish-macos-m1-apple-silicon"))
    eng.configure({"Threads": 1, "Hash": 16})
    load = os.getloadavg()
    runs = []
    rt.predict_sync(start_fen=pos[0]["start"], moves=pos[0]["moves"], white_elo=1500, black_elo=1500)   # loaded first
    for o in pos:
        t0 = time.perf_counter()
        cw = o["coach"] == "white"
        r = rt.predict_sync(start_fen=o["start"], moves=o["moves"], white_elo=label if cw else him,
                            black_elo=him if cw else label)[0]
        t1 = time.perf_counter()
        probs = {u: p for u, p in r["moves"]}
        cands, t = candidates(eng, chess.Board(o["fen"]), probs, cutoff, 0.05)
        runs.append({"key": o["key"], "ply": o["ply"], "maia": t1 - t0, "engine": t["engine"], "threat": t["threat"],
                     "total": time.perf_counter() - t0, "checked": sum(1 for c in cands if c["loss"] <= 0.05
                                                                       and probs.get(c["move"], 0) >= cutoff)})
    eng.quit()
    rt.shutdown()
    chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    (wd / "timing.json").write_text(json.dumps({"runs": runs, "load": load, "loadEnd": os.getloadavg(),
                                                "machine": f"{chip or platform.processor()}, {os.cpu_count()} logical",
                                                "label": label, "cutoff": cutoff}))
    v = sorted(r["total"] for r in runs)
    print(f"{len(runs)} positions: total median {1000 * v[len(v) // 2]:.0f} ms, p95 {1000 * v[int(.95 * (len(v) - 1))]:.0f} ms, "
          f"longest {1000 * v[-1]:.0f} ms; load {load[0]:.2f} -> {os.getloadavg()[0]:.2f}")


if __name__ == "__main__":
    main()
