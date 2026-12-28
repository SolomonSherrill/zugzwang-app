"""SHIP-2 C: every text of the cost (M, L, M5) beside today's card on his bad moves, as the app makes them (`cost.item`), with the reads made once and kept.

    python tools/ship2/cost.py run STUDY OUT --shard K/N [--half B] [--games N]   # today's card from the study's rows; .work/xp/SHIP-2/OUT.K.jsonl
    python tools/ship2/cost.py pairs OUT                                          # the pairs that name the same capture: review/scratch/ship2/pairs.OUT.out

Engine: the app's Stockfish 18, one thread, 16 MB, one process a shard (two at most); reads COST-2, COST-5 and COST-6 made are taken from their files.
SHIP2_TREE=<path> runs another tree's rules (main's, for "before").
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TREE = os.environ.get("SHIP2_TREE") or HERE
sys.path.insert(0, HERE)
sys.path.insert(0, TREE)
if TREE != HERE:
    import zugzwang
    assert zugzwang.__file__.startswith(TREE), zugzwang.__file__

from tools.ship2 import common as S2  # noqa: E402

XP = S2.C.MAIN / ".work" / "xp"
OWN = "reads.{}.jsonl"
#: the line's own first words, the move it is under
CO_NAME = re.compile(r"\d+\.(?:\.\.)? \S+")
_end: dict = {}
_test: dict = {}
spent = Counter()


def load() -> dict:
    """The reads already made: line -> its end read (COST-2's items), position -> depth-18 read, position and move -> depth-14 search."""
    lines = {}
    for p in (S2.C.MAIN / ".work" / "cost2" / "items2.jsonl", XP / "COST-6" / "cells.said.jsonl", XP / "COST-6" / "cells.near.jsonl", XP / "COST-6" / "cells.near.r2.jsonl"):
        for x in map(json.loads, open(p)):
            for lj in (x.get("lines") or (x.get("it") or {}).get("lines") or {}).values():
                if lj.get("sc_how"):
                    lines[(lj["root"], " ".join(lj["ucis"]), lj["x"])] = (lj.get("sc"), lj["sc_how"])
    for x in map(json.loads, open(XP / "COST-6" / "cells.reads.jsonl")):
        k, d = x["k"].rsplit("|", 1)
        if d == "18":
            _end[k] = tuple(x["v"])
    for p in (XP / "COST-5" / "search_cache.jsonl", XP / "COST-6" / "search_cache.jsonl"):
        for x in map(json.loads, open(p)):
            _test[x["k"]] = x["v"]
    for p in S2.DATA.glob("reads.*.jsonl"):
        for x in map(json.loads, open(p)):
            if "end" in x:
                _end[x["k"]] = tuple(x["end"])
            else:
                _test[x["k"]] = x["test"]
    return lines


class Engine:
    def __init__(self, shard: str) -> None:
        self.eng, self.f = None, open(S2.DATA / OWN.format(shard), "a")

    def go(self, board, depth, seconds, move=None):
        import chess.engine
        if self.eng is None:
            self.eng = chess.engine.SimpleEngine.popen_uci(["nice", "-n", "5", str(S2.C.STOCKFISH)])
            self.eng.configure({"Threads": 1, "Hash": 16})
            with open(S2.DATA / "pids.txt", "a") as f:
                f.write(f"{time.strftime('%F %T')} cost.py stockfish {self.eng.transport.get_pid()}\n")
        t0 = time.time()
        info = self.eng.analyse(board, chess.engine.Limit(depth=depth, time=seconds), game=object(), root_moves=[move] if move else None)
        spent["searches"] += 1
        spent["seconds"] += time.time() - t0
        return info

    def end(self, board):
        from zugzwang.core.cost import events1 as EV1
        k = board.fen()
        if k not in _end:
            s = self.go(board, EV1.END_DEPTH, EV1.END_SECONDS)["score"].relative
            _end[k] = (s.score(), s.mate())
            self.f.write(json.dumps({"k": k, "end": _end[k]}) + "\n")
        return _end[k]

    def test(self, board, move=None):
        k = f"{board.fen()}|{move.uci() if move else ''}|14"
        if k not in _test:
            info = self.go(board, 14, 20.0, move)
            s = info["score"].relative
            _test[k] = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
            self.f.write(json.dumps({"k": k, "test": _test[k]}) + "\n")
        return _test[k]

    def close(self) -> None:
        if self.eng is not None:
            self.eng.quit()
        self.f.close()


def main_run(study: str, out: str, shard: str, half: str | None, games: int) -> None:
    from tools.cost6 import common as C6
    from tools.why0 import common as W
    from zugzwang.core.cost import item as IT
    IT.SETS = frozenset({"M", "L", "M5"})
    C6.check_copy()
    k, n = map(int, shard.split("/"))
    cards = {(r["key"], r["ply"]): r for r in S2.rows(study) if r["corpus"] == "his"}
    kept = load()
    eng = Engine(f"{out}.{k}")
    runs = sorted((r for r in W.owner_runs(S2.C.COPY)), key=lambda r: S2.order("cost", str(r[2]), 0))
    todo = Counter()
    done = 0
    with open(S2.DATA / f"{out}.{k}.jsonl", "w") as f:
        for i, row in enumerate(runs):
            if games and i >= games:
                break
            if i % n != k:
                continue
            g = W.owner_game(row, S2.C.COPY)
            if g.player not in ("white", "black"):
                continue
            by_ply = {m.ply: m for m in g.plies}
            for m in g.plies:
                if m.classification not in IT.BAD:
                    continue
                c = cards.get((str(g.key), m.ply))
                if c is None or half and c["half"] != half:
                    todo["not in the study"] += 1
                    continue
                it = IT.read_item(by_ply, m.ply, g.final_lines, g.player, c["card"], c["source"])
                if it is None:
                    continue
                for lj in it["lines"].values():
                    if (q := (lj["root"], " ".join(lj["ucis"]), lj["x"])) in kept and lj.get("sc_how") is None:
                        lj["sc"], lj["sc_how"] = kept[q]
                before = spent["seconds"]
                s = IT.say(IT.fill(it, eng.end, None, eng.test))
                f.write(json.dumps({"key": str(g.key), "ply": m.ply, "half": c["half"], "label": m.classification, "phase": it["phase"], "sets": it["sets"], "loss": c["loss"],
                                    "fen": m.fen_before, "uci": m.played_uci, "reply": (it["lines"].get("punish") or {}).get("ucis", [None, None])[1:2],
                                    "best": (it["lines"].get("missed") or {}).get("ucis", [None])[:1], "after": c["after"], "pv": c["pv"], "sb": c["sb"], "sa": c["sa"],
                                    "today": c["card"], "source": c["source"], "form": c["form"], "seconds": round(spent["seconds"] - before, 3),
                                    **{q: s.get(q) for q in ("sentence", "line", "instead", "marks", "m5")}}, ensure_ascii=False) + "\n")
                done += 1
    eng.close()
    print(f"cost {out} shard {shard}: {done} moves; {dict(todo)}; searches {spent['searches']}, {spent['seconds']:.0f} s of engine")


def out_rows(out: str) -> list[dict]:
    return [json.loads(x) for p in sorted(S2.DATA.glob(f"{out}.[0-9].jsonl")) for x in open(p)]


def shown(r: dict) -> tuple[str, str | None]:
    """What Review shows: the card's sentence and the line under it."""
    s = r["sentence"]
    card = s if s and (r["instead"] or not r["today"]) else f"{r['today']} {s}" if s else r["today"]
    return card or "", r["line"]


def twice(r: dict) -> str | None:
    """The reply or the missed move said twice, by today's card and the cost, or by the card and the line: which."""
    import chess
    from zugzwang.core.cost import item as IT
    parts = [x for x in ((None if r["instead"] else r["today"]), r["sentence"], r["line"]) if x]
    b0 = chess.Board(r["fen"])
    b1 = b0.copy()
    b1.push_uci(r["uci"])
    for lab, b, u in (("reply", b1, r["reply"]), ("missed move", b0, r["best"])):
        if u and u[0]:
            m = chess.Move.from_uci(u[0])
            fell = b.piece_type_at(m.to_square)
            if sum(IT._names(p, b, m) for p in parts) > 1:
                return lab
            if lab == "reply" and len(parts) > 1 and any(IT.same_loss(parts[0], p, b, m, chess.piece_name(fell) if fell else None) for p in parts[1:]):
                return "the same piece"
    moves = [set(re.findall(r"\d+\.(?:\.\.)? ?[^\s(),:;]*[a-h1-8O][^\s(),:;.]*", p.replace(". ", "."))) for p in parts]
    own = CO_NAME.match(r["line"] or "")
    if len(moves) > 1 and any((a & b) - {own and own[0].replace(". ", ".")} for i, a in enumerate(moves) for b in moves[i + 1:]):
        return "a move printed twice"
    if r["line"] and "lets them" in r["line"] and any(" would have " not in p for p in parts[:-1]):
        return "the loss, counted a move later"
    return None


def pairs(out: str) -> None:
    R = out_rows(out)
    L = [f"SHIP-2 C2, {out}: {len(R)} of his bad moves with a set of the cost"]
    both = [r for r in R if r["today"] and (r["sentence"] or r["line"])]
    L.append(f"today's card and a text of the cost: {len(both)}; the cost alone: {sum(1 for r in R if not r['today'] and (r['sentence'] or r['line']))}; in the card's place: {sum(bool(r['instead']) for r in R)}")
    c = Counter(t for r in both if (t := twice(r)))
    L.append(f"pairs that name the same move or loss twice: {sum(c.values())}, {dict(c)}")
    for r in sorted((r for r in both if twice(r)), key=lambda r: S2.order("pairs", r["key"], r["ply"]))[:12]:
        L.append(f"  {r['key']} {r['ply']}: " + " || ".join(str(x) for x in shown(r) if x))
    (S2.SCRATCH / f"pairs.{out}.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


def pack(out: str, n: int = 40) -> None:
    """C's read: *n* moves whose card holds today's sentence and a text of the cost, a quarter of them where the cost took the card's place, drawn by seed."""
    import chess

    def san_line(fen, ucis):
        b, o = chess.Board(fen), []
        for u in ucis:
            m = chess.Move.from_uci(u)
            if m not in b.legal_moves:
                break
            o.append((f"{b.fullmove_number}." if b.turn else f"{b.fullmove_number}..." if not o else "") + b.san(m))
            b.push(m)
        return " ".join(o)
    R = sorted(out_rows(out), key=lambda r: S2.order("pairs40", r["key"], r["ply"]))
    beside = [r for r in R if r["today"] and (r["sentence"] or r["line"]) and not (r["instead"] and not r["line"])]
    place = [r for r in R if r["today"] and r["instead"] and not r["line"]]
    pick = beside[:n - n // 4] + place[:n // 4]
    L, keys = [], []
    for i, r in enumerate(pick, 1):
        b = chess.Board(r["fen"])
        san = b.san(chess.Move.from_uci(r["uci"]))
        after = b.copy()
        after.push_uci(r["uci"])
        L += [f"## {i}", f"position: {r['fen']}", f"played: {san} ({r['label']})", f"the line after it: {san_line(after.fen(), r['after'][:14])}",
              f"the best line instead: {san_line(r['fen'], r['pv'][:12])}", "the card shows:"]
        L += [f"  - {x}" for x in shown(r) if x]
        if r["instead"]:
            L.append(f"  (left out, the first sentence taking its place: {r['today']})")
        L.append("")
        keys.append(f"{i}\t{r['key']}\t{r['ply']}")
    (S2.DATA / "marks" / "pairs40.txt").write_text("\n".join(L))
    (S2.SCRATCH / "pairs40.set.txt").write_text("\n".join(keys) + "\n")
    print(len(pick), len(beside), len(place))


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d  # noqa: E731
    if a[0] == "run":
        main_run(a[1], a[2], opt("--shard", "0/1"), opt("--half"), int(opt("--games", 0)))
    elif a[0] == "pack":
        pack(a[1])
    else:
        pairs(a[1])
