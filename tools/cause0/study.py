"""CAUSE-0 B: the searches (EXPLANATIONS.md "CAUSE-0", U2-U7). Two engines, cached.

    python tools/cause0/study.py [--limit N]      # .work/xp/CAUSE-0/facts.jsonl; review/scratch/cause0/study.out

Raw values only (the win probability of the side that moved); every choice is made in judge.py.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import changes as CH  # noqa: E402
from tools.cause0 import common as C  # noqa: E402
from tools.cause0 import edits as E  # noqa: E402

UNUSED = 3                                          # of the changes no reply uses, how many are tried too (they can never pass)


def r4(x):
    return None if x is None else round(x, 4)


def denied(b: chess.Board, me: bool, deny: tuple[int, int] | None) -> float | None:
    """Both sides play their best for O's next three moves, O never playing *deny* (piece type, to-square); the value then."""
    b = b.copy(stack=False)
    for _ in range(3):
        no = [m for m in b.legal_moves if deny and (b.piece_type_at(m.from_square), m.to_square) == deny]
        for w in (no, []):
            v = C.search(b, without=w)
            if not v["pv"]:
                return C.value(b, me)
            b.push_uci(v["pv"][0])
    return C.value(b, me)


def free(b: chess.Board, me: bool) -> float | None:
    """The side to move passes."""
    if b.is_check():
        return None
    e = b.copy(stack=False)
    e.push(chess.Move.null())
    e.ep_square = None
    return C.value(e, me) if e.is_valid() else None


def tempo_controls(bp: chess.Board, me: bool, r1: chess.Move) -> list[float]:
    """A free move for M after O's second to fourth best replies that hit nothing, and M's answer."""
    out, no = [], [r1]
    for _ in range(3):
        v = C.search(bp, without=no)
        if not v["pv"]:
            break
        m = chess.Move.from_uci(v["pv"][0])
        no = no + [m]
        a = CH.after(bp, m)
        if len(v["pv"]) < 2 or a.is_check() or any(CH.takeable(a, not me, s) and not CH.takeable(bp, not me, s) for s in CH.attacked_new(bp, a, m, me)):
            continue
        aa = CH.after(a, chess.Move.from_uci(v["pv"][1]))
        w = None if aa.is_game_over() else free(aa, me)
        if w is not None:
            out.append(r4(w))
    return out


def facts(it: dict) -> dict:
    p0 = chess.Board(it["fen"])
    me, u, best = p0.turn, chess.Move.from_uci(it["played"]), chess.Move.from_uci(it["best"])
    bp, bb = CH.after(p0, u), CH.after(p0, best)
    top = C.search(bp)
    out: dict = {"bp": r4(C.value(bp, me)), "bb": r4(C.value(bb, me)), "line": top["pv"][:12], "bline": C.search(bb)["pv"][:12]}
    if not top["pv"]:
        return {**out, "over": True}
    r1 = chess.Move.from_uci(top["pv"][0])
    rt = (bp.piece_type_at(r1.from_square), r1.to_square)
    out["without"] = r4(C.value(bp, me, without=[r1]))
    out["r1_on_best"] = r4(C.value(bb, me, only=r1)) if r1 in bb.legal_moves else None
    out["walk"], out["walk_denied"] = r4(denied(bp, me, None)), r4(denied(bp, me, rt))
    if out["bb"] - out["bp"] < C.NO_GAP and it["set"] != "good":
        return {**out, "nogap": True}
    ats = CH.atoms(p0, u, top["pv"])
    used = [t for t in ats if t["used"] is not None]
    rest = sorted((t for t in ats if t["used"] is None), key=lambda t: C.sha(f"cause0-unused:{it['id']}:{t['kind']}{t.get('s')}{t.get('z')}{t.get('p')}"))[:UNUSED]
    ats = used + rest
    got, placebo = E.plan(p0, u, best, ats, top["pv"], it["id"])
    classes = set()
    for t, g in zip(ats, got):
        if t["kind"] == "tempo":
            a = CH.after(CH.after(bp, r1), chess.Move.from_uci(t["answer"]))
            w = None if a.is_game_over() else free(a, me)
            g["edits"] = [] if w is None else [{"cls": "T", "fen": a.fen(), "v": r4(w), "r": None, "squares": 0, "atoms": 1}]
            out["tempo_controls"] = tempo_controls(bp, me, r1)
            continue
        if t["kind"] == "opposition":
            a = CH.turned(CH.after(bp, r1), not me)
            ok = a.is_valid() and not a.is_check()
            g["edits"] = [{"cls": "S", "fen": a.fen(), "v": r4(C.value(a, me)), "r": None, "squares": 0, "atoms": 1}] if ok else []
            classes.add("B")
            continue
        for e in g["edits"]:
            b = chess.Board(e["fen"])
            e["v"] = r4(C.value(b, me))
            e["r"] = r4(C.value(b, me, only=r1)) if r1 in b.legal_moves else None
            classes.add(e["cls"])
    classes.add("B")                                 # U7c: every item has at least one class of placebo
    for cls in sorted(classes):
        for e in placebo[cls]:
            e["v"] = r4(C.value(chess.Board(e["fen"]), me))
    out["atoms"] = [{**t, **g} for t, g in zip(ats, got)]
    out["placebo"] = {k: placebo[k] for k in sorted(classes)}
    out["listed"] = len(used) + sum(t["used"] is None for t in CH.atoms(p0, u, top["pv"]))
    return out


