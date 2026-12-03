#!/usr/bin/env python3
"""CLEAN-1 B: dump everything the app answers from stored analysis, for the no-change proof (FIXPLAN CLEAN-1-RUN).

    .venv/bin/python tools/clean1/dump.py --code <tree> --db <backup copy> --out <dir> [--jobs 6] [--games N]

<tree> is the checkout whose sidecar answers (a worktree at the commit to measure); the tool itself can be any
checkout's. The database is copied first (never opened in place); the data folder is a temp one holding the dev
run's books as symlinks (read only, as the smoke test reads them). The sidecar runs with no engine
(tools/clean1/noengine.py). Steps:

1. boot: a fresh copy, the sidecar started, its refills waited for (the timeline refill's "done" line in its log, then
   no event for 5 s and nothing in background_jobs); every event of the boot kept in order.
2. global: every read-only RPC method that needs no engine and no network, with fixed arguments and arguments read
   from earlier replies (the families, positions, focus groups, friend games): the reply as canonical JSON.
3. tables: the database after step 2 (the sidecar stopped): each table's row count and the hash of each row.
4. games: the database of step 3 copied to --jobs sidecars, which answer for every game get_game, game_report,
   review_extras (each complete run), and explain_move for every analysed ply of the run Review opens.

Outputs in <out>: boot.jsonl.gz, global.jsonl.gz, tables.jsonl.gz, games-<k>.jsonl.gz, summary.json (counts and
hashes per method and table), meta.json (the tree's commit, the date, the load, the times), final.db (step 3's
database, for locating a difference). In every reply the temp folder and the tree's path are written <TMP> and <CODE>.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from normalize import VOLATILE, VOLATILE_COLUMNS, record as norm_record  # noqa: E402
from sidecar_client import Sidecar, canon, prepare_data_dir  # noqa: E402

BOOKS = Path.home() / ".zugzwang" / "books"
NOW = "2026-12-02T12:00:00+00:00"      # home_summary and puzzle_summary take the moment as an argument
SORTS_TRY = ("recent", "oldest", "accuracy", "rating", "moves", "nonsense")


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


class Dump:
    def __init__(self, code: Path, tmp: Path):
        self.code, self.tmp = code.resolve(), tmp.resolve()
        self.subs = [(str(self.tmp), "<TMP>"), (str(tmp), "<TMP>"), (str(self.code), "<CODE>"), (str(code), "<CODE>")]

    def norm(self, s: str) -> str:
        for a, b in self.subs:
            s = s.replace(a, b)
        return s

    def record(self, key: str, msg: dict, evs) -> dict:
        body = msg.get("result") if "result" in msg else {"__error__": msg.get("error")}
        return {"k": key, "r": self.norm(canon(body)), "ev": [self.norm(canon([n, d])) for n, d in evs]}


def settle(sc: Sidecar, log: Path, timeout: float = 1800.0) -> float:
    t0 = time.monotonic()
    sc.wait_event("ready", 120)
    try:                                   # Your games for the explorer, read back or built 5 s after the start
        sc.wait_event("explorer_games_ready", 120)
    except TimeoutError:
        pass
    while time.monotonic() - t0 < timeout:
        text = log.read_text(errors="replace")
        started = "timeline refill:" in text
        if not started or "timeline refill done" in text:
            break
        time.sleep(1.0)
    while time.monotonic() - t0 < timeout:
        sc.quiet_for(5.0, timeout)
        m, _ = sc.call("background_jobs")
        r = m["result"]
        busy = [k for k, v in r.items() if v and not (isinstance(v, dict) and v.get("running") is False)]
        if not busy:
            break
        time.sleep(2.0)
    return time.monotonic() - t0


def global_calls(sc: Sidecar, d: Dump, out: list) -> None:
    def call(method, params=None, key=None):
        m, evs = sc.call(method, params or {}, timeout=600)
        out.append(d.record(key or f"{method}|{canon(params or {})}", m, evs))
        return m.get("result")

    for m in ("ping", "app_info", "engine_status", "books_status", "relabel_status", "maia_status", "explorer_status",
              "sync_status", "background_jobs", "get_state", "friends_status", "friends_live", "friends_chesscom_link",
              "puzzle_status", "get_puzzle_rating", "trainer_due", "trainer_index_coverage", "opening_descriptions"):
        call(m)
    call("explorer_status", {"speed": "blitz"})
    call("explorer_status", {"speed": "rapid", "band": 1600})
    call("sync_status", {"depth": 14})
    call("list_games")
    call("list_games", {"limit": 50})
    for p in ({}, {"color": "white"}, {"color": "black"}, {"result": "win"}, {"result": "loss"}, {"result": "draw"},
              {"speeds": ["blitz"]}, {"speeds": ["rapid", "bullet"]}, {"source": "lichess"}, {"source": "chesscom"},
              {"rated": "rated"}, {"analysis": "analysed"}, {"search": "Sicilian"}, {"opening": "B"},
              {"since": "2025-01-01", "until": "2025-12-31"}, {"offset": 50, "limit": 100}, {"limit": 500},
              *({"sort": s} for s in SORTS_TRY)):
        call("games_page", p)
    call("home_summary", {"now": NOW})
    call("puzzle_summary", {"now": NOW})
    # Focus: the overview is built off the dispatch thread; asked again until it is ready (only the last kept)
    for _ in range(600):
        m, evs = sc.call("coach_overview")
        if m.get("result", {}).get("status") != "building":
            break
        time.sleep(0.5)
    out.append(d.record("coach_overview|{}", m, []))
    focus = [f["key"] for f in (m.get("result") or {}).get("focus", [])]
    call("practice_status")
    for g in focus:
        call("practice_status", {"group": g})
    call("practice_session")
    for g in focus:
        call("practice_session", {"group": g})
    for opp in ("coach", "humanlike"):
        call("spar_games", {"opponent": opp})
        for tc in ("60+0", "180+2", "300+0", "600+0", "900+10", "1800+0"):
            call("spar_setup", {"time_control": tc, "opponent": opp})
    for p in ({}, {"view": "v2"}, {"color": "white"}, {"color": "black", "view": "v2"}, {"speeds": ["blitz"]},
              {"speeds": ["rapid"], "view": "v2"}, {"since": "2025-06-01"}, {"rated": "rated", "view": "v2"},
              {"include_local": True}):
        call("insights", p)
    call("count_theme_puzzles", {"themes": ["fork"], "rating_range": 300})
    call("next_puzzles", {"target_rating": 1500, "rating_range": 300})
    call("puzzle_leaderboard", {"mode": "storm"})
    lobby = call("trainer_lobby") or {}
    call("repertoire")
    call("openings_explore")
    for fam in sorted(f["name"] for f in lobby.get("families", [])):
        call("trainer_family", {"name": fam})
        for c in ("white", "black"):
            call("trainer_family", {"name": fam, "color": c})
    # positions: the start and the first 24 plies of the three newest games
    games = (call("list_games", {"limit": 3}) or {}).get("games", [])
    fens = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]
    for g in games:
        m, _ = sc.call("get_game", {"game_id": g["id"]})
        fens += [p["fen"] for p in m["result"]["plies"][:24]]
    for i, fen in enumerate(fens):
        call("opening_at", {"fen": fen})
        call("book_moves", {"fen": fen})
        call("book_reply", {"fen": fen, "mode": "pinned"})
        for src in ("games", "elite", "level"):
            call("explorer_lookup", {"fen": fen, "source": src})
    call("opening_family_at", {"fens": list(reversed(fens[:25]))})
    call("maia_predict", {"moves": ["e2e4"]})
    for fid in sc_friend_games(sc):
        call("friends_game", {"id": fid})
    call("friends_opening", {"id": "none"})
    call("friends_live_game", {"id": "none"})


def sc_friend_games(sc: Sidecar) -> list[int]:
    con = sqlite3.connect(f"file:{sc.db}?mode=ro", uri=True)
    try:
        return [r[0] for r in con.execute("SELECT id FROM friend_games ORDER BY id")]
    finally:
        con.close()


def table_rows(db: Path, d: Dump):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        for t in names:
            yield t, "__table__", ""
            cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
            try:
                cur = con.execute(f'SELECT rowid, * FROM "{t}" ORDER BY rowid')
                keyed = True
            except sqlite3.OperationalError:
                cur = con.execute(f'SELECT * FROM "{t}" ORDER BY {", ".join(str(i + 1) for i in range(len(cols)))}')
                keyed = False
            blank = [i for i, c in enumerate(cols) if (t, c) in VOLATILE_COLUMNS]
            for row in cur:
                vals = list(row[1:] if keyed else row)
                for i in blank:
                    vals[i] = VOLATILE
                yield t, (row[0] if keyed else None), d.norm(canon([v.hex() if isinstance(v, bytes) else v for v in vals]))
        schema = "\n".join(r[0] or "" for r in con.execute("SELECT sql FROM sqlite_master ORDER BY type, name"))
        yield "__schema__", None, schema
    finally:
        con.close()


def game_worker(code: Path, db_src: Path, tmp: Path, games: list[int], out: Path, d: Dump) -> dict:
    data = tmp / "data"
    prepare_data_dir(data, BOOKS if BOOKS.exists() else None)
    shutil.copy(db_src, data / "zugzwang.db")
    sc = Sidecar(code, data / "zugzwang.db", data, tmp / "stderr.log")
    wd = Dump(code, tmp)
    settle(sc, tmp / "stderr.log")
    n = 0
    with gzip.open(out, "wt", encoding="utf-8") as f:
        def put(method, params):
            nonlocal n
            m, evs = sc.call(method, params, timeout=600)
            f.write(json.dumps(wd.record(f"{method}|{canon(params)}", m, evs), ensure_ascii=False) + "\n")
            n += 1
            return m.get("result")
        for gid in games:
            g = put("get_game", {"game_id": gid})
            if g is None:
                continue
            ana = g.get("analysis")
            if ana:
                for mv in ana["moves"]:
                    put("explain_move", {"game_id": gid, "ply": mv["ply"]})
            put("game_report", {"game_id": gid})
            put("review_extras", {"game_id": gid})
            for r in g.get("runs", []):
                if ana and r["id"] == ana["runId"]:
                    continue
                put("get_game", {"game_id": gid, "run_id": r["id"]})
                put("game_report", {"game_id": gid, "run_id": r["id"]})
                put("review_extras", {"game_id": gid, "run_id": r["id"]})
    code_ = sc.stop()
    return {"calls": n, "exit": code_}


def summarize(out: Path) -> dict:
    summ = {"sections": {}, "methods": {}, "tables": {}, "labels": {}}
    files = [("boot", out / "boot.jsonl.gz"), ("global", out / "global.jsonl.gz")]
    files += [("games", p) for p in sorted(out.glob("games-*.jsonl.gz"))]
    acc: dict[str, list] = {}
    for sec, p in files:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                meth = rec["k"].split("|", 1)[0]
                r, evs = norm_record(rec)
                h = sha(rec["k"] + "\x00" + r + "\x00" + "\x01".join(evs))
                acc.setdefault(f"{sec}:{meth}", []).append(h)
                if meth == "get_game" and '"run_id"' not in rec["k"]:
                    body = json.loads(rec["r"])
                    for mv in ((body.get("analysis") or {}).get("moves") or []):
                        c = mv.get("classification") or "none"
                        summ["labels"][c] = summ["labels"].get(c, 0) + 1
    for k, hs in sorted(acc.items()):
        summ["methods"][k] = {"n": len(hs), "sha256": sha("".join(sorted(hs)))}
    tacc: dict[str, list] = {}
    with gzip.open(out / "tables.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            t, key, h = json.loads(line)
            hs = tacc.setdefault(t, [])
            if key != "__table__":
                hs.append(h)
    for t, hs in sorted(tacc.items()):
        summ["tables"][t] = {"rows": len(hs), "sha256": sha("".join(hs))}
    summ["labels"] = dict(sorted(summ["labels"].items()))
    return summ


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", type=Path, required=True)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--games", type=int, default=0, help="only the newest N games in step 4 (a quick look)")
    ap.add_argument("--rehash", action="store_true", help="only recompute tables.jsonl.gz and summary.json of --out")
    a = ap.parse_args()
    if a.rehash:
        out = a.out.resolve()
        with gzip.open(out / "tables.jsonl.gz", "wt", encoding="utf-8") as f:
            for t_, key, row in table_rows(out / "final.db", Dump(a.code, out)):
                f.write(json.dumps([t_, key, sha(row)]) + "\n")
        (out / "summary.json").write_text(json.dumps(summarize(out), indent=1, sort_keys=True) + "\n")
        print(f"rehashed {out}")
        return
    code = a.code.resolve()
    out = a.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    t_all = time.monotonic()
    meta = {"code": str(code),
            "commit": subprocess.run(["git", "-C", str(code), "rev-parse", "HEAD"], capture_output=True,
                                     text=True).stdout.strip(),
            "dirty": bool(subprocess.run(["git", "-C", str(code), "status", "--porcelain"], capture_output=True,
                                         text=True).stdout.strip()),
            "db": str(a.db.resolve()), "db_sha256": None,
            "local_date": date.today().isoformat(), "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "load_start": os.getloadavg()}
    with tempfile.TemporaryDirectory(prefix="clean1-") as t:
        tmp = Path(t)
        data = tmp / "data"
        prepare_data_dir(data, BOOKS if BOOKS.exists() else None)
        shutil.copy(a.db, data / "zugzwang.db")
        sc = Sidecar(code, data / "zugzwang.db", data, tmp / "stderr.log")
        d = Dump(code, tmp)
        meta["settle_s"] = round(settle(sc, tmp / "stderr.log"), 1)
        boot = [d.norm(canon([n, dd])) for _t, n, dd in sc.events]
        with gzip.open(out / "boot.jsonl.gz", "wt", encoding="utf-8") as f:
            f.write(json.dumps({"k": "boot|events", "r": "", "ev": boot}, ensure_ascii=False) + "\n")
        recs: list = []
        t0 = time.monotonic()
        # a first pass starts what the methods build on first use (the trainer's indexes, the overview, the caches);
        # only the second, once nothing is left running, is kept
        global_calls(sc, d, [])
        sc.quiet_for(5.0)
        meta["warm_s"] = round(time.monotonic() - t0, 1)
        t0 = time.monotonic()
        global_calls(sc, d, recs)
        meta["global_s"] = round(time.monotonic() - t0, 1)
        with gzip.open(out / "global.jsonl.gz", "wt", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        meta["boot_exit"] = sc.stop()
        shutil.copy(tmp / "stderr.log", out / "boot-stderr.log")
        src_con = sqlite3.connect(data / "zugzwang.db")
        dst_con = sqlite3.connect(out / "final.db")
        src_con.backup(dst_con)
        dst_con.close()
        src_con.close()
        with gzip.open(out / "tables.jsonl.gz", "wt", encoding="utf-8") as f:
            for t_, key, row in table_rows(out / "final.db", d):
                f.write(json.dumps([t_, key, sha(row)]) + "\n")
        con = sqlite3.connect(f"file:{out / 'final.db'}?mode=ro", uri=True)
        gids = [r[0] for r in con.execute("SELECT id FROM games ORDER BY id")]
        con.close()
        if a.games:
            gids = gids[-a.games:]
        shards = [gids[i::a.jobs] for i in range(a.jobs)]
        t0 = time.monotonic()
        with ThreadPoolExecutor(a.jobs) as ex:
            futs = []
            for i, sh in enumerate(shards):
                wt = tmp / f"w{i}"
                futs.append(ex.submit(game_worker, code, out / "final.db", wt, sh, out / f"games-{i}.jsonl.gz", d))
            meta["workers"] = [f.result() for f in futs]
        meta["games_s"] = round(time.monotonic() - t0, 1)
        meta["games"] = len(gids)
    meta["load_end"] = os.getloadavg()
    meta["total_s"] = round(time.monotonic() - t_all, 1)
    summ = summarize(out)
    (out / "summary.json").write_text(json.dumps(summ, indent=1, sort_keys=True) + "\n")
    (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    calls = sum(v["n"] for v in summ["methods"].values())
    print(f"dump {meta['commit'][:12]}{' (dirty)' if meta['dirty'] else ''}: {calls} replies over "
          f"{len(summ['methods'])} section:methods, {len(summ['tables'])} tables, {meta['games']} games, "
          f"{meta['total_s']} s -> {out}")


if __name__ == "__main__":
    main()
