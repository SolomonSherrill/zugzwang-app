#!/usr/bin/env python3
"""CLEAN-1 B: compare two dumps of tools/clean1/dump.py (the baseline first).

    .venv/bin/python tools/clean1/compare.py <baseline dump> <new dump> [--max 10]

Prints "identical" when every reply, event and table row matches, else each difference with where it is: the section
and method, the call (its arguments) and the first JSON path that differs, or the table, the row and its columns.
Exit 0 when identical, 1 otherwise.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from normalize import record as norm_record  # noqa: E402


def load(d: Path, sec: str, meth: str) -> dict:
    files = [d / f"{sec}.jsonl.gz"] if sec != "games" else sorted(d.glob("games-*.jsonl.gz"))
    out = {}
    for p in files:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                if not line.startswith('{"k": "' + meth + "|"):
                    continue
                rec = json.loads(line)
                key = rec["k"]
                while key in out:              # the same call made twice in a section: numbered
                    key += "#"
                out[key] = norm_record(rec)
    return out


def first_path(a, b, path="$"):
    if type(a) is not type(b):
        return path, a, b
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}.{k}", a.get(k, "<absent>"), b.get(k, "<absent>")
            got = first_path(a[k], b[k], f"{path}.{k}")
            if got:
                return got
        return None
    if isinstance(a, list):
        for i, (x, y) in enumerate(zip(a, b)):
            got = first_path(x, y, f"{path}[{i}]")
            if got:
                return got
        if len(a) != len(b):
            return f"{path}.length", len(a), len(b)
        return None
    return None if a == b else (path, a, b)


def short(v, n=160):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + "…"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("new", type=Path)
    ap.add_argument("--max", type=int, default=10, help="differences shown per method or table")
    a = ap.parse_args()
    mb, mn = (json.loads((x / "meta.json").read_text()) for x in (a.base, a.new))
    sb, sn = (json.loads((x / "summary.json").read_text()) for x in (a.base, a.new))
    print(f"baseline {mb['commit'][:12]}{' (dirty)' if mb.get('dirty') else ''} on {mb['local_date']} vs "
          f"{mn['commit'][:12]}{' (dirty)' if mn.get('dirty') else ''} on {mn['local_date']}")
    if mb["local_date"] != mn["local_date"]:
        print(f"NOTE: taken on different days ({mb['local_date']}, {mn['local_date']}): the trainer's schedule and "
              "anything dated by the day may differ for that reason alone")
    diffs = 0
    for key in sorted(set(sb["methods"]) | set(sn["methods"])):
        x, y = sb["methods"].get(key), sn["methods"].get(key)
        if x == y:
            continue
        diffs += 1
        sec, meth = key.split(":", 1)
        print(f"DIFF {key}: baseline {x and x['n']} replies, new {y and y['n']}")
        if not x or not y:
            continue
        lb, ln = load(a.base, sec, meth), load(a.new, sec, meth)
        shown = 0
        for k in sorted(set(lb) | set(ln)):
            if lb.get(k) == ln.get(k):
                continue
            if shown >= a.max:
                print("  …")
                break
            shown += 1
            if k not in lb or k not in ln:
                print(f"  {k}: only in {'new' if k not in lb else 'baseline'}")
                continue
            (rb, eb), (rn, en) = lb[k], ln[k]
            if rb != rn:
                p, vb, vn = first_path(json.loads(rb), json.loads(rn)) or ("$", "?", "?")
                print(f"  {k}: reply differs at {p}: {short(vb)} -> {short(vn)}")
            if eb != en:
                print(f"  {k}: events differ: {short(eb)} -> {short(en)}")
        n_diff = sum(1 for k in set(lb) | set(ln) if lb.get(k) != ln.get(k))
        print(f"  {n_diff} of {max(len(lb), len(ln))} calls differ")
    for t in sorted(set(sb["tables"]) | set(sn["tables"])):
        x, y = sb["tables"].get(t), sn["tables"].get(t)
        if x == y:
            continue
        diffs += 1
        print(f"DIFF table {t}: baseline {x and x['rows']} rows, new {y and y['rows']}")
        rows = {}
        for which, d in (("b", a.base), ("n", a.new)):
            with gzip.open(d / "tables.jsonl.gz", "rt") as f:
                for line in f:
                    tt, key, h = json.loads(line)
                    if tt == t and key != "__table__":
                        rows.setdefault(key, {})[which] = h
        bad = [k for k, v in rows.items() if v.get("b") != v.get("n")]
        print(f"  {len(bad)} rows differ; first: {bad[:a.max]}")
        if t != "__schema__" and bad and (a.base / "final.db").exists() and (a.new / "final.db").exists():
            cb, cn = (sqlite3.connect(f"file:{d / 'final.db'}?mode=ro", uri=True) for d in (a.base, a.new))
            cols = [r[1] for r in cb.execute(f'PRAGMA table_info("{t}")')]
            for k in bad[:3]:
                if k is None:
                    continue
                rb = cb.execute(f'SELECT * FROM "{t}" WHERE rowid=?', (k,)).fetchone()
                rn = cn.execute(f'SELECT * FROM "{t}" WHERE rowid=?', (k,)).fetchone()
                if rb is None or rn is None:
                    print(f"  rowid {k}: only in {'new' if rb is None else 'baseline'}")
                    continue
                for c, vb, vn in zip(cols, rb, rn):
                    if vb != vn:
                        print(f"  rowid {k} column {c}: {short(vb)} -> {short(vn)}")
    if diffs:
        print(f"{diffs} difference(s)")
        return 1
    n = sum(v["n"] for v in sb["methods"].values())
    rows = sum(v["rows"] for v in sb["tables"].values())
    print(f"identical ({n} replies over {len(sb['methods'])} section:methods, {rows} rows in {len(sb['tables'])} tables)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
