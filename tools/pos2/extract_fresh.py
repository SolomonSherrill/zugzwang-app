"""POS-2 B: the fresh Lichess sample (POSITIONAL.md "POS-2", "Data and splits"). No engine.

    python tools/pos2/extract_fresh.py <dump.pgn.zst> <month> <out.jsonl> [rate]

Reads the whole dump (`zstd -dc`) and keeps a game when sha1("pos2-sample:" + id)'s first two bytes are divisible by <rate>
(256 by default), it meets POS-1's filters (tools/pos1/extract_lichess.py `keep`: [%eval] on its first move, [%clk], both
ratings, a time control, at least 20 plies, Termination Normal or Time forfeit, Standard), **no BOT on either side** (the
WhiteTitle / BlackTitle headers), and **its id is not in POS-1's set** (every id of .work/pos1/li_2026-08.jsonl and
li_2026-09.jsonl; the overlap is dropped and counted). Each kept game is one JSON line in POS-1's format plus "half"
(sha1("pos2:" + id)[0] & 1: 0 = fresh A, 1 = fresh B). Prints what it read, kept and dropped, and the time taken.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.pos1.extract_lichess import keep, parse_moves  # noqa: E402

MAIN = Path.home() / "zugzwang"
POS1_SETS = [MAIN / ".work" / "pos1" / f"li_2026-0{m}.jsonl" for m in (8, 9)]


def pos1_ids() -> set[str]:
    ids: set[str] = set()
    for p in POS1_SETS:
        with open(p) as f:
            for line in f:
                ids.add(line[7:line.index('"', 7)])      # {"id":"XXXXXXXX",...
    return ids


def half(gid: str) -> int:
    return hashlib.sha1(("pos2:" + gid).encode()).digest()[0] & 1


def picked(gid: str, rate: int) -> bool:
    d = hashlib.sha1(("pos2-sample:" + gid).encode()).digest()
    return int.from_bytes(d[:2], "big") % rate == 0


def main() -> int:
    path, month, out = sys.argv[1], sys.argv[2], sys.argv[3]
    rate = int(sys.argv[4]) if len(sys.argv) > 4 else 256
    t0 = time.time()
    old = pos1_ids()
    proc = subprocess.Popen(["zstd", "-dc", path], stdout=subprocess.PIPE, bufsize=1 << 20)
    read = kept = in_pos1 = bots = 0
    h: dict = {}
    with open(out, "w") as fo:
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("["):
                sp = line.find(" ")
                h[line[1:sp]] = line[sp + 2:-2]
                continue
            if not line or not line[0].isdigit():
                continue
            read += 1
            gid = h.get("Site", "").rsplit("/", 1)[-1]
            if picked(gid, rate) and "%eval" in line[:200]:
                sans, evs, clks = parse_moves(line)
                if keep(h, sans, evs, clks):
                    if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
                        bots += 1
                    elif gid in old:
                        in_pos1 += 1
                    else:
                        fo.write(json.dumps({"id": gid, "month": month, "we": int(h["WhiteElo"]),
                                             "be": int(h["BlackElo"]), "tc": h["TimeControl"], "eco": h.get("ECO", "?"),
                                             "res": h.get("Result"), "term": h.get("Termination"), "w": h.get("White"),
                                             "b": h.get("Black"), "san": sans, "ev": evs, "clk": clks,
                                             "half": half(gid)}, separators=(",", ":")) + "\n")
                        kept += 1
            h = {}
    proc.kill()
    print(f"{path}: read {read:,} games, kept {kept:,} at 1 in {rate} by hash; dropped: {bots:,} with a BOT, "
          f"{in_pos1:,} already in POS-1's set ({len(old):,} ids checked) ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
