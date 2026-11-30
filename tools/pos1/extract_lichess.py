"""POS-1: the Lichess set (POSITIONAL.md "Lichess set (LI)"), read from the monthly dumps on disk. No engine.

    python tools/pos1/extract_lichess.py <dump.pgn.zst> <month> <out.jsonl> [rate]

Reads the whole dump (`zstd -dc`), keeps a game when sha1("pos1-sample:" + id)'s first two bytes are divisible by <rate>
(128 by default: about one game in 128, spread over the whole month; POSITIONAL.md "Lichess set (LI)", as built), and when it when it has [%eval] on its first move, [%clk] on its
moves, both ratings, a time control (not correspondence), at least 20 plies, and Termination Normal or Time forfeit, and
writes every kept game as one JSON line: id, month, ratings, time control, ECO,
result, termination, the two accounts, the moves (SAN, annotations stripped), the evaluation after each move as Lichess
wrote it (pawns from White's side, or "#n"), and the clock after each move in seconds. Prints how many games it read and
kept, and the time taken. The output goes to .work/pos1/ (gitignored).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time

TOKEN = re.compile(r"\{([^}]*)\}|(\d+\.(?:\.\.)?)|([^\s{}]+)")
EVAL = re.compile(r"\[%eval ([^\]\s]+)")
CLK = re.compile(r"\[%clk (\d+):(\d+):(\d+(?:\.\d+)?)\]")
RESULTS = {"1-0", "0-1", "1/2-1/2", "*"}
KEEP_TERM = {"Normal", "Time forfeit"}


def parse_moves(text: str):
    sans, evs, clks = [], [], []
    for m in TOKEN.finditer(text):
        comment, num, tok = m.groups()
        if comment is not None:
            if not sans:
                continue
            e = EVAL.search(comment)
            c = CLK.search(comment)
            if e and len(evs) == len(sans) - 1:
                evs.append(e.group(1))
            if c and len(clks) == len(sans) - 1:
                h, mi, s = c.groups()
                clks.append(int(h) * 3600 + int(mi) * 60 + float(s))
        elif num is not None:
            continue
        elif tok in RESULTS:
            break
        else:
            san = tok.rstrip("?!")
            if not san:
                continue
            # pad the previous move's missing comment
            while len(evs) < len(sans):
                evs.append(None)
            while len(clks) < len(sans):
                clks.append(None)
            sans.append(san)
    while len(evs) < len(sans):
        evs.append(None)
    while len(clks) < len(sans):
        clks.append(None)
    return sans, evs, clks


def keep(h: dict, sans, evs, clks) -> bool:
    if not h.get("WhiteElo", "?").isdigit() or not h.get("BlackElo", "?").isdigit():
        return False
    tc = h.get("TimeControl", "-")
    if tc in ("-", "") or "+" not in tc:
        return False
    if h.get("Termination") not in KEEP_TERM:
        return False
    if len(sans) < 20 or evs[0] is None or clks[0] is None:
        return False
    return h.get("Variant", "Standard") == "Standard"


def main() -> int:
    path, month, out = sys.argv[1], sys.argv[2], sys.argv[3]
    rate = int(sys.argv[4]) if len(sys.argv) > 4 else 128
    t0 = time.time()
    proc = subprocess.Popen(["zstd", "-dc", path], stdout=subprocess.PIPE, bufsize=1 << 20)
    read = kept = 0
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
            d = hashlib.sha1(("pos1-sample:" + gid).encode()).digest()
            if int.from_bytes(d[:2], "big") % rate == 0 and "%eval" in line[:200]:
                sans, evs, clks = parse_moves(line)
                if keep(h, sans, evs, clks):
                    fo.write(json.dumps({"id": gid, "month": month, "we": int(h["WhiteElo"]), "be": int(h["BlackElo"]),
                                         "tc": h["TimeControl"], "eco": h.get("ECO", "?"), "res": h.get("Result"),
                                         "term": h.get("Termination"), "w": h.get("White"), "b": h.get("Black"),
                                         "san": sans, "ev": evs, "clk": clks}, separators=(",", ":")) + "\n")
                    kept += 1
            h = {}
    proc.kill()
    print(f"{path}: read {read:,} games, kept {kept:,} at 1 in {rate} by hash ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
