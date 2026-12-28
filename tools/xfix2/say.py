"""EXPLAIN-FIX-2 B, C: what the card says by this checkout's code, on every error and every move whose card EXPLAIN-FIX could touch. No engine.

    python tools/xfix2/say.py NAME [--half A|B] [--workers 5] [--limit N]      # .work/xp/EXPLAIN-FIX-2/NAME.jsonl and NAME.meta.json

One row a move, as tools/xfix/say.py's, with "before" (EXPLAIN-MAP's pass: before EXPLAIN-FIX), "silencer" (the check that took the sentence shown before),
"plain" (X1's class, `common.plain_loss`) and "m5_today". The meta holds the copy's sha256, for tools/xmap/diff.py.
"""
from __future__ import annotations

import argparse
import json
import os
import pickle
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402

C = X.C
OLD = X.DATA / "old2.pkl"
_OLD: dict = {}
HALF = None


def old_rows() -> dict:
    """corpus -> key -> ply -> what EXPLAIN-MAP's pass showed: every error, and every move with a family EXPLAIN-FIX touched."""
    if OLD.exists():
        return pickle.loads(OLD.read_bytes())
    from tools.xfix.say import FAMILIES
    from tools.xmap.analyse import shown
    dec = {(x["corpus"], x["key"], x["ply"]): x.get("sentence") for x in C.rows(C.DATA / "whynow_decided.jsonl")}
    out: dict = {"his": {}, "lichess": {}}
    for r in C.rows(C.SAID):
        w = r["why_now"]
        why = None if not w else w["said"] if w["decided"] else dec[(r["corpus"], r["key"], r["ply"])]
        fams, texts = shown(r, why)
        if r["label"] not in X.ERRORS and not (set(fams) & set(FAMILIES) or r["card"] in FAMILIES):
            continue
        out[r["corpus"]].setdefault(r["key"], {})[r["ply"]] = {
            "families": fams, "texts": texts, "why": why, "half": r["half"], "whose": r["whose"], "rule": r["rule"], "card": r["card"],
            "loss": r["loss"], "phase": r["phase"]}
    OLD.write_bytes(pickle.dumps(out))
    return out


def _init(half):
    global _OLD, HALF
    from tools.xmap import say as S
    S._init()
    _OLD, HALF = old_rows(), half
    S.one = one


def one(base, plies, final_lines, records, depth, side_of, stored_cost) -> list[dict]:
    from tools.xfix.say import reason
    from tools.xmap import say as S
    from tools.xmap.analyse import shown
    from zugzwang.core.explain import stored_ply_row
    from zugzwang.core.move_effects.line import stored_after
    old = _OLD[base["corpus"]].get(base["key"], {})
    if not old or (HALF is not None and C.half(base["key"]) != HALF):
        return []
    by_ply = {m.ply: m for m in plies}
    rows = {p: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": m.hard_only_move} for p, m in by_ply.items()}
    out = []
    for ply, o in sorted(old.items()):
        m = by_ply[ply]
        side = side_of("white" if " w " in m.fen_before else "black")
        ex = S.explain(by_ply, rows, ply, side, records.get(side), final_lines, depth)
        card = ex["card"]
        wn = S.why_now(by_ply, ply, final_lines, side)
        why = wn["said"] if wn and (wn["decided"] or o["why"]) else None
        rule = S.rule_of(rows, ply, side, final_lines, card["sentence"])[0] if card and card["source"] == "rules" else None
        r = {"card": card["source"] if card else None, "card_text": card["sentence"] if card else None, "grey": card.get("grey") if card else None,
             "effects": ex["effects"], "compared": ex["descriptions"] if not card else []}
        fams, texts = shown(r, why)
        prev = by_ply.get(ply - 1)
        after = stored_after(by_ply, ply, final_lines)
        notes = ex["full"].notes
        out.append({"corpus": base["corpus"], "key": base["key"], "ply": ply, "half": "AB"[o["half"]], "whose": o["whose"], "side": side, "label": m.classification,
                    "families": fams, "text": C.text_hash(texts), "texts": texts, "rule": rule, "old_families": o["families"], "old_texts": o["texts"],
                    "old_rule": o["rule"], "loss": o["loss"], "phase": o["phase"], "kind": wn.get("kind") if wn else None,
                    "card": card["sentence"] if card else None, "source": card["source"] if card else None, "marks": len(card["marks"]) if card else 0,
                    "reword": notes.get("reworded"), "form": notes["loss"].form if notes.get("loss") else None, "silencer": reason(rows, ply, side, final_lines), "plain": X.plain_loss(m.fen_before, m.played_uci, after),
                    "fen": m.fen_before, "played": m.played_uci, "best": m.best_uci, "pv": (m.pv_uci or "").split(),
                    "after": after, "sb": [m.score_before_cp, m.score_before_mate],
                    "sa": [m.score_after_cp, m.score_after_mate], "prev": [prev.fen_before, prev.played_uci] if prev else None,
                    "prev2": [own.fen_before, own.played_uci] if (own := by_ply.get(m.ply - 2)) else None})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--half", choices=("A", "B"))
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    from tools.xmap import say as S
    C.as_packaged()
    t0 = time.time()
    sha = X.check_copy()
    old_rows()
    half = None if a.half is None else "AB".index(a.half)
    runs = [(r, {}) for r in S.his_runs() if half is None or C.half(r[2]) == half]
    li = C.LICHESS.read_text().splitlines()
    if a.limit:
        runs, li = runs[:a.limit], li[: a.limit // 10]
    n, errs, path = Counter(), [], X.DATA / f"{a.name}.jsonl"
    with ProcessPoolExecutor(a.workers, initializer=_init, initargs=(half,)) as ex, open(path, "w") as f:
        for corpus, it in (("his", ex.map(S.his, runs, chunksize=4)), ("lichess", ex.map(S.lichess, li, chunksize=2))):
            for g in it:
                if "error" in g:
                    errs.append(f"{g['key']}: {g['error']}\n{g['tb']}")
                for r in g.get("rows", ()):
                    n[corpus] += 1
                    n[f"{corpus}: plain loss"] += bool(r["plain"])
                    n[f"{corpus}: plain loss, no card"] += bool(r["plain"]) and not r["card"]
                    n[f"{corpus}: plain loss on an error, no card (C1: 0)"] += bool(r["plain"]) and not r["card"] and r["label"] in X.ERRORS
                    n[f"{corpus}: silent"] += not r["families"]
                    f.write(json.dumps(r) + "\n")
    path.with_suffix(".meta.json").write_text(json.dumps({"copy_sha256": sha, "half": a.half}))
    print(f"EXPLAIN-FIX-2 {a.name}, {time.strftime('%F %T')}: {dict(n)}; errors {len(errs)}; {time.time() - t0:.0f} s, {a.workers} processes, no engine")
    print("\n".join(errs[:5]))
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
