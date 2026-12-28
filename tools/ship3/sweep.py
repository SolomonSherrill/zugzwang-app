"""SHIP-3 B2 (EXPLANATIONS.md "SHIP-3", V1): every analysed game opened once, by the methods the app calls. No engine.

    python tools/ship3/sweep.py lichess-db                      # QUIET-1's 3,600 games as a library of their own: .work/xp/SHIP-3/lichess.db
    python tools/ship3/sweep.py run NAME [--web] [--reports] [--tree DIR] [--workers 8] [--every N]
    python tools/ship3/sweep.py compare NOW THEN                # review/scratch/ship3/sweep.out

For each game as White, as Black and with no side: `game_report`, `review_extras`, and for every move `explain_move` (the card), `move_cost` (the cost's item and, with
config.CHAIN on, the chain's) and `move_why_now`. The sidecar's own Server (`--web`: sidecar/web_entry.py's) on a read-only library; only the runners that would search are
stood in for. A caught exception the sidecar only logs counts as a failure too. `--tree`: another checkout's code (its reports only, with `--reports`).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
MAIN = Path.home() / "zugzwang"
XP = MAIN / ".work" / "xp"
DATA = XP / "SHIP-3"
SCRATCH = HERE / "review" / "scratch" / "ship3"
LIBRARY = {"his": XP / "copy.db", "lichess": DATA / "lichess.db"}
SIDES = ("white", "black", None)


def lichess_db() -> int:
    sys.path.insert(0, str(HERE))
    import chess

    from zugzwang.core.database import Database, MoveAnalysis
    out = LIBRARY["lichess"]
    for p in (out, Path(f"{out}-wal"), Path(f"{out}-shm")):
        p.unlink(missing_ok=True)
    raw = {json.loads(x)["id"]: json.loads(x) for x in open(XP / "QUIET-1" / "fresh_2026-11.jsonl")}
    db, n = Database(out), 0
    for x in open(XP / "QUIET-1" / "lichess_analysed.jsonl"):
        d = json.loads(x)
        if d.get("error") or not d.get("plies"):
            continue
        b = chess.Board(d["plies"][-1]["fen_before"])
        b.push_uci(d["plies"][-1]["played_uci"])
        term = ("checkmate" if b.is_checkmate() else "timeout" if raw[d["id"]].get("term") == "Time forfeit" and d["res"] != "1/2-1/2"
                else "resignation" if d["res"] != "1/2-1/2" else "agreement")
        gid = db.save_game(source="lichess", external_id=d["id"], pgn=d["pgn"], player_color="white", result=d["res"], termination=term, move_count=len(d["plies"]),
                           played_at="2026-11-01T00:00:00", skill_level=0, final_fen=b.fen())
        rid = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=d["depth"])
        for m in d["plies"]:
            db.save_move_analysis(rid, MoveAnalysis(**m))
        db.complete_analysis_run(rid, {}, white_accuracy=None, black_accuracy=None, final_lines=d.get("final_lines") or [])
        n += 1
    db.close()
    print(f"{n} games -> {out}")
    return 0


class _Runner:
    """In place of a runner that would search: nothing known, nothing kept, a job counted."""
    jobs = 0

    def known(self, *_a):
        return None

    def keep(self, *_a):
        return None

    def submit(self, *_a, **_k):
        _Runner.jobs += 1


class _Caught(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.seen: list[str] = []

    def emit(self, r: logging.LogRecord) -> None:
        if r.exc_info:
            self.seen.append(f"{r.getMessage()}: {r.exc_info[0].__name__}: {r.exc_info[1]}")


def server(tree: Path, web: bool, tmp: str):
    os.environ.update(ZUGZWANG_DB=f"{tmp}/none.db", ZUGZWANG_DATA_DIR=tmp)
    sys.path[:0] = [str(tree), str(tree / "sidecar")]
    import zugzwang
    from zugzwang import config
    assert Path(zugzwang.__file__).resolve().is_relative_to(tree.resolve()), zugzwang.__file__
    if hasattr(config, "CHAIN"):
        config.CHAIN = True
    if web:
        import web_entry
        web_entry.prepare(tmp)
        srv = web_entry.build()
    else:
        import main as sidecar_main
        srv = sidecar_main.Server()
    srv._cost, srv._why_now = _Runner(), _Runner()
    srv._cost_runner = srv._why_now_runner = lambda: srv._cost
    srv._level_ready = lambda: False
    sys.path.insert(0, str(HERE / "tests"))
    from bookfile import real_book_path                # the book in use, read only (the report's opening line)

    from zugzwang.core.openings import OpeningsBook
    srv._openings = OpeningsBook(real_book_path())
    return srv


def worker(a: dict) -> int:
    tree, reports = Path(a["tree"]), a["reports"]
    tmp = tempfile.mkdtemp(prefix="ship3-sweep-")
    srv = server(tree, a["web"], tmp)
    from functools import lru_cache

    from zugzwang.core.database import Database, standard_run_sql
    caught = _Caught()
    logging.getLogger().addHandler(caught)
    logging.getLogger().setLevel(logging.WARNING)
    n, side = Counter(), [None]
    with open(a["out"], "w") as f:
        for corpus, path in LIBRARY.items():
            db = Database(path, read_only=True)
            games = db._conn.execute(f"""SELECT g.id, r.id, COALESCE(g.external_id, 'local-' || g.id) FROM analysis_runs r JOIN games g ON g.id = r.game_id
                WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')} GROUP BY g.id HAVING r.id = max(r.id) ORDER BY g.id""").fetchall()
            real = {k: getattr(db, k) for k in ("get_game", "load_review_run", "load_move_analyses")}
            db.load_review_run = lru_cache(4)(real["load_review_run"])
            db.load_move_analyses = lru_cache(4)(real["load_move_analyses"])
            rec = lru_cache(4)(real["get_game"])
            db.get_game = lambda gid: dataclasses.replace(rec(gid), player_color=side[0], mine=1)
            srv._db = db
            for i, (gid, rid, key) in enumerate(games):
                if i % a["n"] != a["k"]:
                    continue
                for side[0] in SIDES:
                    row = {"corpus": corpus, "key": str(key), "side": side[0], "bad": []}

                    def call(what, fn, *args):
                        n[what] += 1
                        try:
                            got = fn(*args)
                        except Exception:  # noqa: BLE001  (what the sweep is for)
                            row["bad"].append([what, args[1] if len(args) > 1 else None, traceback.format_exc(limit=-3)])
                            return None
                        finally:
                            row["bad"] += [[what + " (logged)", args[1] if len(args) > 1 else None, s] for s in caught.seen]
                            caught.seen.clear()
                        return got
                    rep = call("report", type(srv).rpc_game_report, srv, gid)
                    row["report"] = None if rep is None else {"analysed": rep.get("analysed", True), "lines": rep.get("lines"), "moments": len((rep.get("moments") or {}).get("shown") or []),
                                                              "decided": rep.get("decided")}
                    row["digest"] = hashlib.sha256(json.dumps(rep, sort_keys=True, default=str).encode()).hexdigest()[:16]
                    if not reports:
                        call("extras", type(srv).rpc_review_extras, srv, gid)
                        cards = {}
                        explain = type(srv).rpc_explain_move
                        srv.rpc_explain_move = lambda g, p, r=None: cards[p] if p in cards else explain(srv, g, p, r)
                        for m in db.load_move_analyses(rid):
                            cards[m.ply] = call("card", lambda s, p: explain(s, gid, p, None), srv, m.ply) or {}
                            if cards[m.ply].get("card"):
                                n["cards that speak"] += 1
                            n0 = _Runner.jobs
                            call("cost and chain", lambda s, p: s.rpc_move_cost(gid, p, "k", None), srv, m.ply)
                            n["cost or chain items to prove"] += _Runner.jobs - n0
                            call("why now", lambda s, p: s.rpc_move_why_now(gid, p, "k", None), srv, m.ply)
                        del srv.rpc_explain_move
                    f.write(json.dumps(row) + "\n")
            db.close()
    Path(a["out"] + ".n").write_text(json.dumps(n))
    os._exit(0)                                        # (the runners' threads are the server's own)


