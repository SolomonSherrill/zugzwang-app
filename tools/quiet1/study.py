"""QUIET-1 B, C: the items and their facts (EXPLANATIONS.md "QUIET-1", Q2-Q5).

    python tools/quiet1/study.py items his|lichess          # .work/xp/QUIET-1/items_<corpus>.jsonl (no engine)
    python tools/quiet1/study.py facts his|lichess A|B      # .work/xp/QUIET-1/facts_<corpus>_<half>.jsonl (two engines, cached)
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.quiet1 import common as Q  # noqa: E402

CONCEPTS_HIS = Q.MAIN / ".work" / "xp" / "CONCEPTS-0" / "pairs_his.jsonl"


def slim(r: dict) -> dict:
    return {k: v for k, v in r.items() if k not in ("d", "d1")}


def items(corpus: str) -> None:
    """His: CONCEPTS-0's quiet pairs, made by the same code from the same copy. Lichess: the same code on this run's games."""
    out, n = [], Counter()
    seen, games = Q.seen_before()
    if corpus == "his":
        src = (r for r in Q.rows(CONCEPTS_HIS) if r["his"])
    else:
        from tools.concepts0.pairs import li_game
        with ProcessPoolExecutor(3) as ex, open(Q.DATA / "lichess_analysed.jsonl") as f:
            res = list(ex.map(li_game, (x for x in f if x.endswith("\n")), chunksize=8))
        src = [r for rs, _ in res for r in rs]
        for _, k in res:
            n.update({a: b for a, b in k.items() if a in ("games", "bp seen", "bp quiet", "b2 quiet") or a.startswith("game out")})
    for r in src:
        if r["y"] < Q.LOST or not (r["kind"] == "bp" or (r["kind"] == "b2" and r["played"] == r["a"][0])):
            continue
        r = slim(r)
        r["seen"] = r["key"] in games or (r["key"], r["ply"]) in seen or (r["key"], r["ply"] + 1) in seen
        r["corpus"] = corpus
        n[f"{r['kind']} half {'AB'[r['half']]} {r['phase']}{' (seen before)' if r['seen'] else ''}"] += 1
        out.append(r)
    with open(Q.DATA / f"items_{corpus}.jsonl", "w") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in out)
    text = f"QUIET-1 items, {corpus}: {len(out)} with y >= {Q.LOST}; earlier runs' set files name {len(seen)} (game, ply) and CONCEPTS-0 {len(games)} games\n" + "\n".join(f"  {k}: {v}" for k, v in sorted(n.items()))
    print(text)
    (Q.SCRATCH / f"items_{corpus}.out").write_text(text + "\n")


def one(r: dict):
    from tools.quiet1.families import facts
    try:
        f = facts(r)
    except Exception as e:  # noqa: BLE001 - one item's failure is counted, never hidden
        f = {"error": f"{type(e).__name__}: {e}"}
    return {**r, "f": f}, Q.drain()


def run(corpus: str, h: str) -> None:
    rs = [r for r in Q.rows(Q.DATA / f"items_{corpus}.jsonl") if "AB"[r["half"]] == h]
    t0 = time.time()
    sec, new, err = 0.0, 0, Counter()
    ex = ProcessPoolExecutor(Q.WORKERS, initializer=Q.init)
    with open(Q.DATA / f"facts_{corpus}_{h}.jsonl", "w") as f, open(Q.CACHE, "a") as c:
        for r, cached in ex.map(one, rs, chunksize=4):
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
            err[r["f"].get("error", "ok")] += 1
            for x in cached:
                new += 1
                sec += x["v"].get("s", 0)
                c.write(json.dumps(x, separators=(",", ":")) + "\n")
    msg = f"{time.strftime('%F %T')} facts {corpus} half {h}: {len(rs)} items, {new} new searches, {sec:.0f} engine seconds, {time.time() - t0:.0f} s wall, two engines, load {Q.load_avg()}; {dict(err)}"
    print(msg)
    with open(Q.SCRATCH / "engine_time.out", "a") as f:
        f.write(msg + "\n")
    from tools.why0.common import finish
    finish(ex)


if __name__ == "__main__":
    a = sys.argv[1:]
    items(a[1]) if a[0] == "items" else run(a[1], a[2])
