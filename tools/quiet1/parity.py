"""QUIET-1: do the verdicts and claims move on newer code? Compares .work/xp/QUIET-1/before/ (the recorded code) with the facts as they stand. No engine."""
import sys
sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])
from tools.quiet1 import common as Q, verdict as V
out = []
for c in ("his", "lichess"):
    old, new = ({(r["key"], r["ply"], r["kind"]): r for r in Q.rows(d / f"facts_{c}_B.jsonl")} for d in (Q.DATA / "before", Q.DATA))
    say = lambda r: (f, V.claim(r, f)) if (f := V.verdict(r)) else None
    moved = [k for k in old if say(old[k]) != say(new[k])]
    out.append(f"{c}: {len(old)} items, the same keys {set(old) == set(new)}; facts differ on {sum(old[k]['f'] != new[k]['f'] for k in old)}; verdict or claim differs on {len(moved)}"
               + "".join(f"\n  {k[0]} {k[1]} {k[2]}: {say(old[k])} -> {say(new[k])}" for k in moved))
print("\n".join(out))
(Q.SCRATCH / "parity.out").write_text("\n".join(out) + "\n")
