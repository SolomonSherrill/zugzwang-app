"""EXPLAIN-FIX D: new Lichess games for "why it works now" on a missed chance, the one family whose fresh items ran short (EXPLANATIONS.md
"EXPLAIN-FIX", F13). Month **2026-07**, which no earlier run used; every id is also checked against every earlier Lichess set.

    python tools/xfix/fresh.py extract <dump.pgn.zst part> <out.jsonl> [n=300]        # no engine
    python tools/xfix/fresh.py analyse <in.jsonl> <out.jsonl> [n] [workers=2]         # Stockfish 18, one thread each
    python tools/xfix/fresh.py items <analysed.jsonl> <study name>                    # its C items, their verdicts searched (2 engines)

A game is kept where Lichess's own evals show a missed chance: a move that costs its mover 0.15 of win probability or more, answered by one
that costs the other side as much. Order: sha1("xfix-pick:" + id).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from tools.xmap import common as C  # noqa: E402

COSTS = 0.15


def old_ids() -> set[str]:
    ids: set[str] = set()
    for d in ("pos1", "pos2", "why0", "eval0", "maia0", "maia1", "web0", "open1", "xp/COST-6", "xp/QUIET-1", "xp/CONCEPTS-0"):
        for p in (C.MAIN / ".work" / d).glob("*.jsonl"):
            with open(p) as f:
                for line in f:
                    if line.startswith('{"id":'):
                        ids.add(line[7:40].strip().split('"')[1])
    return ids


def missed(evs: list, n: int) -> int:
    from zugzwang.core.classification import win_prob

    def wp(e):
        return win_prob(None, 1 if e.startswith("#") and not e.startswith("#-") else -1) if str(e).startswith("#") else win_prob(round(float(e) * 100), None)
    try:
        w = [0.5] + [wp(str(e)) for e in evs]
    except (TypeError, ValueError):
        return 0
    lost = [(w[i] - w[i + 1]) if i % 2 == 0 else (w[i + 1] - w[i]) for i in range(len(w) - 1)]
    return sum(1 for a, b in zip(lost, lost[1:]) if a >= COSTS and b >= COSTS)


def extract(path: str, out: str, n: int) -> int:
    from tools.pos1.extract_lichess import keep, parse_moves
    old, t0 = old_ids(), time.time()
    proc = subprocess.Popen(["zstd", "-dc", path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1 << 20)
    h: dict = {}
    got, read, dup = [], 0, 0
    for raw in proc.stdout:
        if raw[:1] == b"[":
            line = raw.decode("utf-8", "replace").rstrip("\n")
            sp = line.find(" ")
            h[line[1:sp]] = line[sp + 2:-2]
            continue
        if not raw[:1].isdigit():
            continue
        read += 1
        line = raw.decode("utf-8", "replace").rstrip("\n")
        if "%eval" in line[:200] and "BOT" not in (h.get("WhiteTitle"), h.get("BlackTitle")):
            sans, evs, clks = parse_moves(line)
            if keep(h, sans, evs, clks) and missed(evs, len(sans)):
                gid = h.get("Site", "").rsplit("/", 1)[-1]
                if gid in old:
                    dup += 1
                else:
                    got.append({"id": gid, "month": "2026-07", "we": int(h["WhiteElo"]), "be": int(h["BlackElo"]), "tc": h["TimeControl"], "res": h.get("Result"),
                                "date": h.get("UTCDate"), "san": sans, "half": 1})
        h = {}
    got.sort(key=lambda g: hashlib.sha1(("xfix-pick:" + g["id"]).encode()).hexdigest())
    Path(out).write_text("".join(json.dumps(g) + "\n" for g in got[:n]))
    print(f"read {read:,} games, {len(got):,} with a missed chance by Lichess's evals, kept {min(n, len(got))}; {dup} already in an earlier set ({len(old):,} ids checked); "
          f"dates {min(g['date'] for g in got)} to {max(g['date'] for g in got)}; {time.time() - t0:.0f} s")
    return 0


def analyse(inp: str, out: str, n: int, workers: int) -> int:
    from tools.why0 import analyse_lichess as A
    from tools.why0.common import finish
    done = {json.loads(x)["id"] for x in open(out)} if Path(out).exists() else set()
    todo = [g for g in map(json.loads, open(inp)) if g["id"] not in done][:n]
    t0 = time.time()
    ex = ProcessPoolExecutor(workers, initializer=A._init)
    with open(out, "a") as f:
        for k, line in enumerate(ex.map(A.one, todo), 1):
            f.write(line + "\n")
            f.flush()
            if k % 20 == 0:
                print(f"{k}/{len(todo)} games, {time.time() - t0:.0f} s", flush=True)
    print(f"done: {len(todo)} games, {time.time() - t0:.0f} s, {workers} engines", flush=True)
    finish(ex)                                           # a pool holding engines hangs at a plain exit
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "extract":
        raise SystemExit(extract(a[1], a[2], int(a[3]) if len(a) > 3 else 300))
    if a[0] == "analyse":
        raise SystemExit(analyse(a[1], a[2], int(a[3]) if len(a) > 3 else 10 ** 9, int(a[4]) if len(a) > 4 else 2))
    from tools.xfix.say import fresh_items
    raise SystemExit(fresh_items(a[1], a[2]))
