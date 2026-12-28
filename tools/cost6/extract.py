"""COST-6 Z1 (b): the fresh Lichess games, from the first part of October 2026's dump. No engine.

    python tools/cost6/extract.py        # .work/xp/COST-6/fresh_2026-10.jsonl; review/scratch/cost6/extract.out

The part was fetched as a byte range from the file's start, so the games are the month's first ones. Kept: games POS-1's filter keeps (rated,
with evaluations and clocks, 20 plies or more), no BOT, and an id in none of the earlier runs' Lichess lists.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost6 import common as C  # noqa: E402
from tools.pos1.extract_lichess import keep, parse_moves  # noqa: E402


def old_ids() -> dict[str, set[str]]:
    from tools.concepts0.extract_fresh import OLD
    lists = {**OLD, "CONCEPTS-0": sorted((C.MAIN / ".work" / "xp" / "CONCEPTS-0").glob("fresh_*.jsonl")),
             "QUIET-1": sorted((C.MAIN / ".work" / "xp" / "QUIET-1").glob("fresh*.jsonl")),
             "EXPLAIN-FIX": sorted((C.MAIN / ".work" / "xp" / "EXPLAIN-FIX").glob("fresh*.jsonl"))}
    out: dict[str, set[str]] = {}
    for name, paths in lists.items():
        ids = out.setdefault(name, set())
        for p in paths:
            for x in C.rows(p):
                ids.add(x["id"])
    return out


def main() -> int:
    t0 = time.time()
    old = old_ids()
    proc = subprocess.Popen(["zstd", "-dc", str(C.DUMP)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1 << 20)
    read = kept = bots = 0
    overlap = {k: 0 for k in old}
    h: dict = {}
    first = last = None
    with open(C.FRESH, "w") as fo:
        for raw in proc.stdout:
            if raw[:1] == b"[":
                line = raw.decode("utf-8", "replace").rstrip("\n")
                sp = line.find(" ")
                h[line[1:sp]] = line[sp + 2:-2]
                continue
            if not raw[:1].isdigit():
                continue
            read += 1
            last = (h.get("UTCDate"), h.get("UTCTime"))
            first = first or last
            if b"%eval" in raw[:200] and raw.endswith(b"\n"):
                gid = h.get("Site", "").rsplit("/", 1)[-1]
                sans, evs, clks = parse_moves(raw.decode("utf-8", "replace").rstrip("\n"))
                if keep(h, sans, evs, clks):
                    hit = [k for k, ids in old.items() if gid in ids]
                    if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
                        bots += 1
                    elif hit:
                        for k in hit:
                            overlap[k] += 1
                    else:
                        fo.write(json.dumps({"id": gid, "month": C.MONTH, "we": int(h["WhiteElo"]), "be": int(h["BlackElo"]), "tc": h["TimeControl"],
                                             "res": h.get("Result"), "san": sans, "ev": evs, "half": C.half(gid)}, separators=(",", ":")) + "\n")
                        kept += 1
            h = {}
    proc.wait()
    msg = (f"October 2026, the first {C.DUMP.stat().st_size:,} bytes of the month's file: {read:,} games read ({first} to {last} UTC), {kept:,} kept; dropped: "
           f"{bots} with a BOT, already in an earlier list {overlap} (ids checked {({k: len(v) for k, v in old.items()})}); {time.time() - t0:.0f} s, {C.now()}")
    print(msg)
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "extract.out").write_text(msg + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
