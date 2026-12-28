"""ACC-FIX B1/B2: every REAL-affinity column of a library file, as SQLite stores it (typeof() and the value), for the trace.

    python -I tools/accfix/read_reals.py <library.db>   -> JSON on stdout
"""
import json
import sqlite3
import sys

con = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
out = {}
for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
    cols = [(r[1], r[2]) for r in con.execute(f'PRAGMA table_info("{t}")')]
    reals = [c for c, ty in cols if ty.upper() in ("REAL", "FLOAT", "DOUBLE", "NUMERIC")]
    if not reals:
        continue
    n = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
    rows = []
    for c in reals:
        types = dict(con.execute(f'SELECT typeof("{c}"), COUNT(*) FROM "{t}" GROUP BY 1').fetchall())
        rng = con.execute(f'SELECT MIN("{c}"), MAX("{c}") FROM "{t}" WHERE typeof("{c}") IN (\'real\', \'integer\')').fetchone()
        rows.append({"column": c, "types": types, "min": rng[0], "max": rng[1]})
    out[t] = {"rows": n, "columns": rows}
runs = con.execute("SELECT id, typeof(white_accuracy), white_accuracy, typeof(black_accuracy), black_accuracy, engine_name, depth "
                   "FROM analysis_runs").fetchall()
out["analysis_runs.accuracy"] = runs
print(json.dumps(out))
