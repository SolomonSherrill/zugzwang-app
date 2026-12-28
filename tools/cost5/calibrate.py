"""COST-5 D: the calibration (EXPLANATIONS.md "COST-5", X11): his 20 COST-4 items as his read showed them, for markers blind to his answers.

    python tools/cost5/calibrate.py dossier          # .work/xp/COST-5/marks/cal.odd.md, cal.even.md (his answers in neither)
    python tools/cost5/calibrate.py tally odd|even RUN   # the marker answers cal.<odd|even>.<RUN>.m1.tsv, .m2.tsv (.m3.tsv) against his

A marker's line: n<TAB>true|partly|false<TAB>real reason yes|no<TAB>on its move yes|no<TAB>nearest cause yes|no<TAB>note.
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost5 import common as C  # noqa: E402

READS = C.MAIN / ".work" / "design" / "reads"
MARKS = C.DATA / "marks"
KIND = {"M": "a mistake of his", "G": "a good move of his", "C": "a chance he missed (their move just before was a mistake)"}


def his() -> dict[int, tuple[str, str, str]]:
    out = {}
    for line in (READS / "COST-4-owner-read.tsv").read_text().splitlines():
        p = line.split("\t")
        if len(p) >= 3 and p[0].isdigit() and p[1] in ("ok", "partly", "wrong"):
            out[int(p[0])] = (p[1], p[2], p[3] if len(p) > 3 else "")
    return out


def items() -> dict[int, dict]:
    page = (READS / "COST-4-read.html").read_text()
    data = json.loads(re.search(r"const D=(\{.*?\});const SYM", page, re.S).group(1))
    rows = {}
    for line in (C.ROOT / "review" / "reads" / "COST-4-read.md").read_text().splitlines():
        p = [x.strip() for x in line.strip().strip("|").split("|")]
        if p and p[0].isdigit():
            rows[int(p[0])] = {"move": re.sub(r"\]\(.*", "", p[1]).lstrip("["), "kind": p[2], "today": p[4], "new": p[5]}
    return {int(i): {**rows[int(i)], **d} for i, d in data.items()}


def dossier(ns: list[int]) -> str:
    out = []
    for n, it in items().items():
        if n not in ns:
            continue
        out += [f"## Item {n}", "", f"He plays {'Black' if it['flip'] else 'White'}. His move: {it['move']}: {re.sub(r' .(not in the app|half A).', '', it['kind'])}.", ""]
        for ln in it["lines"]:
            fen = ln["steps"][0]["fen"]
            out += [f"{ln['name']} ({ln['sub']}): {' '.join(ln['labels'])}", "", f"The board it starts from: {fen}", "", "```", str(chess.Board(fen + ' w - - 0 1')), "```", ""]
        out += [f"Today's card: {it['today']}", "", f'The sentence to judge: "{it["new"]}"', ""]
    return "\n".join(out)


def read(p) -> dict[int, list[str]]:
    out = {}
    for line in p.read_text().splitlines():
        q = [x.strip() for x in line.split("\t")]
        if len(q) >= 5 and q[0].isdigit():
            out[int(q[0])] = [x.lower() for x in q[1:5]] + [q[5] if len(q) > 5 else ""]
    return out


def true_of(a: list[str]) -> bool:
    """X11: "true" only with both pattern answers yes."""
    return a[0] == "true" and a[2] == "yes" and a[3] == "yes"


def main() -> int:
    MARKS.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "dossier":
        for name, ns in (("odd", range(1, 21, 2)), ("even", range(2, 21, 2))):
            (MARKS / f"cal.{name}.md").write_text(dossier(list(ns)))
            print(MARKS / f"cal.{name}.md")
        return 0
    which, run = sys.argv[2], sys.argv[3]
    ms = [read(p) for p in sorted(MARKS.glob(f"cal.{which}.{run}.m*.tsv"))]
    ans = his()
    agree = 0
    ns = [n for n in range(1, 21) if (n % 2 == 1) == (which == "odd")]
    for n in ns:
        votes = [true_of(m[n]) for m in ms if n in m]
        yes = sum(votes) * 2 > len(votes)
        ok = ans[n][0] == "ok"
        agree += yes == ok
        print(f"{n} {'agree ' if yes == ok else 'DIFFER'} his {ans[n][0]:6} markers {'/'.join('true' if v else 'not' for v in votes)}  "
              + " || ".join(f"{m[n][0]},{m[n][1]},{m[n][2]},{m[n][3]}: {m[n][4]}" for m in ms if n in m))
    print(f"agreement with his ok / not ok: {agree} of {len(ns)} ({which}, instruction {run}, {len(ms)} markers)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
