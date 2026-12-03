"""WHY-0 B: the fresh Lichess sample (WHY.md "Data"). No engine.

    python tools/why0/extract_fresh.py <dump.pgn.zst> <month> <out.jsonl> [rate]

Reads the whole dump (`zstd -dc`) and keeps a game when sha1("why0-sample:" + id)'s first two bytes are divisible by <rate>
(16384 by default), it passes POS-1's filters (tools/pos1/extract_lichess.py `keep`), has no BOT on either side, and its id is in
neither POS-1's set (.work/pos1/li_2026-0{8,9}.jsonl) nor POS-2's (.work/pos2/fresh_2026-0{8,9}.jsonl); the overlaps are dropped and
counted. One JSON line per kept game in POS-1's format plus "half" (sha1("why0:" + id)[0] & 1: 0 = A, 1 = B) and the PGN's headers
needed to rebuild it. Prints what it read, kept and dropped, and the time taken.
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
OLD_SETS = [MAIN / ".work" / "pos1" / f"li_2026-0{m}.jsonl" for m in (8, 9)] + \
           [MAIN / ".work" / "pos2" / f"fresh_2026-0{m}.jsonl" for m in (8, 9)]


def old_ids() -> set[str]:
    ids: set[str] = set()
    for p in OLD_SETS:
        with open(p) as f:
            for line in f:
                ids.add(json.loads(line)["id"])
    return ids


def half(gid: str) -> int:
    return hashlib.sha1(("why0:" + gid).encode()).digest()[0] & 1


def picked(gid: str, rate: int) -> bool:
    d = hashlib.sha1(("why0-sample:" + gid).encode()).digest()
    return int.from_bytes(d[:2], "big") % rate == 0


def main() -> int:
    path, month, out = sys.argv[1], sys.argv[2], sys.argv[3]
    rate = int(sys.argv[4]) if len(sys.argv) > 4 else 16384
    t0 = time.time()
    old = old_ids()
    proc = subprocess.Popen(["zstd", "-dc", path], stdout=subprocess.PIPE, bufsize=1 << 20)
    read = kept = in_old = bots = 0
    h: dict = {}
    with open(out, "w") as fo:
        for raw in proc.stdout:
            if raw[:1] == b"[":
                line = raw.decode("utf-8", "replace").rstrip("\n")
                sp = line.find(" ")
                h[line[1:sp]] = line[sp + 2:-2]
                continue
            if not raw[:1].isdigit():
                continue
            read += 1
            gid = h.get("Site", "").rsplit("/", 1)[-1]
            if picked(gid, rate):
                line = raw.decode("utf-8", "replace").rstrip("\n")
                if "%eval" in line[:200]:
                    sans, evs, clks = parse_moves(line)
                    if keep(h, sans, evs, clks):
                        if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
                            bots += 1
                        elif gid in old:
                            in_old += 1
                        else:
                            fo.write(json.dumps({"id": gid, "month": month, "we": int(h["WhiteElo"]),
                                                 "be": int(h["BlackElo"]), "tc": h["TimeControl"], "eco": h.get("ECO", "?"),
                                                 "res": h.get("Result"), "term": h.get("Termination"),
                                                 "date": h.get("UTCDate"), "san": sans, "half": half(gid)},
                                                separators=(",", ":")) + "\n")
                            kept += 1
            h = {}
    proc.wait()
    print(f"{path}: read {read:,} games, kept {kept:,} at 1 in {rate} by hash; dropped: {bots} with a BOT, {in_old} already in "
          f"POS-1's or POS-2's set ({len(old):,} ids checked) ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
