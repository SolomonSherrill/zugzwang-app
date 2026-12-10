"""WHY-NOW-2 B: the core's sentence replayed on WHY-NOW round 2's items (.work/whynow/items_r2.jsonl, their stored fresh searches; no
engine): with rules.FIXES off it must give round 2's sentences exactly; with it on, the fixed sentences (half A only with --fixed).

    python tools/whynow2/replay_r2.py                # FIXES off: every item, the mismatches counted
    python tools/whynow2/replay_r2.py --fixed A      # FIXES on: half A's changed sentences, round 2's beside
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402

from tools.whynow2 import common as C  # noqa: E402
from zugzwang.core.cost import events1 as EV1  # noqa: E402
from zugzwang.core.why_now import rules  # noqa: E402
from zugzwang.core.why_now import sentence as SE  # noqa: E402
from zugzwang.core.why_now import verdict as V  # noqa: E402

R2 = Path.home() / "zugzwang" / ".work" / "whynow" / "items_r2.jsonl"


def replay(it: dict) -> dict | None:
    if it.get("verdict") not in ("illegal", "fails", "less") or it.get("silent") in ("recapture", "exchange"):
        return None
    b0 = chess.Board(it["prev_fen"])
    u = chess.Move.from_uci(it["prev_uci"])
    p_now = chess.Board(it["fen"])
    m = chess.Move.from_uci(it["uci"])
    line = EV1.make_line(it["fen"], it["line"], p_now.turn)
    t = it["tactic"]
    mate_n = None
    if t["kind"] == "mate":
        mm = it["now"]["m"]["mate"]
        mate_n = mm if mm is not None and mm > 0 else None
    return SE.say(b0, u, p_now, m, t, line, it.get("gain"), past=it["kind"] == "C", mate_n=mate_n, pb=V.null_board(it["prev_fen"]))


def main() -> int:
    items = [json.loads(s) for s in open(R2)]
    if len(sys.argv) > 2 and sys.argv[1] == "--fixed":
        rules.FIXES = True
        want = 0 if sys.argv[2] == "A" else 1
        n = Counter()
        for it in items:
            if it["half"] != want:
                continue
            r = replay(it)
            if r is None:
                continue
            old = it.get("sentence")
            new = r.get("sentence")
            n[("said" if old else "silent") + " -> " + ("said" if new else r.get("silent"))] += 1
            if new and old and new != old:
                n["changed (of said -> said)"] += 1
            if new and new != old:
                print(f"{it['key']}\t{it['ply']}\t{it['kind']}\t{r['named']}\t{r['change']['kind']}\n  r2:  {old}\n  now: {new}\n  marks: {r['marks']}")
            elif old and not new:
                print(f"{it['key']}\t{it['ply']}\t{it['kind']}\tSILENCED {r.get('silent')}\n  r2:  {old}")
        print(dict(n))
        return 0
    rules.FIXES = False
    n = Counter()
    for it in items:
        r = replay(it)
        if r is None:
            continue
        old = it.get("sentence")
        new = r.get("sentence")
        n["same" if old == new else "different"] += 1
        if old != new:
            print(it["key"], it["ply"], it.get("silent"), r.get("silent"), "|", old, "|", new)
    print(dict(n))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
