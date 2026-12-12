"""WEB-0 C10 (WEB.md W15): a Lichess game carrying [%eval] reviews at once on the web, with no engine.

Run under Pyodide (tools/web0/pyodide_node.mjs, no --engine): the website's core (sidecar/web_entry.py) with no engine at all
imports each game of the Lichess sample that carries [%eval] (import_pgn: comments dropped, so the PGN is then stored as a sync
stores it, evals kept) and stores its "Lichess evals" run through the sidecar's own path
(`SyncRunner._analyze_from_evals`, what a sync does), then reads it back as Review would (get_game). Writes /scratch/c10.json: per game the
Lichess game id, plies, eval coverage, whether a run was stored, its labels' count and the milliseconds; the sample's share with
[%eval] is in samples/lichess_stats.json.
"""
import json
import sys
import time

sys.path[:0] = ["/repo", "/repo/sidecar"]
import web_entry  # noqa: E402

web_entry.prepare("/tmp/c10")
server = web_entry.build(None)
from zugzwang.core.analysis import eval_coverage  # noqa: E402
from features.games import SyncRunner  # noqa: E402

runner = SyncRunner(lambda fn: fn())               # the sync's own runner: its evals path, on this thread

games = [json.loads(line) for line in open("/repo/review/scratch/web0/samples/lichess.jsonl") if line.strip()]
games = [g for g in games if "[%eval" in g["pgn"]]
out = []
for g in games:
    t0 = time.perf_counter()
    server.handle(json.dumps({"id": 1, "method": "import_pgn", "params": {"pgn": g["pgn"]}}))
    rep = [json.loads(x) for x in server.take_output()]
    res = next((r for r in rep if r.get("id") == 1), {})
    ids = (res.get("result") or {}).get("ids") or (res.get("result") or {}).get("gameIds") or []
    if not ids:
        out.append({"key": g["key"], "error": str(res)[:200]})
        continue
    gid = ids[0]
    imported = server._db.get_game(gid)
    # import_pgn stores the moves without their comments ([%eval] lost: coverageAsImported); a sync stores the PGN as Lichess
    # serves it (with evals): stored here the same way, then the sync's evals path
    server._db._conn.execute("UPDATE games SET pgn=? WHERE id=?", (g["pgn"], gid))
    server._db._conn.commit()
    rec = server._db.get_game(gid)
    stored = runner._analyze_from_evals(server._db, server._openings, rec)
    t1 = time.perf_counter()
    server.handle(json.dumps({"id": 2, "method": "get_game", "params": {"game_id": gid}}))
    rep = [json.loads(x) for x in server.take_output()]
    gg = next((r for r in rep if r.get("id") == 2), {}).get("result") or {}
    an = gg.get("analysis") or {}
    labels = [m.get("classification") for m in an.get("moves", [])]
    out.append({"key": g["key"], "plies": g.get("plies"), "coverage": round(eval_coverage(g["pgn"]), 3),
                "coverageAsImported": round(eval_coverage(imported.pgn), 3), "stored": bool(stored),
                "engine": [r["engine"] for r in gg.get("runs", [])], "labels": len([x for x in labels if x]),
                "msImportAndRun": round((t1 - t0) * 1000, 1)})
json.dump({"games": out}, open("/scratch/c10.json", "w"), indent=1)
print(json.dumps({"games": len(out), "stored": sum(1 for o in out if o.get("stored")),
                  "errors": [o for o in out if o.get("error")][:3]}))
