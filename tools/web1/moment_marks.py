#!/usr/bin/env python3
"""WEB-1 F (the orchestrator's addendum, point 6): the why-now marks of the first screen's shipped moments.

moments.py kept each candidate's sentence, not the marks the app's card draws with it (their last move as a grey arrow, the
tactic's pieces in red, the square that changed in yellow, his checks). For each moment in desktop/src/lib/web/moments.json
this runs the same pipeline again on its candidate's game (moments_candidates.json: the Lichess game and ply, or the classic):
imported into a throwaway sidecar (temp database), reviewed at depth 14 with the desktop's Stockfish 18, then move_why_now at
the stored ply. The sentence must come back word for word as shipped, else the moment is reported and left unchanged; the
marks are written into moments.json.

  .venv/bin/python tools/web1/moment_marks.py --data <scratch data dir>
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path

import chess
import chess.pgn

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sidecar"))
sys.path.insert(0, str(REPO / "tools" / "web1"))
from smoke_test import Client  # noqa: E402
from moments import CLASSICS, anonymous, fetch_game  # noqa: E402

SHIPPED = REPO / "desktop" / "src" / "lib" / "web" / "moments.json"
CANDIDATES = REPO / "review" / "scratch" / "web1" / "e" / "moments_candidates.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="a scratch data folder")
    a = ap.parse_args()
    data = Path(a.data)
    data.mkdir(parents=True, exist_ok=True)
    db = data / "marks.db"
    for p in (db, Path(str(db) + "-wal"), Path(str(db) + "-shm")):
        p.unlink(missing_ok=True)
    shipped = json.loads(SHIPPED.read_text())
    cands = {r["id"]: r for r in json.loads(CANDIDATES.read_text())["results"] if r.get("sentence") and not r.get("error")}
    classics = {x["id"]: x for x in CLASSICS}
    c = Client(db)
    report = []
    for m in shipped["moments"]:
        r = cands[m["id"]]
        out = {"id": m["id"], "key": f"{r.get('lichessGame', r['id'])} ply {r['ply']}"}
        try:
            if r.get("kind") == "classic":
                pgn = str(chess.pgn.read_game(io.StringIO(classics[r["id"]]["pgn"])))
            else:
                time.sleep(1.5)                                    # Lichess's rate limit
                pgn, _ = anonymous(fetch_game(r["lichessGame"]))
            imp = c.request("import_pgn", {"pgn": pgn, "mine": True, "side": r["side"]}, timeout=60)
            gid = imp.get("gameId") or (imp.get("gameIds") or [None])[0]
            c.request("analyze_game", {"game_id": gid, "depth": 14}, timeout=60)
            while True:
                ev = c.wait_event("analysis_done", timeout=900)
                if ev.get("gameId") == gid:
                    break
            w = c.request("move_why_now", {"gameId": gid, "ply": r["storedPly"], "key": f"m{gid}"}, timeout=60)
            if w.get("pending"):
                while True:
                    ev = c.wait_event("move_why_now", timeout=600)
                    if ev.get("key") == f"m{gid}":
                        w = ev
                        break
            out["sentence"] = w.get("sentence")
            out["same"] = w.get("sentence") == m["sentence"]
            out["marks"] = w.get("marks")
            if out["same"] and isinstance(w.get("marks"), dict):
                mk = w["marks"]
                m["marks"] = {"their": mk.get("their"), "red": mk.get("red") or [], "yellow": mk.get("yellow"),
                              "check": mk.get("check") or []}
        except Exception as exc:
            out["error"] = str(exc)[:300]
        report.append(out)
        print(json.dumps(out), flush=True)
    c.close()
    SHIPPED.write_text(json.dumps(shipped, indent=1) + "\n")
    print(json.dumps({"moments": len(report), "same": sum(1 for o in report if o.get("same")),
                      "withMarks": sum(1 for m in shipped["moments"] if m.get("marks"))}))


if __name__ == "__main__":
    main()