def run(name: str, args: list[str]) -> int:
    get = lambda k, d: args[args.index(k) + 1] if k in args else d  # noqa: E731
    k, t0 = int(get("--workers", "8")), time.time()
    every = int(get("--every", "1"))                   # one game in so many (a first look)
    a = {"tree": str(Path(get("--tree", str(HERE))).resolve()), "web": "--web" in args, "reports": "--reports" in args, "n": k * every}
    ps = [subprocess.Popen([sys.executable, __file__, "worker", json.dumps({**a, "k": i * every, "out": str(DATA / f"sweep.{name}.{i}.jsonl")})]) for i in range(k)]
    codes = [p.wait() for p in ps]
    n = sum((Counter(json.loads((DATA / f"sweep.{name}.{i}.jsonl.n").read_text())) for i in range(k)), Counter())
    R = rows(name)
    print(f"{name}, {time.strftime('%F %T')}, {'the website' if a['web'] else 'the app'}'s methods, tree {a['tree']}: exits {codes}; {len(R)} openings of "
          f"{len({(r['corpus'], r['key']) for r in R})} games; {dict(n)}; failures {sum(len(r['bad']) for r in R)}; {time.time() - t0:.0f} s")
    return int(any(codes))


def rows(name: str) -> list[dict]:
    return [json.loads(x) for p in sorted(DATA.glob(f"sweep.{name}.*.jsonl")) for x in open(p)]


def empty(r: dict) -> bool:
    return r["report"] is None or not r["report"]["analysed"] or not (r["report"]["lines"] or r["report"]["moments"])


def compare(now: str, then: str) -> int:
    A, B = ({(r["corpus"], r["key"], r["side"]): r for r in rows(q)} for q in (now, then))
    out = [f"{now} against {then}, {time.strftime('%F %T')}: {len(A)} openings, {len({k[:2] for k in A})} games ({Counter(k[0] for k in {q[:2] for q in A})})"]
    for q, X in ((now, A), (then, B)):
        bad = [(k, b) for k, r in X.items() for b in r["bad"]]
        out.append(f"{q}: failures {len(bad)} in {len({k[:2] for k, _ in bad})} games; no report {sum(r['report'] is None for r in X.values())}, empty {sum(empty(r) for r in X.values())}")
        c = Counter((b[0], b[2].strip().splitlines()[-1][:160]) for _, b in bad)
        out += [f"    {n}  {w}: {e}" for (w, e), n in c.most_common(12)]
    lost = [k for k, r in A.items() if empty(r) and k in B and not empty(B[k])]
    diff = [k for k, r in A.items() if k in B and r["digest"] != B[k]["digest"]]
    out.append(f"empty in {now} where {then} gave a report: {len(lost)} {lost[:5]}")
    out.append(f"reports that differ: {len(diff)} openings, {len({k[:2] for k in diff})} games; decided differs in {sum((A[k]['report'] or {}).get('decided') != (B[k]['report'] or {}).get('decided') for k in diff)}")
    text = "\n".join(out)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    (SCRATCH / f"sweep.{now}.{then}.out").write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    c = sys.argv[1]
    raise SystemExit(lichess_db() if c == "lichess-db" else worker(json.loads(sys.argv[2])) if c == "worker" else run(sys.argv[2], sys.argv[3:]) if c == "run" else compare(*sys.argv[2:4]))
