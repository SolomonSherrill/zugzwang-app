"""CAUSE-0, after stop rule 1: the most any undoing could close. The whole move is taken back (the pass, WHY-0's board, never used as an edit here) and the gap
read again: where even that leaves the gap, the move did no harm of its own and the mistake is what it did not do. Describes; decides nothing.

    python tools/cause0/ceiling.py        # review/scratch/cause0/ceiling.out, ceiling.items.tsv (one engine)
"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import changes as CH  # noqa: E402
from tools.cause0 import common as C  # noqa: E402
from tools.cause0 import judge as J  # noqa: E402

HALF = 0.5


def main() -> int:
    ch = json.load(open(C.DATA / "chosen.json"))
    rs = [r for r in C.rows(C.DATA / "facts.jsonl") if r["set"] != "good"]
    C.init()
    for r in rs:
        r["g"] = J.gap(r, {r["id"]: r})
        p0 = chess.Board(r["fen"])
        b = CH.turned(p0, not p0.turn)
        r["all"] = None if r["g"] is None or not b.is_valid() or b.is_check() else (C.value(b, p0.turn) - r["f"]["bp"]) / r["g"]
        r["p"] = bool(J.passing(r, r["g"], ch["c"], ch["d"]))
    with open(C.CACHE, "a") as f:
        f.writelines(json.dumps(x, separators=(",", ":")) + "\n" for x in C.drain())
    C._engine.quit()
    out = ["CAUSE-0, the whole move taken back: how much of the gap that closes, depth 16, half A"]
    sets = [("main", lambda r: r["set"] == "main"), ("his", lambda r: r["set"] == "main" and r["corpus"] == "his"), ("lichess", lambda r: r["set"] == "main" and r["corpus"] == "lichess")]
    sets += [(p, lambda r, p=p: r["set"] == "main" and r["phase"] == p) for p in ("opening", "middlegame", "endgame")] + [("inacc", lambda r: r["set"] == "inacc"), ("wide", lambda r: r["set"] == "wide")]
    for name, f in sets:
        q = [r for r in rs if f(r) and r["all"] is not None]
        done, not_done = [r for r in q if r["all"] >= HALF], [r for r in q if r["all"] < HALF]
        out.append(f"  {name:10s} at least half: {C.rate(len(done), len(q))}; {J.quart([r['all'] for r in q])}")
        out.append(f"             a cause passes where it does {C.rate(sum(r['p'] for r in done), len(done))}, where it does not {C.rate(sum(r['p'] for r in not_done), len(not_done))}")
    q = [r for r in rs if r["set"] == "main" and r["all"] is not None]
    s1 = lambda r: J.close(r, r["f"]["without"], r["g"]) or 0  # noqa: E731
    for a, f in (("the move did the harm (taking it back closes at least half)", lambda r: r["all"] >= HALF), ("it did not", lambda r: r["all"] < HALF)):
        w = [r for r in q if f(r)]
        out.append(f"  where {a}: one reply carries at least half {C.rate(sum(s1(r) >= HALF for r in w), len(w))}; no listed change is used {C.rate(sum(not any(t['used'] is not None for t in r['f'].get('atoms', [])) for r in w), len(w))}")
    text = "\n".join(out)
    print(text)
    (C.SCRATCH / "ceiling.out").write_text(text + "\n")
    (C.SCRATCH / "ceiling.items.tsv").write_text("id\tgame\tply\tset\tcloses with the whole move taken back\n" + "".join(f"{r['id']}\t{r['key']}\t{r['ply']}\t{r['set']}\t{'' if r['all'] is None else format(r['all'], '.2f')}\n" for r in rs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
