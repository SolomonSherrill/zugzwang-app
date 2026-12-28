"""STORY-0 C: way 3's misses on half A, and the variants tried on them (B's and C's 80 games). A fit, not a result: half B's markers judge it (T11). No engine.

    python tools/story0/variants.py          # review/scratch/story0/variants.out
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story0 import common as S  # noqa: E402
from tools.story0 import marks_moments as M  # noqa: E402
from tools.story0 import picks as P  # noqa: E402

from zugzwang.core import game_report as R  # noqa: E402

NAMES = {"3": "way 3 as fixed in A", "off": "+ ended off the board: no single moment", "step": "+ a slide names its largest step (0.05 or more)",
         "held": "+ in balance for two positions running (a chance of one move is not a balance)", "back": "+ a comeback: way 2 (the largest swings)",
         "off+step": "off and step", "off+step+back": "off, step and back", "off+step+held": "off, step and held", "all": "all four",
         "off+step+held+lead": "off, step, held; and the move that let the loser's own won position go"}


def balance(v: P.View, held: bool) -> int | None:
    end = v.pnr if v.pnr is not None else v.n
    ok = lambda j: 0 <= j <= v.n and (x := v.low(v.loser, j)) is not None and x >= P.LEVEL    # noqa: E731
    return next((j for j in range(end - 1, -1, -1) if ok(j) and (not held or j == 0 or ok(j - 1) or ok(j + 1))), None)


def pick(v: P.View, kind: str, opts: set[str]) -> list[int]:
    if "off" in opts and kind == "ended off the board":
        return []
    if "back" in opts and kind == "a comeback":
        return P.largest(v)
    if not v.loser or kind == "ended off the board":
        return P.fewest(v)
    a, end = balance(v, "held" in opts) or 0, v.pnr if v.pnr is not None else v.n
    need = P.LEVEL - (v.high(v.loser, end) or 0.0)
    c = sorted((i for i in range(a, min(end, v.n)) if v.mover(i) == v.loser and not v.dead(i)), key=lambda i: -v.loss(i))
    got = []
    for i in [i for i in c if v.loss(i) >= P.LEAST][: P.CAP]:
        got.append(i)
        need -= v.loss(i)
        if need <= 0:
            break
    if not got and "step" in opts and c and v.loss(c[0]) >= 0.05:
        got = c[:1]
    if "lead" in opts and (st := R._last_stretch(v.v, v.loser)):
        # the loser's own won position, let go: its largest loss from the last decided position to the first at 0.60 or less
        stop = next((j for j in range(st[1] + 1, v.n + 1) if (x := v.high(v.loser, j)) is not None and x <= P.AHEAD), v.n)
        gave = [i for i in range(st[1], min(stop, v.n)) if v.mover(i) == v.loser and v.loss(i) >= P.LEAST and i not in got]
        if gave:
            got = sorted([*got[: P.CAP - 1], max(gave, key=v.loss)], key=lambda i: -v.loss(i))
    return got


def main() -> int:
    byrun = {(f"friends:{x[2]}" if x[3] == "friends" else str(x[2])): x for x in S.runs()}
    L = ["STORY-0 C, the variants of way 3 on B's and C's 80 games of half A (a fit, not a result)", f"{'':<84}{'C':>7}{'B':>7}{'both':>7}{'mean F1':>9}"]
    rows = []
    for name in "CB":
        A = M.answers(name)
        rows += [(name, k, M.majority(A[k["i"]]), list(A[k["i"]].values()), P.View(S.his(byrun[k["key"]]))) for k in json.loads((S.MARKS / f"{name}.key.json").read_text())]
    kinds: dict = defaultdict(Counter)
    for o, text in NAMES.items():
        opts = {"off", "step", "held", "back"} if o == "all" else set(o.split("+"))
        hit, fs = Counter(), []
        for name, k, m, ans, v in rows:
            p = pick(v, k["kind"], opts)
            ok = m is not None and M.same(p, m)
            hit[name] += ok
            kinds[k["kind"]][o] += ok
            kinds[k["kind"]]["n"] += o == "3"
            fs += [M.f1(p, a) for a in ans]
        L.append(f"{o + ': ' + text:<84}{hit['C']:>7}{hit['B']:>7}{hit['C'] + hit['B']:>7}{sum(fs) / len(fs):>9.3f}")
    L += ["", f"{'kind':<26}{'games':>6}" + "".join(f"{o:>15}" for o in NAMES)]
    L += [f"{k:<26}{kinds[k]['n']:>6}" + "".join(f"{kinds[k][o]:>15}" for o in NAMES) for k in P.KINDS if k in kinds]
    (S.SCRATCH / "variants.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
