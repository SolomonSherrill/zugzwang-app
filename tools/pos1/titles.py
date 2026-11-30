"""POS-1 C: the players' titles of the Lichess set's games (to keep human play only: no BOT account on either side).

    python tools/pos1/titles.py <dump.pgn.zst> <li_<month>.jsonl> <out.tsv>

Reads the whole dump again and, for every game of the set (by id), writes id, WhiteTitle, BlackTitle ("" when none).
The extraction (extract_lichess.py) did not keep the titles; the spec asks for human play (ROADMAP 5b), so BOT games are
taken out in C (POSITIONAL.md "Chosen on half A" / "C as built").
"""
from __future__ import annotations

import json
import subprocess
import sys
import time


def main() -> int:
    path, setp, out = sys.argv[1:4]
    ids = {json.loads(line)["id"] for line in open(setp)}
    t0 = time.time()
    proc = subprocess.Popen(["zstd", "-dc", path], stdout=subprocess.PIPE, bufsize=1 << 20)
    h: dict = {}
    found = 0
    with open(out, "w") as fo:
        for raw in proc.stdout:
            if raw.startswith(b"["):
                line = raw.decode("utf-8", "replace").rstrip("\n")
                sp = line.find(" ")
                h[line[1:sp]] = line[sp + 2:-2]
                continue
            if raw[:1].isdigit():
                gid = h.get("Site", "").rsplit("/", 1)[-1]
                if gid in ids:
                    fo.write(f"{gid}\t{h.get('WhiteTitle', '')}\t{h.get('BlackTitle', '')}\n")
                    found += 1
                h = {}
    print(f"{path}: {found:,} of {len(ids):,} games found ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
