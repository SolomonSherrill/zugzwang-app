"""QUIET-1 E: his read of ten, half B, set aside before round 1 (EXPLANATIONS.md "QUIET-1", Q3, Q10). No engine.

    python tools/quiet1/read.py set       # review/scratch/quiet1/read.set.txt
    python tools/quiet1/read.py text      # the blocks for the report, under the rules as they stand
"""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.quiet1 import common as Q  # noqa: E402
from tools.quiet1 import marks as M  # noqa: E402
from tools.quiet1 import verdict as V  # noqa: E402

N = 10
PATH = Q.SCRATCH / "read.set.txt"


def pick() -> list[dict]:
    """Families in turn, each time the phase used least so far, then the read's hash order; one per game."""
    pool = [(V.verdict(r), r) for r in sorted(M.load("his", "B"), key=lambda r: Q.sha(f"quiet1-read:{r['key']}:{r['ply']}"))]
    marked = {tuple(x.split("\t")[1:3]) for p in M.DIR.glob("*.set.txt") for x in open(p)}
    pool = [(f, r) for f, r in pool if f and (r["key"], str(r["ply"])) not in marked]
    got, games, ph = [], set(), dict.fromkeys(Q.PHASES, 0)
    while len(got) < N:
        n0 = len(got)
        for fam in V.RULES["speaks"]:
            c = [r for f, r in pool if f == fam and r["key"] not in games]
            if c and len(got) < N:
                r = min(c, key=lambda r: ph[r["phase"]])
                got.append({**r, "fam": fam})
                games.add(r["key"])
                ph[r["phase"]] += 1
        if len(got) == n0:
            break
    return got


def main() -> int:
    if sys.argv[1] == "set":
        PATH.write_text("".join(f"{i}\t{r['key']}\t{r['ply']}\t{r['phase']}\t{r['fam']}\n" for i, r in enumerate(pick(), 1)))
        print(PATH.read_text())
        return 0
    base = (Q.SCRATCH / "read_link.txt").read_text().strip()        # the analysis board's address, kept out of the published tree
    rows = {(r["key"], r["ply"]): r for r in M.load("his", "B")}
    still = []          # the ten were set aside under round 2's rules; the later rules silence some, named after the ten and not before
    for line in PATH.read_text().splitlines():
        i, key, ply, _, fam = line.split("\t")
        r = rows[(key, int(ply))]
        still.append(f"{i} {'yes' if V.verdict(r) == fam else 'no'}")
        b = r["fen"].replace(" ", "_")
        print(f"**{i}.** {base}{b}\n- Your move: **{M.line_san(r['fen'], r['b'], 1)}**. The better move: **{M.line_san(r['fen'], r['a'], 1)}**.\n"
              f"- After yours: {M.line_san(r['fen'], r['b'], 4)}\n- After the better one: {M.line_san(r['fen'], r['a'], 4)}\n- The claim: *{V.claim(r, fam)}*\n")
    print("Does the last round's rule still say it: " + ", ".join(still))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
