"""STORY-0 B and C: the packs the blind markers read, and how far they agree with each other and with each way of picking (T4, T5, T6). No engine.

    python tools/story0/marks_moments.py packs            # B's and C's 40 games: .work/xp/STORY-0/marks/B.p1.txt ...
    python tools/story0/marks_moments.py agree            # review/scratch/story0/agree.out
    python tools/story0/marks_moments.py ways             # review/scratch/story0/ways.out
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story0 import common as S  # noqa: E402
from tools.story0 import picks as P  # noqa: E402

import chess  # noqa: E402

NEAR = 2                         # T5: at most two half-moves apart
ENDS = {"checkmate": "by checkmate", "resignation": "by resignation", "timeout": "on time", "abandonment": "as the other side abandoned the game"}
MOVE = re.compile(r"(\d+)\s*(\.\.\.|…|\.)\s*([A-Za-z][\w+#=/-]*)")


def games() -> list[dict]:
    return [json.loads(x) for x in open(S.DATA / "games.jsonl")]


def ev(cp, mate, white: bool) -> str:
    """A stored score, White's view."""
    if mate is not None:
        m = mate if white else -mate
        return f"#{m:+d}"
    return "?" if cp is None else f"{(cp if white else -cp) / 100:+.1f}"


def moves_text(g: S.Game) -> str:
    out, line = [], []
    for m in g.plies:
        b = chess.Board(m.fen_before)
        san = b.san(chess.Move.from_uci(m.played_uci))
        b.push_uci(m.played_uci)
        score = "" if b.is_game_over() else f" ({ev(m.score_after_cp, m.score_after_mate, not b.turn)})"
        n = f"{b.fullmove_number if not b.turn else b.fullmove_number - 1}{'.' if not b.turn else '...'}"
        line.append(f"{n}{san}{score}")
        if b.turn and (b.fullmove_number - 1) % 4 == 0:
            out.append("  ".join(line))
            line = []
    return "\n".join([*out, "  ".join(line)]).strip()


def how(g: S.Game) -> str:
    if g.result == "1/2-1/2":
        return f"Drawn ({g.termination})."
    return f"{'White' if g.result == '1-0' else 'Black'} won {ENDS.get(g.termination, '(' + g.termination + ')')}."


def choose() -> dict[str, list[dict]]:
    R = [r for r in games() if r["corpus"] == "his" and r["half"] == "A" and not r["error"] and r["kind"] != P.KINDS[0]]
    old = S.drawn({r["key"] for r in games()})
    R = [r for r in R if not {i for w in r["ways"].values() for i in w} & old.get(r["key"], set())]
    out, used = {}, S.mine()
    print("fresh games by kind:", dict(Counter(r["kind"] for r in R)))
    for name in "BC":
        got = []
        for k in P.KINDS[1:]:
            got += sorted((r for r in R if r["kind"] == k and r["key"] not in used), key=lambda r: S.sha(name, r["key"]))[:4]
        used |= {r["key"] for r in got}
        most = max(P.KINDS[1:], key=lambda k: sum(r["kind"] == k for r in R))
        got += sorted((r for r in R if r["kind"] == most and r["key"] not in used), key=lambda r: S.sha(name, r["key"]))[: 40 - len(got)]
        used |= {r["key"] for r in got}
        out[name] = sorted(got, key=lambda r: S.sha("order", name, r["key"]))
    return out


