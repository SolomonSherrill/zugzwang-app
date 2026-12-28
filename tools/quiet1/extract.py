"""QUIET-1 Q1: fresh Lichess games from the start of the 2026-11 dump. No engine.

    python tools/quiet1/extract.py [rate=16]      # .work/xp/QUIET-1/fresh_2026-11.jsonl

Reads the dump's first 400 MiB (a range request; the zstd stream ends cut, the last game is dropped), CONCEPTS-0's filters (POS-1's
`keep`, no BOT, evals and clocks present), 1 in rate by sha1("quiet1-sample:" + id). Disjoint from every earlier run by the month
(checked on each kept game's UTCDate) and by id against POS-1's, POS-2's, WHY-0's and CONCEPTS-0's sets.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.concepts0 import extract_fresh as XF  # noqa: E402
from tools.pos1.extract_lichess import keep, parse_moves  # noqa: E402
from tools.quiet1 import common as Q  # noqa: E402


def main() -> int:
    rate = int(sys.argv[1]) if len(sys.argv) > 1 else 16
    t0 = time.time()
    old = set().union(*XF.old_ids().values())
    for m in ("2026-08", "2026-09"):
        old |= {r["id"] for r in Q.rows(Q.MAIN / ".work" / "xp" / "CONCEPTS-0" / f"fresh_{m}.jsonl")}
    proc = subprocess.Popen(["zstd", "-dcq", str(Q.DATA / "dl" / "li_2026-11.prefix.zst")], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1 << 20)
    read = kept = bots = hit = off = 0
    dates = set()
    h: dict = {}
    with open(Q.DATA / f"fresh_{Q.MONTH}.jsonl", "w") as fo:
        for raw in proc.stdout:
            if not raw.endswith(b"\n"):
                break
            if raw[:1] == b"[":
                line = raw.decode("utf-8", "replace").rstrip("\n")
                sp = line.find(" ")
                h[line[1:sp]] = line[sp + 2:-2]
                continue
            if not raw[:1].isdigit():
                continue
            read += 1
            gid = h.get("Site", "").rsplit("/", 1)[-1]
            if int(Q.sha("quiet1-sample:" + gid)[:4], 16) % rate == 0 and b"%eval" in raw[:200]:
                sans, evs, clks = parse_moves(raw.decode("utf-8", "replace").rstrip("\n"))
                if keep(h, sans, evs, clks):
                    d = h.get("UTCDate", "")
                    if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
                        bots += 1
                    elif not d.startswith("2026.11"):
                        off += 1
                    elif gid in old:
                        hit += 1
                    else:
                        dates.add(d)
                        fo.write(json.dumps({"id": gid, "month": Q.MONTH, "we": int(h["WhiteElo"]), "be": int(h["BlackElo"]), "tc": h["TimeControl"],
                                             "eco": h.get("ECO", "?"), "res": h.get("Result"), "term": h.get("Termination"), "w": h.get("White"),
                                             "b": h.get("Black"), "san": sans, "ev": evs, "clk": clks, "half": Q.half(gid)}, separators=(",", ":")) + "\n")
                        kept += 1
            h = {}
    proc.kill()
    msg = (f"lichess 2026-11, the dump's first 400 MiB: read {read:,} games, kept {kept:,} at 1 in {rate} by hash, played {min(dates)} to {max(dates)}; dropped: {bots} with a BOT, "
           f"{off} not of the month, {hit} already in an earlier run's set ({len(old):,} ids checked: POS-1, POS-2, WHY-0 / EVAL-0, CONCEPTS-0); {time.time() - t0:.0f} s, load {Q.load_avg()}")
    print(msg)
    (Q.SCRATCH / "extract_2026-11.out").write_text(msg + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
