"""STORY-0 B and C: the kinds of game (T3) and the three ways to pick what decided it (T6), over game_report.py's own measures. No engine.

    python tools/story0/picks.py          # every game of both corpora: .work/xp/STORY-0/games.jsonl and review/scratch/story0/kinds.out
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story0 import common as S  # noqa: E402

import chess  # noqa: E402

from zugzwang.core import game_report as R  # noqa: E402

LEVEL, AHEAD, LEAST, CAP = 0.40, 0.60, 0.10, 3
KINDS = ("analysis incomplete", "under 20 moves", "drawn", "ended off the board", "a comeback", "the lead changed hands", "never close", "level until late",
         "one mistake decided it", "a slow slide", "several mistakes")


class View:
    """One game through the report's measures."""

    def __init__(self, g: S.Game) -> None:
        self.g = g
        self.p = R._plies(g.plies)
        self.n = n = len(self.p)
        self.complete = n > 0 and n >= g.game_plies and all(p.ply == i for i, p in enumerate(self.p))
        self.final = None
        if self.complete:
            self.final = chess.Board(self.p[-1].fen)
            self.final.push_uci(self.p[-1].played)
        self.sw = R.swings(self.p, self.final)
        self.est = R.white_estimates(self.p, self.final)
        self.v = R.verdicts(self.est)
        self.winner = {"1-0": "white", "0-1": "black"}.get(g.result)
        self.loser = {"white": "black", "black": "white"}.get(self.winner)
        pnr = R.point_of_no_return(self.v)
        self.pnr = pnr[0] if pnr and pnr[1] == self.winner else None

    def low(self, side, j):
        e = self.est[j]
        return None if not e else min(e) if side == "white" else 1 - max(e)

    def high(self, side, j):
        e = self.est[j]
        return None if not e else max(e) if side == "white" else 1 - min(e)

    def mover(self, i):
        return "white" if " w " in self.p[i].fen else "black"

    def number(self, j):
        return int((self.p[j].fen if j < self.n else self.final.fen()).split()[-1])

    def dead(self, i) -> bool:
        """T2: a move in a decided game."""
        s = self.mover(i)
        a, b = self.high(s, i), self.low(s, i + 1)
        return a is not None and a <= 1 - R.DECIDED or b is not None and b >= R.DECIDED

    def loss(self, i) -> float:
        p = self.p[i]
        return 0.0 if self.sw[i] is None or p.best and p.played == p.best else max(0.0, self.sw[i])

    def balance(self) -> int | None:
        """The last position in balance for the loser before the point of no return."""
        end = self.pnr if self.pnr is not None else self.n
        return next((j for j in range(end - 1, -1, -1) if (x := self.low(self.loser, j)) is not None and x >= LEVEL), None)


def fewest(v: View) -> list[int]:
    """Way 3."""
    off = v.loser and (x := v.low(v.loser, v.n)) is not None and x >= LEVEL
    if v.loser and not off:
        side, a, end, goal = v.loser, v.balance() or 0, v.pnr if v.pnr is not None else v.n, LEVEL
    else:
        ends = [(s[1], w) for w in ("white", "black") if (s := R._last_stretch(v.v, w)) and (not v.loser or w == v.loser)]
        if not ends:
            return []
        a, side = max(ends)
        end = next((j for j in range(a + 1, v.n + 1) if (x := v.high(side, j)) is not None and x <= AHEAD), None)
        if end is None:
            return []
        goal = R.DECIDED
    need = goal - (v.high(side, end) or 0.0)
    got: list[int] = []
    for i in sorted((i for i in range(a, min(end, v.n)) if v.mover(i) == side and v.loss(i) >= LEAST and not v.dead(i)), key=lambda i: -v.loss(i))[:CAP]:
        got.append(i)
        need -= v.loss(i)
        if need <= 0:
            break
    return got


def largest(v: View) -> list[int]:
    """Way 2."""
    c = sorted((i for i in range(v.n) if v.loss(i) >= LEAST and not v.dead(i)), key=lambda i: -v.loss(i))
    each = [next((i for i in c if v.mover(i) == s), None) for s in ("white", "black")]
    keep = [i for i in each if i is not None]
    for i in c:
        if len(keep) < CAP and i not in keep:
            keep.append(i)
    return sorted(keep, key=lambda i: -v.loss(i))


def today(v: View, report: dict) -> list[int]:
    """Way 1: the headline's named move first, then the shown moments, largest first."""
    case = (report["headlineCases"] or {}).get("s2") or ""
    fort = {f["kind"]: f for f in report["fortune"]}
    d, sl = report["decided"] or {}, report["slide"] or {}
    first = (d.get("byPly") if case.startswith("deciding move") else fort.get("lead_lost", {}).get("byPly") if case == "lead lost"
             else sl.get("stepPly") if case == "slide" else fort.get("saved", {}).get("byPly") if case == "comeback" else None)
    cards = sorted((c for c in report["moments"]["shown"]), key=lambda c: -c["swing"])
    out = [first] if first is not None else []
    return (out + [c["ply"] for c in cards if c["ply"] != first])[:CAP]


