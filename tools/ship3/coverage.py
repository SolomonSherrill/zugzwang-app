"""SHIP-3 C: what the tactics sentences come to with the last rules: counts by kind on his games and QUIET-1's Lichess games, what each kind that is off would add, and C1's class.
No engine and no sentence of his: python tools/ship3/coverage.py RUN ...   (judged runs of tools/chain1/run.py; K.DATA as set by the caller); review/scratch/ship3/coverage.out"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.chain1 import common as K  # noqa: E402

OUT = K.ROOT / "review" / "scratch" / "ship3" / "coverage.out"


def main(runs: list[str]) -> int:
    out = [f"SHIP-3 coverage, {time.strftime('%F %T')}: mistakes and blunders with no other sentence, under the last rules"]
    for what, of in (("his games", "his"), ("Lichess", "li")):
        n, said, off, why = 0, Counter(), Counter(), Counter()
        for run in runs:
            if not run.startswith(("fin" + of, "r7" + of)):
                continue
            for p in sorted(K.DATA.glob(f"said.{run}.[0-9].jsonl")):
                for r in map(json.loads, open(p)):
                    n += 1
                    o = r["out"]
                    if "sentence" in o:
                        said[f"{o['span']} {o['kind']}"] += 1
                        why[o["role"] + ", " + (o.get("why") or "the sentence as approved")] += 1
                    elif o.get("silent", "").startswith("off: "):
                        off[o["silent"][5:]] += 1
        out += [f"{what}: {n} judged, {sum(said.values())} said: {dict(said.most_common())}",
                f"  silent because their kind is off by name: {sum(off.values())}: {dict(off.most_common())}", f"  his note's class (C1), by role: {dict(why.most_common())}"]
    OUT.write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
