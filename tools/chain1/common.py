"""CHAIN-1's shared paths, columns and draws (EXPLANATIONS.md "CHAIN-1", H1, H12). No engine."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.xfix2 import common as X  # noqa: E402

C = X.C
XP = C.MAIN / ".work" / "xp"
DATA = XP / "CHAIN-1"
MARKS = DATA / "marks"
SCRATCH = ROOT / "review" / "scratch" / "chain1"
DRAWN = XP / "drawn"
LICHESS = XP / "QUIET-1" / "lichess_analysed.jsonl"
#: the games a corpus is read from; "co" (E, from round 2 on): CONCEPTS-0's 1,000 analysed games of August and September 2026, none of them QUIET-1's
#: "oct" (round 3): COST-6's 260 of October 2026
GAMES = {"li": LICHESS, "co": XP / "CONCEPTS-0" / "lichess_analysed.jsonl", "oct": XP / "COST-6" / "lichess_oct_analysed.jsonl"}
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
COLUMNS = ("lost 1-2", "lost 3-4", "missed 1-2", "missed 3-4", "later or none")


def rows(name: str) -> list[dict]:
    return [json.loads(x) for x in open(DATA / f"{name}.jsonl")]


def order(*k) -> str:
    return X.order("chain1", *k)


def material(b, side) -> int:
    return sum(VAL[p.piece_type] * (1 if p.color == side else -1) for p in b.piece_map().values())


def fall(fen: str, line: list[str], sign: int, least: int = 2) -> int | None:
    """silent-by-how-near.py's: the index in *line* from which the mover is *least* or more down (sign -1) or up (+1), for good."""
    import chess
    b = chess.Board(fen)
    me, s = b.turn, []
    m0 = material(b, me)
    for u in line:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        s.append((material(b, me) - m0) * sign)
    return next((i for i in range(len(s)) if s[i] >= least and all(t >= least for t in s[i:])), None)


def column(fen: str, played: str, after: list[str], pv: list[str]) -> str:
    a, g = fall(fen, [played, *(after or [])], -1), fall(fen, pv or [], 1)
    if a in (1, 2, 3):
        return COLUMNS[0]
    if a in (4, 5, 6, 7):
        return COLUMNS[1]
    if g in (0, 1, 2):
        return COLUMNS[2]
    return COLUMNS[3] if g in (3, 4, 5, 6) else COLUMNS[4]


def san_line(fen: str, ucis: list[str], n: int = 12) -> str:
    import chess
    b, o = chess.Board(fen), []
    for u in ucis[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        o.append((f"{b.fullmove_number}." if b.turn else f"{b.fullmove_number}..." if not o else "") + b.san(m))
        b.push(m)
    return " ".join(o)


class Engine:
    """The app's Stockfish 18, one thread, 16 MB; every search kept in this run's own files (one a shard)."""

    def __init__(self, shard: str) -> None:
        self.eng, self.kept, self.n, self.seconds = None, {}, 0, 0.0
        for p in DATA.glob("reads.*.jsonl"):
            for x in map(json.loads, open(p)):
                self.kept[x["k"] + ("|end" if "end" in x else "")] = x.get("end", x.get("test", x.get("multi")))
        self.f = open(DATA / f"reads.{shard}.jsonl", "a")

    def _go(self, board, depth, seconds, move=None, multipv=None):
        import time

        import chess.engine
        if self.eng is None:
            self.eng = chess.engine.SimpleEngine.popen_uci(["nice", "-n", "5", str(C.STOCKFISH)])
            self.eng.configure({"Threads": 1, "Hash": 16})
            with open(DATA / "pids.txt", "a") as f:
                f.write(f"{time.strftime('%F %T')} stockfish {self.eng.transport.get_pid()}\n")
        t0 = time.time()
        info = self.eng.analyse(board, chess.engine.Limit(depth=depth, time=seconds), game=object(), root_moves=[move] if move else None, multipv=multipv)
        self.n += 1
        self.seconds += time.time() - t0
        return info

    def end(self, board):
        from zugzwang.core.cost import events1 as EV1
        k = board.fen()
        if k + "|end" not in self.kept:
            s = self._go(board, EV1.END_DEPTH, EV1.END_SECONDS)["score"].relative
            v = self.kept[k + "|end"] = (s.score(), s.mate())
            self.f.write(json.dumps({"k": k, "end": v}) + "\n")
        return tuple(self.kept[k + "|end"])

    def test(self, board, move=None):
        k = f"{board.fen()}|{move.uci() if move else ''}|14"
        if k not in self.kept:
            info = self._go(board, 14, 20.0, move)
            s = info["score"].relative
            v = self.kept[k] = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
            self.f.write(json.dumps({"k": k, "test": v}) + "\n")
        return self.kept[k]

    def multi(self, board, n: int, depth: int):
        """The *n* best moves at *depth*: [{"cp", "mate", "pv"}], the side to move's view."""
        k = f"{board.fen()}|m{n}|{depth}"
        if k not in self.kept:
            out = []
            for info in self._go(board, depth, 30.0, multipv=n):
                s = info["score"].relative
                out.append({"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]})
            self.kept[k] = out
            self.f.write(json.dumps({"k": k, "multi": out}) + "\n")
            self.f.flush()
        return self.kept[k]

    def close(self) -> None:
        if self.eng is not None:
            self.eng.quit()
        self.f.close()