def kind(v: View) -> str:
    g = v.g
    if not v.complete or any(not v.est[j] for j in range(21, v.n + 1)):
        return KINDS[0]
    if v.number(v.n - 1) < 20:
        return KINDS[1]
    if v.loser is None:
        return KINDS[2]
    if g.termination != "checkmate" and (v.low(v.loser, v.n) or 0) >= LEVEL:
        return KINDS[3]
    if v.loser in v.v:
        return KINDS[4]
    if any((v.low(v.loser, j) or 0) >= AHEAD for j in range(v.n + 1)):
        return KINDS[5]
    if v.pnr is not None and v.number(v.pnr) <= 12:
        return KINDS[6]
    a = v.balance()
    if a is not None and v.number(a) >= 25 and a >= 0.75 * v.n:
        return KINDS[7]
    w = fewest(v)
    if len(w) == 1 and v.loss(w[0]) >= R.SWING:
        return KINDS[8]
    end = v.pnr if v.pnr is not None else v.n
    if not any(v.loss(i) >= R.SWING for i in range(a or 0, end) if v.mover(i) == v.loser):
        return KINDS[9]
    return KINDS[10]


def report_of(g: S.Game) -> dict:
    return R.build_report(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination, player_color=g.you, depth=g.depth, clocks=g.clocks or None,
                          time_control=g.tc, final_lines=g.final_lines)


def read(g: S.Game) -> dict:
    v = View(g)
    error = None
    try:
        rep = report_of(g)
    except KeyError as e:                       # today's report fails on this game (the app's own fault; counted, the game left out of every draw)
        rep, error = {"headlineCases": {}, "fortune": [], "decided": None, "slide": None, "moments": {"shown": []}, "headline": []}, f"KeyError {e}"
    return {"error": error, "corpus": g.corpus, "key": g.key, "half": g.half, "you": g.you, "result": g.result, "termination": g.termination, "played_at": g.played_at, "kind": kind(v),
            "n": v.n, "ways": {"1": today(v, rep), "2": largest(v), "3": fewest(v)}, "loss": {str(i): round(v.loss(i), 4) for i in range(v.n) if v.loss(i) >= 0.05},
            "dead": [i for i in range(v.n) if v.dead(i)], "pnr": v.pnr, "balance": v.balance() if v.loser else None,
            "headline": rep["headline"], "cases": rep["headlineCases"]}


def _his(row):
    g = S.his(row)
    return None if g is None or not g.plies else read(g)


def main() -> int:
    S.DATA.mkdir(parents=True, exist_ok=True)
    S.SCRATCH.mkdir(parents=True, exist_ok=True)
    S.check_copy()
    with ProcessPoolExecutor(5) as ex:
        out = [r for r in ex.map(_his, S.runs(), chunksize=16) if r]
        nhis = len(out)
        out += [r for r in ex.map(read, S.lichess(), chunksize=4)]
    with open(S.DATA / "games.jsonl", "w") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    c = Counter((r["corpus"], r["half"], r["kind"]) for r in out)
    L = [f"STORY-0 B1: the kinds of game (T3), {nhis} of his games and {len(out) - nhis} from Lichess", "",
         f"{'kind':<26}{'his A':>8}{'his B':>8}{'his %':>8}{'Li A':>8}{'Li B':>8}{'Li %':>8}   no way-3 move (his)"]
    for k in KINDS:
        a = [c[x, h, k] for x in ("his", "lichess") for h in "AB"]
        none = sum(1 for r in out if r["corpus"] == "his" and r["kind"] == k and not r["ways"]["3"])
        L.append(f"{k:<26}{a[0]:>8}{a[1]:>8}{100 * (a[0] + a[1]) / nhis:>7.1f}%{a[2]:>8}{a[3]:>8}{100 * (a[2] + a[3]) / (len(out) - nhis):>7.1f}%   {none}")
    bad = [r for r in out if r["error"]]
    L.append(f"today's report fails (game_report.build_report raises) on {len(bad)} games: " + "; ".join(f"{r['corpus']} {r['key']} half {r['half']}: {r['error']}" for r in bad))
    for w in "123":
        L.append(f"way {w}: his games with a move {sum(bool(r['ways'][w]) for r in out[:nhis])}; a first move in a decided game (T2) {sum(1 for r in out[:nhis] if r['ways'][w] and r['ways'][w][0] in r['dead'])}")
    (S.SCRATCH / "kinds.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