def packs() -> None:
    S.MARKS.mkdir(parents=True, exist_ok=True)
    byrun = {(f"friends:{x[2]}" if x[3] == "friends" else str(x[2])): x for x in S.runs()}
    for name, rows in choose().items():
        key = []
        for i, r in enumerate(rows, 1):
            g = S.his(byrun[r["key"]])
            key.append({"i": i, "pack": 1 + (i - 1) // 20, "sans": {}, **{k: r[k] for k in ("key", "kind", "ways", "loss", "dead", "n", "headline")}})
            with open(S.MARKS / f"{name}.p{key[-1]['pack']}.txt", "a" if i % 20 != 1 else "w") as f:
                f.write(f"### GAME {i}\nResult: {g.result}. {how(g)}\n{moves_text(g)}\n\n")
        (S.MARKS / f"{name}.key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
        (S.SCRATCH / f"{name}.set.txt").write_text("".join(f"{k['i']}\t{k['key']}\t{k['kind']}\n" for k in key))
        S.draw([(k["key"], p) for k in key for p in sorted({i for w in k["ways"].values() for i in w} or {0})])
        print(name, len(key), dict(Counter(k["kind"] for k in key)))


def ply_of(m: re.Match) -> int:
    return 2 * (int(m[1]) - 1) + (m[2] != ".")


def answers(name: str) -> dict[int, dict[int, list[int]]]:
    """game -> marker -> the plies named, most decisive first; [] is "no single moment"."""
    out: dict = defaultdict(dict)
    for p in sorted(S.MARKS.glob(f"{name}.m?.p?.txt")):
        who = int(p.name.split(".")[1][1:])
        for line in p.read_text().splitlines():
            m = re.match(r"\s*(?:GAME\s*)?(\d+)\s*[:|]\s*(.*)", line)
            if m:
                out[int(m[1])][who] = [ply_of(x) for x in MOVE.finditer(m[2].split("|")[0])][:3]
    return out


def same(a: list[int], b: list[int], near: int = NEAR) -> bool:
    return bool(a) == bool(b) and (not a or abs(a[0] - b[0]) <= near)


def matched(a: list[int], b: list[int], near: int = NEAR) -> int:
    left, n = sorted(b), 0
    for x in sorted(a):
        c = next((y for y in left if abs(x - y) <= near), None)
        if c is not None:
            left.remove(c)
            n += 1
    return n


def f1(a: list[int], b: list[int]) -> float:
    return 1.0 if not a and not b else 2 * matched(a, b) / (len(a) + len(b))


def majority(m: dict[int, list[int]]) -> list[int] | None:
    """The first moment at least two markers name (within NEAR), as a one-item list; [] where two say none; None on a three-way split."""
    v = list(m.values())
    for a, b in combinations(v, 2):
        if same(a, b):
            if not a:
                return []
            firsts = [x[0] for x in v if x and abs(x[0] - a[0]) <= NEAR]
            return [Counter(firsts).most_common(1)[0][0]]
    return None


def chance(k: dict) -> float:
    """Two of three markers agreeing by drawing a first move from the game's non-decided moves of 0.05 or more."""
    c = [int(i) for i in k["loss"] if int(i) not in k["dead"]]
    if not c:
        return 0.0
    hit = tot = 0
    for a in c:
        for b in c:
            for d in c:
                tot += 1
                hit += abs(a - b) <= NEAR or abs(a - d) <= NEAR or abs(b - d) <= NEAR
    return hit / tot


def agree(name: str = "B") -> dict:
    key = json.loads((S.MARKS / f"{name}.key.json").read_text())
    A = answers(name)
    miss = [k["i"] for k in key if len(A.get(k["i"], {})) != 3]
    L = [f"STORY-0 {name}: {len(key)} of his games of half A, three blind markers each" + (f"; answers missing on {miss}" if miss else "")]
    by: dict = defaultdict(Counter)
    ch = []
    for k in key:
        m = A[k["i"]]
        c = by[k["kind"]]
        named = [a for a in m.values() if a]
        c["games"] += 1
        c["none by two or more"] += len(named) < 2
        if len(named) >= 2:
            c["has"] += 1
            pr = list(combinations(named, 2))
            c["agree"] += any(same(a, b) for a, b in pr)
            c["exact"] += any(a[0] == b[0] for a, b in pr)
            c["all3"] += len(named) == 3 and all(same(a, b) for a, b in pr)
            c["set"] += any(len(a) == len(b) == matched(a, b) for a, b in pr)
            ch.append(chance(k))
        for a, b in combinations(m.values(), 2):
            c["pairs"] += 1
            c["pairs same"] += same(a, b)
    T = sum(by.values(), Counter())
    L += [f"two of three name the same first moment (within one move), of the games where two or more name one: {S.rate(T['agree'], T['has'])}   (stop rule 1: 0.70)",
          f"  the same move exactly: {S.rate(T['exact'], T['has'])}; all three the same: {S.rate(T['all3'], T['has'])}; the same set by two: {S.rate(T['set'], T['has'])}",
          f"  what chance gives: {sum(ch) / max(1, len(ch)):.2f}",
          f"  every pair of markers, 'none' an answer: {S.rate(T['pairs same'], T['pairs'])}", "",
          f"{'kind':<26}{'games':>6}{'two name one':>14}{'agree':>7}{'exact':>7}{'all 3':>7}{'set':>5}"]
    for kd in P.KINDS:
        if kd in by:
            c = by[kd]
            L.append(f"{kd:<26}{c['games']:>6}{c['has']:>14}{c['agree']:>7}{c['exact']:>7}{c['all3']:>7}{c['set']:>5}")
    L += ["", "each game: the markers' moves (half-move numbers from 0), most decisive first"]
    L += [f"{k['i']:>3} {k['key']} {k['kind']:<26} " + " | ".join(",".join(map(str, A[k['i']].get(w, ['-']))) or "none" for w in (1, 2, 3)) for k in key]
    (S.SCRATCH / f"agree.{name}.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return by


def ways() -> None:
    L = []
    for name, note in (("C", "the choice"), ("B", "beside, decides nothing")):
        key = json.loads((S.MARKS / f"{name}.key.json").read_text())
        A = answers(name)
        L += [f"STORY-0 C, {name}'s 40 games ({note}): each way against the markers", f"{'way':<4}{'first is the majority one':>34}{'mean F1 of sets':>18}"]
        rows = [(k, majority(A[k["i"]])) for k in key]
        rows = [(k, m) for k, m in rows if m is not None]
        kinds: dict = defaultdict(Counter)
        for w in "123":
            ok = 0
            fs = []
            wrong = []
            for k, m in rows:
                p = k["ways"][w]
                hit = same(p, m)
                ok += hit
                kinds[k["kind"]][w] += hit
                kinds[k["kind"]]["n"] += w == "1"
                fs += [f1(p, a) for a in A[k["i"]].values()]
                if not hit:
                    wrong.append(f"{k['i']} ({k['kind']}: {','.join(map(str, p)) or 'none'} for {m[0] if m else 'none'})")
            L += [f"{w:<4}{S.rate(ok, len(rows)):>34}{sum(fs) / len(fs):>18.3f}", "     wrong: " + "; ".join(wrong)]
        human = [f1(a, b) for k in key for a, b in combinations(A[k["i"]].values(), 2)]
        L += [f"the markers against each other: mean F1 {sum(human) / len(human):.3f}; no majority on {len(key) - len(rows)}", f"{'kind':<26}{'games':>6}{'way 1':>7}{'way 2':>7}{'way 3':>7}"]
        L += [f"{k:<26}{kinds[k]['n']:>6}{kinds[k]['1']:>7}{kinds[k]['2']:>7}{kinds[k]['3']:>7}" for k in P.KINDS if k in kinds]
        L.append("")
    (S.SCRATCH / "ways.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"packs": packs, "agree": lambda: (agree("B"), agree("C")), "ways": ways}[sys.argv[1]]()
