"""MAIA-0: the held-out Lichess sample (MAIA.md "Samples and halves"), one pass over a monthly dump. No engine, no Maia.

    python tools/maia0/extract.py <dump.pgn.zst> <month> <out.jsonl> [rate_all] [rate_eval]

Reads the whole dump (`zstd -dc`). A game is kept when it is Standard, has both ratings, a time control, at least 10
plies, no BOT title on either side, and Termination Normal or Time forfeit, and when it is picked:
  - "all": sha1("maia0-sample:" + id)'s first two bytes divisible by rate_all (256): the unbiased sample (C, D's anchor);
  - "ev":  it carries [%eval] from its first move, and the same hash divisible by rate_eval (32): E's decisions.
Each kept game is one JSON line: id, month, the two ratings, time control, speed, result, termination, the moves (SAN),
the [%eval] after each move as Lichess wrote it (pawns from White's side, or "#n"; null where absent), the clock after
each move in seconds, the flags "all"/"ev" and the half (tools/maia0/common.py). Accounts are not copied.
Prints what it read and kept, and the time taken.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.maia0.common import half, parse_tc, picked, speed_of  # noqa: E402
from tools.pos1.extract_lichess import parse_moves  # noqa: E402

KEEP_TERM = {"Normal", "Time forfeit"}


def eligible(h: dict) -> bool:
    if not h.get("WhiteElo", "?").isdigit() or not h.get("BlackElo", "?").isdigit():
        return False
    if parse_tc(h.get("TimeControl", "-")) is None:
        return False
    if h.get("Termination") not in KEEP_TERM:
        return False
    if h.get("WhiteTitle") == "BOT" or h.get("BlackTitle") == "BOT":
        return False
    return h.get("Variant", "Standard") == "Standard"


def main() -> int:
    path, month, out = sys.argv[1], sys.argv[2], sys.argv[3]
    rate_all = int(sys.argv[4]) if len(sys.argv) > 4 else 256
    rate_ev = int(sys.argv[5]) if len(sys.argv) > 5 else 32
    t0 = time.time()
    proc = subprocess.Popen(["zstd", "-dc", path], stdout=subprocess.PIPE, bufsize=1 << 20)
    read = kept = n_all = n_ev = bots = 0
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
            f_all = picked(gid, rate_all)
            f_ev = "%eval" in line[:200] and picked(gid, rate_ev)
            if (f_all or f_ev) and eligible(h):
                sans, evs, clks = parse_moves(line)
                if len(sans) >= 10 and (not f_ev or evs[0] is not None):
                    base, inc = parse_tc(h["TimeControl"])
                    spd = speed_of(base, inc)
                    if spd != "ultrabullet":
                        fo.write(json.dumps({"id": gid, "month": month, "we": int(h["WhiteElo"]),
                                             "be": int(h["BlackElo"]), "tc": h["TimeControl"], "speed": spd,
                                             "res": h.get("Result"), "term": h.get("Termination"),
                                             "san": sans, "ev": evs, "clk": clks, "all": f_all, "ev_s": f_ev,
                                             "half": half(gid)}, separators=(",", ":")) + "\n")
                        kept += 1
                        n_all += f_all
                        n_ev += f_ev
            elif (f_all or f_ev) and (h.get("WhiteTitle") == "BOT" or h.get("BlackTitle") == "BOT"):
                bots += 1
            h = {}
    proc.wait()
    print(f"{path}: read {read:,} games; kept {kept:,} (all-sample {n_all:,} at 1 in {rate_all}, eval-sample {n_ev:,} "
          f"at 1 in {rate_ev}); {bots:,} picked games dropped for a BOT; exit {proc.returncode} ({time.time() - t0:.0f} s)")
    return 0 if proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