def one(it: dict):
    t0 = time.time()
    try:
        f = facts(it)
    except Exception as e:  # noqa: BLE001 - one item's failure is counted, never hidden
        f = {"error": f"{type(e).__name__}: {e}"}
    new = C.drain()
    return {**it, "f": f, "s": round(time.time() - t0, 2), "engine_s": round(sum(x["v"].get("s", 0) for x in new), 2), "searches": len(new)}, new


def main() -> int:
    rs = list(C.rows(C.DATA / "items.jsonl"))
    done = []
    if "--retry" in sys.argv:                       # only the items that failed; the others' rows are kept as they are
        old = list(C.rows(C.DATA / "facts.jsonl"))
        done = [r for r in old if "error" not in r["f"]]
        rs = [r for r in rs if r["id"] in {x["id"] for x in old if "error" in x["f"]}]
    if "--limit" in sys.argv:
        k = int(sys.argv[sys.argv.index("--limit") + 1])
        rs = [r for r in rs if r["set"] == "main"][:k] + [r for r in rs if r["set"] == "good"][:k // 2]
    name = "facts.try.jsonl" if "--limit" in sys.argv else "facts.jsonl"
    order = {"main": 0, "good": 1, "inacc": 2, "wide": 3}
    rs.sort(key=lambda r: order[r["set"]])
    t0, err, sec, new = time.time(), Counter(), 0.0, 0
    ex = ProcessPoolExecutor(C.WORKERS, initializer=C.init)
    with open(C.DATA / name, "w") as f, open(C.CACHE, "a") as c:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in done)
        for i, (r, cached) in enumerate(ex.map(one, rs, chunksize=1), 1):
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
            f.flush()
            err[r["f"].get("error", "ok")] += 1
            sec += r["engine_s"]
            new += len(cached)
            c.writelines(json.dumps(x, separators=(",", ":")) + "\n" for x in cached)
            c.flush()
            if i % 50 == 0:
                print(f"{i}/{len(rs)} {time.time() - t0:.0f} s", flush=True)
    msg = f"{time.strftime('%F %T')} study: {len(rs)} items, {new} new searches, {sec:.0f} engine seconds, {time.time() - t0:.0f} s wall, {C.WORKERS} engines at depth {C.DEPTH}, load {C.load_avg()}; {dict(err)}"
    print(msg)
    if "--limit" not in sys.argv:
        with open(C.SCRATCH / "study.out", "a") as f:
            f.write(msg + "\n")
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
