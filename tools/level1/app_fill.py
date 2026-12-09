"""LEVEL-1 B5 in the app: the sidecar's own background fill (features/level.py) over a COPY of his data, timed.

    ZUGZWANG_DATA_DIR=<folder with maia/maia3-23m.npz> python tools/level1/app_fill.py <copy.db> [out file]

Starts sidecar/main.py on the copy (never the live database) with Maia on, waits for "ready", then reads level_status every
20 s until the fill has stopped; prints the runs and moves stored, the wall time, the fill's own log line (time predicting,
per position median), the load average and the two tables' size on disk (dbstat). No engine search is asked for.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    db = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if db == Path.home() / ".zugzwang" / "zugzwang.db":
        raise SystemExit("refusing the live database")
    env = {**os.environ, "ZUGZWANG_DB": str(db), "ZUGZWANG_MAIA": "1"}
    p = subprocess.Popen([sys.executable, str(ROOT / "sidecar" / "main.py")], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    lines: list[str] = []
    t0 = time.monotonic()
    n = 0

    def ask(method: str) -> dict:
        nonlocal n
        n += 1
        p.stdin.write(json.dumps({"id": n, "method": method, "params": {}}) + "\n")
        p.stdin.flush()
        while True:
            m = json.loads(p.stdout.readline())
            if m.get("id") == n:
                return m.get("result") or {}

    while True:
        m = json.loads(p.stdout.readline())
        if m.get("event") == "ready":
            break
    first = ask("level_status")
    lines.append(f"at start: {first}")
    while True:
        time.sleep(20)
        st = ask("level_status")
        print(f"{time.monotonic() - t0:7.0f} s {st}", flush=True)
        if not st.get("busy"):
            break
    wall = time.monotonic() - t0
    load = os.getloadavg()
    p.stdin.close()
    p.wait(timeout=60)
    log = (db.parent / "logs" / "sidecar.log")
    fill = [ln for ln in (log.read_text().splitlines() if log.exists() else []) if "level fill" in ln]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    size = {}
    try:
        for name in ("maia_runs", "maia_moves", "sqlite_autoindex_maia_moves_1"):
            r = con.execute("SELECT sum(pgsize) FROM dbstat WHERE name = ?", (name,)).fetchone()
            size[name] = r[0]
    except sqlite3.Error as exc:
        size["error"] = str(exc)
    rows = [x or 0 for x in con.execute("SELECT count(*), sum(length(top_json)) FROM maia_moves").fetchone()]
    runs = [x or 0 for x in con.execute("SELECT count(*), sum(moves > 0), sum(seconds) FROM maia_runs").fetchone()]
    lines += [f"end: {st}", f"wall from start to the fill's end {wall:.1f} s; load average {load[0]:.2f} {load[1]:.2f} {load[2]:.2f}",
              f"maia_runs {runs[0]:,} (with moves {runs[1]:,}; seconds predicting {runs[2]:.1f}); maia_moves {rows[0]:,} "
              f"(top_json bytes {rows[1]:,})", f"pages on disk (bytes): {size}", *fill[-3:]]
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
