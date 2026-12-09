"""COST-4 E: the app's builder (`zugzwang/core/cost/item.py`) against COST-4's items for its sets, no engine (EXPLANATIONS.md "COST-4 E").

    python tools/cost4/parity.py [--games N]     # a seeded sample of the copy's games (sha1("cost4-parity:" + game id)); all with 0

For each of his moves the app gives G (a good move with a second stored line) or C (a missed chance where M does not speak): the item
`read_item` builds from the stored rows, its reads copied from COST-4's items (.work/cost4/items4.jsonl: the same lines, so the same
reads), against COST-4's item: the sets, the phase, the lines by role, the second line, and the sentence (`item.say` against
`reason.sentences` on COST-4's item, the one the markers read). Prints a summary line and every difference. Reads the copy
(.work/cost4/copy.db), never the live database.
"""
from __future__ import annotations

import argparse
import sys
import time

from tools.cost4 import common as C  # noqa: E402


def want_sets(o: dict) -> list[str]:
    from zugzwang.core.cost import item as IT
    m = "M" in o["kinds"] and o.get("m_kind") != "explained" and o["phase"] in IT.M_PHASES
    out = []
    if "C" in o["kinds"] and not m:
        out.append("C")
    if "G" in o["kinds"] and o.get("second"):
        out.append("G")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=300)
    a = ap.parse_args()
    from tools.cost1 import population as PO
    from tools.why0 import common as W
    from zugzwang.core.cost import item as IT
    from zugzwang.core.cost import reason as RS
    C.refuse_live(C.COPY)
    t0 = time.time()
    old = {(str(it["key"]), it["ply"]): it for it in C.items()}
    runs = W.owner_runs(C.COPY)
    runs.sort(key=lambda r: C.sha(f"cost4-parity:{r[2]}"))
    if a.games:
        runs = runs[: a.games]
    n = same = diff = said = 0
    out = []
    for row in runs:
        g = W.owner_game(row, C.COPY)
        by_ply = {m.ply: m for m in g.plies}
        for m in g.plies:
            o = old.get((str(g.key), m.ply))
            want = want_sets(o) if o is not None else []
            today = PO.today(g, g.rows, m)[0] if o is not None else None
            it = IT.read_item(by_ply, m.ply, g.final_lines, g.player, today)
            got = [k for k in (it["sets"] if it else []) if k in ("C", "G")]
            if not want and not got:
                continue
            n += 1
            probs = []
            if got != want:
                probs.append(f"sets {got} != {want}")
            if it is not None and o is not None and got == want:
                if it["phase"] != o["phase"]:
                    probs.append(f"phase {it['phase']} != {o['phase']}")
                if "G" in want and it.get("second") != o.get("second"):
                    probs.append("second line")
                for role, lj in it["lines"].items():
                    ol = o["lines"].get(role)
                    if ol is None or ol["ucis"] != lj["ucis"] or ol["root"] != lj["root"]:
                        probs.append(f"line {role}")
                    else:
                        lj["sc"], lj["sc_how"], lj["stable"] = ol.get("sc"), ol.get("sc_how") or "copied", ol.get("stable")
                s = IT.say(it)["sentence"]
                w = " ".join(RS.sentences(o, want[0])) or None
                if s != w:
                    probs.append(f"sentence {s!r} != {w!r}")
                said += s is not None
            if probs:
                diff += 1
                out.append(f"DIFF {g.key} ply {m.ply}: " + "; ".join(probs))
            else:
                same += 1
    print(f"# COST-4 parity.py ({time.strftime('%Y-%m-%d')}): games {len(runs)}, his moves the app gives G or C {n}; the same as COST-4's "
          f"item {same}, different {diff}; said {said}; {time.time() - t0:.0f} s, no engine; load {C.load_avg()}")
    for ln in out:
        print(ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
