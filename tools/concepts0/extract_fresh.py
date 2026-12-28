"""CONCEPTS-0: the fresh Lichess sample (EXPLANATIONS.md "CONCEPTS-0", D). No engine.

    python tools/concepts0/extract_fresh.py <month> [rate=256]     # .work/xp/CONCEPTS-0/fresh_<month>.jsonl

Reads the whole dump on disk (`zstd -dc`), keeps a game when sha1("concepts0-sample:" + id)'s first two bytes are divisible by the
rate, it passes POS-1's filters (tools/pos1/extract_lichess.py `keep`), has no BOT, and its id is in none of POS-1's, POS-2's or
WHY-0's sets (WHY-0's is where EVAL-0's moves came from; EVAL-0's game positions are POS-1's): the overlaps are dropped and counted.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.concepts0 import common as C  # noqa: E402
from tools.pos1.extract_lichess import keep, parse_moves  # noqa: E402

OLD = {"POS-1": [C.MAIN / ".work" / "pos1" / f"li_2026-0{m}.jsonl" for m in (8, 9)],
       "POS-2": [C.MAIN / ".work" / "pos2" / f"fresh_2026-0{m}.jsonl" for m in (8, 9)],
       "WHY-0 / EVAL-0": [C.MAIN / ".work" / "why0" / f"fresh_2026-0{m}.jsonl" for m in (8, 9)]}


def old_ids() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for name, paths in OLD.items():
        ids = out.setdefault(name, set())
        for p in paths:
            with open(p) as f:
                for line in f:
                    ids.add(json.loads(line)["id"])
    return out


def picked(gid: str, rate: int) -> bool:
    return int.from_bytes(C.digest("concepts0-sample:" + gid)[:2], "big") % rate == 0


def main() -> int:
    month = sys.argv[1]
    rate = int(sys.argv[2]) if len(sys.argv) > 2 else 256
    path = C.DUMPS[month]
    C.DATA.mkdir(parents=True, exist_ok=True)
    out = C.DATA / f"fresh_{month}.jsonl"
    t0 = time.time()
    old = old_ids()
    proc = subprocess.Popen(["zstd", "-dc", str(path)], stdout=subprocess.PIPE, bufsize=1 << 20)
    read = kept = bots = 0
    overlap = {k: 0 for k in old}
    h: dict = {}
    with open(str(out) + ".partial", "w") as fo:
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
            if picked(gid, rate) and b"%eval" in raw[:200]:
                sans, evs, clks = parse_moves(raw.decode("utf-8", "replace").rstrip("\n"))
                if keep(h, sans, evs, clks):
                    hit = [k for k, ids in old.items() if gid in ids]
                    if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
                        bots += 1
                    elif hit:
                        for k in hit:
                            overlap[k] += 1
                    else:
                        fo.write(json.dumps({"id": gid, "month": month, "we": int(h["WhiteElo"]), "be": int(h["BlackElo"]),
                                             "tc": h["TimeControl"], "eco": h.get("ECO", "?"), "res": h.get("Result"),
                                             "term": h.get("Termination"), "w": h.get("White"), "b": h.get("Black"),
                                             "san": sans, "ev": evs, "clk": clks, "half": C.half(gid)},
                                            separators=(",", ":")) + "\n")
                        kept += 1
            h = {}
    proc.wait()
    (C.DATA / f"fresh_{month}.jsonl.partial").rename(out)
    msg = (f"{path.name}: read {read:,} games, kept {kept:,} at 1 in {rate} by hash; dropped: {bots} with a BOT, already in an earlier "
           f"set {overlap} (ids checked {({k: len(v) for k, v in old.items()})}); {time.time() - t0:.0f} s, load {C.load_avg()}")
    print(msg)
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / f"extract_{month}.out").write_text(msg + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
