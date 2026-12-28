"""CONCEPTS-0 C3/C4: the candidate reason of an item and its claim (EXPLANATIONS.md "CONCEPTS-0", N). No engine.

    .venv/bin/python tools/concepts0/reason.py his|lichess      # .work/xp/CONCEPTS-0/reasons_<corpus>.jsonl, coverage in review/scratch/concepts0/

An item (fit.py's M and G) keeps a candidate when one concept carries most of the gap the model predicts, the model explains enough of the item's own
gap, the model's sign is the concept's plain meaning, the difference is the move's own (there right after the two moves, or the moved piece is in it at the
horizon), and it persists. Otherwise the reason it is silent. RULES is the marker round's rule set: a later one may only silence more.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import detectors as D  # noqa: E402

PERSIST = 0.5       # the least share of the shared plies with the difference
#: rule set: (the predicted gap's least share of the item's gap, the concept's least share of the positive shares, its least size in win probability).
#: 0 is the plan's, fixed before any result; 1 the amendment of 2026-12-25 (chosen on his half A by counts alone, before any marker): the model's leading concept
RULESETS = {0: (0.5, 0.5, 0.02), 1: (0.0, 0.3, 0.0)}
RULES = 1

#: the concept as the thing a side has, for the claim
NOUN = {
    "passed": "a passed pawn", "passed_rank": "a passed pawn further up the board", "protected_passed": "a protected passed pawn", "isolated": "an isolated pawn",
    "doubled": "doubled pawns", "backward": "a backward pawn", "connected": "connected pawns", "islands": "extra pawn islands", "knight_mob": "safe squares for the knights",
    "bishop_mob": "safe squares for the bishops", "rook_mob": "safe squares for the rooks", "queen_mob": "safe squares for the queen",
    "bishop_scope": "open diagonals for the bishops", "rook_open": "a rook on an open file", "rook_half_open": "a rook on a half-open file", "bishop_pair": "the bishop pair",
    "bad_bishop": "a bad bishop", "rook_seventh": "a rook on the seventh rank", "developed": "developed minor pieces", "restricted": "a piece with almost no safe moves",
    "shield": "pawn cover in front of the king", "king_open_files": "open files beside the king", "king_attackers": "enemy pieces aimed at the king",
    "zone_attacked": "attacked squares around the king", "king_free": "free squares for the king", "castled": "a castled king", "king_stuck": "a king stuck in the centre",
    "space": "space", "centre": "control of the centre", "loose": "an undefended piece", "hanging": "a man attacked and not defended",
    "attacked_by_lesser": "a piece attacked by a cheaper one", "outposts": "a piece on an outpost", "holes": "weak squares", "hanging_pawns": "hanging pawns",
    "open_file_held": "control of an open file", "half_open_file_held": "a heavy piece on a half-open file", "king_diagonals": "an open diagonal to the king",
    "pawn_storm": "enemy pawns advancing on the king", "safe_checks": "safe checks", "colour_holes": "weak squares by the king on the colour of the missing bishop",
    "king_active": "an active king", "king_escort": "a king nearer the passed pawn", "chain": "pawns defended by pawns", "tension": "pawn tension (a pawn that can take)",
    "pawn_break": "a pawn break ready", "majority": "a pawn majority on a wing", "passer_blocked": "a blocked passed pawn", "rook_behind_passer": "a rook behind its passed pawn",
    "weak_pawn_hit": "a weak pawn under attack", "centre_pawns": "a pawn in the centre", "outpost_ready": "a piece one move from an outpost",
    "long_diagonal": "a bishop on an open long diagonal", "battery": "two heavy pieces lined up on a file", "rooks_connected": "connected rooks",
    "overloaded": "an overloaded defender", "pinned": "a pinned man", "entry": "safe entry squares in the enemy half",
}
FILES = {"battery", "open_file_held", "half_open_file_held", "shield", "king_open_files", "islands", "majority"}


def replay(fen: str, ucis: list[str]) -> tuple[list[chess.Board], int]:
    """The boards after ply 0..t, and the square the first-moved piece ends on (its last one if taken: -1)."""
    b = chess.Board(fen)
    out = [b.copy(stack=False)]
    at = -1
    for i, u in enumerate(ucis):
        m = chess.Move.from_uci(u)
        if i == 0:
            at = m.to_square
        elif m.from_square == at:
            at = m.to_square
        elif m.to_square == at:
            at = -1
        b.push(m)
        out.append(b.copy(stack=False))
    return out, at


def flat(items: list) -> set[int]:
    out: set[int] = set()
    for i in items:
        out |= set(i) if isinstance(i, tuple) else {i}
    return out


def net1(b: chess.Board, me: bool, n: str) -> float:
    return float(D.FUNCS[n](b, me)[0]) - float(D.FUNCS[n](b, not me)[0])


def candidate(r: dict, rules: int = RULES) -> dict:
    """{"concept", "lead", "claim", ...} or {"silent": why}."""
    explains, most, least = RULESETS.get(rules, RULESETS[1])
    g = r["g"]
    ghat = sum(g.values()) + r["g_stm"]
    if ghat <= 0 or ghat < explains * r["y"]:
        return {"silent": "the model explains little of the gap"}
    pos = sum(v for v in g.values() if v > 0)
    n = max(g, key=lambda k: g[k])
    if g[n] <= 0 or g[n] < most * pos or g[n] < least:
        return {"silent": "no concept holds most of it"}
    d = r["d"][D.NAMES.index(n)]
    sgn = -1 if n in D.HARM else 1
    if d * sgn <= 0:
        return {"silent": "the model's sign is against the plain meaning"}
    A, ma = replay(r["fen"], r["a"])
    B, mb = replay(r["fen"], r["b"])
    me = A[0].turn
    f = D.FUNCS[n]
    v0 = {s: f(A[0], s) for s in (me, not me)}
    va = {s: f(A[-1], s) for s in (me, not me)}
    vb = {s: f(B[-1], s) for s in (me, not me)}
    # how much each side and line moved from the board before, counted for the first line
    parts = {("own", "a"): va[me][0] - v0[me][0], ("opp", "a"): -(va[not me][0] - v0[not me][0]), ("own", "b"): -(vb[me][0] - v0[me][0]), ("opp", "b"): vb[not me][0] - v0[not me][0]}
    lead = max(parts, key=lambda k: parts[k] * sgn)
    if parts[lead] * sgn <= 0:
        return {"silent": "no side moved from the board before"}
    side = me if lead[0] == "own" else not me
    # the side's own difference between the two lines must be the claim's
    if (va[side][0] - vb[side][0]) * sgn * (1 if side == me else -1) <= 0:
        return {"silent": "the side named does not differ that way"}
    here, there = (va, vb) if lead[1] == "a" else (vb, va)
    other_too = (here[side][0] - v0[side][0]) * (there[side][0] - v0[side][0]) > 0
    immediate = r["d1"][D.NAMES.index(n)] * d > 0
    moved = False
    if n not in FILES:
        at, it = (ma, va[side][1]) if lead[1] == "a" else (mb, vb[side][1])
        other = flat(vb[side][1] if lead[1] == "a" else va[side][1])
        moved = at >= 0 and at in flat(it) and at not in other
    if not immediate and not moved:
        return {"silent": "not the move's own"}
    t = min(len(A), len(B)) - 1
    stays = sum(net1(A[i], me, n) * 1 - net1(B[i], me, n) != 0 and (net1(A[i], me, n) - net1(B[i], me, n)) * d > 0 for i in range(1, t + 1)) / t
    if stays < PERSIST:
        return {"silent": "it does not persist"}
    return {"concept": n, "lead": "-".join(lead), "side": "white" if side else "black", "share": round(g[n] / pos, 3), "explains": round(ghat / r["y"], 3), "g_top": g[n],
            "immediate": immediate, "moved": moved, "stays": round(stays, 2), "before": [v0[side][0], D.describe(n, v0[side][1])],
            "first": [va[side][0], D.describe(n, va[side][1])], "second": [vb[side][0], D.describe(n, vb[side][1])],
            "claim": claim(n, lead, side, A[0], r["a"][0], r["b"][0], other_too)}


def claim(n: str, lead: tuple[str, str], side: bool, b: chess.Board, a: str, z: str, other_too: bool) -> str:
    """The structured claim: which move keeps, gains, loses or allows what in its line, for which side. other_too: the other line does it as well, less."""
    sa, sb = b.san(chess.Move.from_uci(a)), b.san(chess.Move.from_uci(z))
    s, x, harm = "White" if side else "Black", NOUN[n], n in D.HARM
    first = lead[1] == "a"
    up = (lead[0] == "own") == first            # the lead side's value goes up in the lead line, had more been good
    up = up != harm
    if harm:
        verb = (f"leaves {s} with" if lead[0] == "own" else f"gives {s}") if up else f"rids {s} of"
    else:
        verb = (f"gains {s}" if lead[0] == "own" else f"allows {s}") if up else (f"costs {s}" if lead[0] == "own" else f"takes from {s}")
    one_, two = (sa, sb) if first else (sb, sa)
    what = f"takes {x} from {s}" if verb.startswith("takes") else f"{verb} {x}"
    return f"In its line {one_} {what}; {two} {'does so less' if other_too else 'does not'}."


def one(line: str) -> dict:
    r = json.loads(line)
    r["r"], r["r0"] = candidate(r), candidate(r, 0)
    return r


def band(y: float) -> str:
    return "0.05-0.10" if y < 0.10 else "0.10-0.20" if y < 0.20 else "0.20-"


def coverage(rows: list[dict], label: str) -> list[str]:
    fixed = [r for r in rows if "concept" in r["r0"]]

    def cell(rs):
        c = [r for r in rs if "concept" in r["r"]]
        p, q = sum(r["y"] for r in rs), sum(r["y"] for r in c)
        return f"{len(c)}/{len(rs)} = {len(c) / max(1, len(rs)):.3f} of the moves, {q:.2f} of {p:.2f} points lost = {q / p if p else 0:.3f}"
    out = [f"{label}: {cell(rows)}", f"  the plan's own rule (0): {len(fixed)}/{len(rows)}; {', '.join(f'{k} {v}' for k, v in Counter(r['r0']['silent'] for r in rows if 'silent' in r['r0']).most_common())}"]
    for name, key in (("phase", lambda r: r["phase"]), ("band", lambda r: band(r["y"]))):
        by = defaultdict(list)
        for r in rows:
            by[key(r)].append(r)
        out += [f"  {name} {k}: {cell(v)}" for k, v in sorted(by.items())]
    out.append("  silent: " + ", ".join(f"{k} {v}" for k, v in Counter(r["r"]["silent"] for r in rows if "silent" in r["r"]).most_common()))
    out.append("  concepts: " + ", ".join(f"{k} {v}" for k, v in Counter(r["r"]["concept"] for r in rows if "concept" in r["r"]).most_common()))
    return out


def main() -> int:
    corpus = sys.argv[1]
    t0 = time.time()
    with open(C.DATA / f"shares_{corpus}.jsonl") as f, ProcessPoolExecutor(C.WORKERS) as ex:
        rows = list(ex.map(one, f, chunksize=100))
    with open(C.DATA / f"reasons_{corpus}.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
    out = [f"CONCEPTS-0 C, candidates, {corpus}, rules {RULES} (explains, share, size at least {RULESETS.get(RULES, RULESETS[1])}; persists >= {PERSIST}); {time.time() - t0:.0f} s"]
    for s in "MG":
        for h, hn in ((0, "A"), (1, "B")):
            rs = [r for r in rows if r["set"] == s and r["half"] == h]
            if rs:
                out += coverage(rs, f"{s}, half {hn}")
    print("\n".join(out))
    (C.SCRATCH / f"coverage_{corpus}_rules{RULES}.out").write_text("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
