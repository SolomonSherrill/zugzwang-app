"""CHAIN-1 H13: off means off. The card and the cost's texts of every one of his bad moves in 300 games, made by main's tree and by this one, word for word.

    python tools/chain1/parity.py dump ROOT OUT.jsonl [--games 300]     # ROOT: the tree whose code runs; the app's own path (features/cost.py), with Stockfish
    python tools/chain1/parity.py compare A.jsonl B.jsonl               # review/scratch/chain1/parity.out
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]


def dump(root: str, out: str, n: int) -> None:
    sys.path[:0] = [root, os.path.join(root, "sidecar")]
    import chess.engine
    from features.cost import CostMixin, CostRunner

    from tools.xfix2.common import C
    from tools.why0 import common as W
    from zugzwang import config
    from zugzwang.core.card import build_card
    from zugzwang.core.compose import explain_ply_full
    from zugzwang.core.cost import item as IT
    from zugzwang.core.explain import stored_ply_row
    assert Path(config.__file__).resolve().is_relative_to(Path(root).resolve()), config.__file__
    done, got = threading.Event(), {}

    def start():
        e = chess.engine.SimpleEngine.popen_uci(["nice", "-n", "5", str(C.STOCKFISH)], timeout=60)
        with open(HERE.parents[1] / ".work" / "xp" / "SHIP-3" / "pids.txt", "a") as f:
            f.write(f"{time.strftime('%F %T')} parity.py {e.transport.get_pid()}\n")
        return e

    def emit(_, data):
        got[data["key"]] = data
        done.set()
    host = CostMixin()
    host._cost = CostRunner(engine_starter=start, emit=emit)
    runs = {str(r[2]): r for r in W.owner_runs(C.COPY)}
    keys = sorted(runs, key=lambda k: hashlib.sha1(f"chain1-parity:{k}".encode()).hexdigest())[:n]
    with open(out, "w") as f:
        for key in keys:
            g = W.owner_game(runs[key], C.COPY)
            by = {m.ply: m for m in g.plies}
            rows = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": None} for m in g.plies}
            for ply in sorted(by):
                if chess.Board(by[ply].fen_before).turn != (g.player == "white"):
                    continue
                card = build_card(rows, ply, g.player, explain_ply_full(rows, ply, g.player, final_lines=g.final_lines), depth=14, final_lines=g.final_lines) or {}
                texts = None
                if by[ply].classification in IT.BAD:
                    item = IT.read_item(by, ply, g.final_lines, g.player, card.get("sentence"), card.get("source"))
                    chain = []
                    if hasattr(config, "CHAIN"):
                        from zugzwang.core.chain import app as CH
                        chain = [CH.read(by, ply, g.final_lines, g.player, card.get("sentence"))]
                    k = f"{key}:{ply}"
                    done.clear()
                    texts = host._cost_answer(k, ("p", k), item, *chain)
                    if texts.get("pending"):
                        assert done.wait(300), k
                        texts = got.pop(k)
                f.write(json.dumps({"key": key, "ply": ply, "card": {q: card.get(q) for q in ("sentence", "source", "marks")}, "cost": texts}, sort_keys=True) + "\n")
    host._cost.shutdown()
    print(f"parity dump {root}, {time.strftime('%F %T')}: {len(keys)} games")


def compare(a: str, b: str) -> int:
    A, B = ([json.loads(x) for x in open(p)] for p in (a, b))
    k = lambda r: (r["key"], r["ply"])                                                          # noqa: E731
    assert [k(r) for r in A] == [k(r) for r in B] and A
    diff = [(x, y) for x, y in zip(A, B) if x != y]
    said = sum(bool(r["card"]["sentence"]) for r in B)
    cost = sum(bool(r["cost"] and (r["cost"].get("sentence") or r["cost"].get("line"))) for r in B)
    L = [f"CHAIN-1 parity, {time.strftime('%F %T')}: main's tree against this one with the switch off: {len({r['key'] for r in B})} of his games, {len(B)} of his moves; "
         f"{said} with a card, {cost} with a text of the cost; not word for word the same (sentence, line, marks): {len(diff)}"]
    L += [f"  {k(x)}: {x} -> {y}" for x, y in diff[:20]]
    L.append("the games: " + " ".join(sorted({r["key"] for r in B})))
    (HERE / "review" / "scratch" / "chain1" / "parity.out").write_text("\n".join(L) + "\n")
    print("\n".join(L[:-1]))
    return int(bool(diff))


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit(dump(a[1], a[2], int(a[a.index("--games") + 1]) if "--games" in a else 300) if a[0] == "dump" else compare(a[1], a[2]))
