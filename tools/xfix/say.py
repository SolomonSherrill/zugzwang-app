"""EXPLAIN-FIX C: what the card says before (EXPLAIN-MAP's pass) and after this run's checks (EXPLANATIONS.md "EXPLAIN-FIX", F12). No engine.

    python tools/xfix/say.py [--half A|B] [--workers 5] [--out NAME]     # .work/xp/EXPLAIN-FIX/NAME.jsonl and its .meta.json

Every move whose card, "why it works now" or "wins a" line EXPLAIN-MAP saw is made again by the code of this checkout, by the same calls
(tools/xmap/say.py); "why it works now" keeps the verdict its searches gave there (the item is the same). One row a move: families, text and
texts as `tools/xmap/diff.py` reads them, the old ones beside them, and the reason where a check of this run silenced or changed one.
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

from tools.xmap import common as C  # noqa: E402

DATA = C.MAIN / ".work" / "xp" / "EXPLAIN-FIX"
OLD = DATA / "old.pkl"
SCRATCH = C.ROOT / "review" / "scratch" / "xfix"
FAMILIES = ("rules", "engine_line", "good_parries", "why_now")
_OLD: dict = {}


def old_rows() -> dict:
    """corpus -> key -> ply -> what EXPLAIN-MAP's pass showed, for the families this run touches."""
    if OLD.exists():
        return pickle.loads(OLD.read_bytes())
    from tools.xmap.analyse import shown
    dec = {(x["corpus"], x["key"], x["ply"]): x.get("sentence") for x in C.rows(C.DATA / "whynow_decided.jsonl")}
    out: dict = {"his": {}, "lichess": {}}
    for r in C.rows(C.SAID):
        w = r["why_now"]
        k = (r["corpus"], r["key"], r["ply"])
        why = None if not w else w["said"] if w["decided"] else dec[k]
        fams, texts = shown(r, why)
        if not (set(fams) & set(FAMILIES) or r["card"] in FAMILIES or "wins " in (r["effects"] or "")):
            continue
        out[r["corpus"]].setdefault(r["key"], {})[r["ply"]] = {
            "families": fams, "texts": texts, "why": why, "half": r["half"], "whose": r["whose"], "rule": r["rule"], "card": r["card"],
            "loss": r["loss"], "phase": r["phase"]}
    OLD.write_bytes(pickle.dumps(out))
    return out


def _init(half):
    global _OLD
    from tools.xmap import say as S
    S._init()
    _OLD = old_rows()
    S.one = one
    globals()["HALF"] = half


def reason(rows, ply, voice, final_lines) -> str | None:
    """The check of this run that speaks on the ply's card sentence, or None."""
    from zugzwang.core import compose as CO
    from zugzwang.core import explain_text as ET
    from zugzwang.core.findings import ProvenClaim
    out = CO._engine_output(rows, ply, final_lines, truth=False) if CO._diverges(rows[ply]) else None
    if isinstance(out, ProvenClaim):
        new, why = CO.true_claim(rows, ply, final_lines, out)
        return why or ("named from before the move, or larger" if new != out else None)
    run = CO.run_plies(rows, ply, final_lines)
    old = ET._stored_pairs(rows[ply], voice, ET.CAP, run, truth=False)[1]
    return ET.claim_untrue(old[0][0], rows[ply], run, old[0][1]) if old else None


def one(base, plies, final_lines, records, depth, side_of, stored_cost) -> list[dict]:
    from tools.xmap import say as S
    from tools.xmap.analyse import shown
    from zugzwang.core.explain import stored_ply_row
    from zugzwang.core.move_effects.line import stored_after
    old = _OLD[base["corpus"]].get(base["key"], {})
    if not old or (HALF is not None and C.half(base["key"]) != HALF):       # noqa: F821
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
        out.append({"corpus": base["corpus"], "key": base["key"], "ply": ply, "half": "AB"[o["half"]], "whose": o["whose"], "label": m.classification,
                    "families": fams, "text": C.text_hash(texts), "texts": texts, "rule": rule, "old_families": o["families"], "old_texts": o["texts"],
                    "old_rule": o["rule"], "loss": o["loss"], "phase": o["phase"], "kind": wn.get("kind") if wn else None,
                    "why_reason": wn.get("why") if wn and o["why"] and not why else None, "card_reason": reason(rows, ply, side, final_lines),
                    "fen": m.fen_before, "played": m.played_uci, "best": m.best_uci, "pv": (m.pv_uci or "").split(),
                    "after": stored_after(by_ply, ply, final_lines), "sb": [m.score_before_cp, m.score_before_mate],
                    "sa": [m.score_after_cp, m.score_after_mate], "prev": [prev.fen_before, prev.played_uci] if prev else None})
    return out


def _init_fresh():
    from tools.xmap import say as S
    from tools.xmap import whynow as WN
    S._init()
    WN._init()
    globals()["HALF"] = None
    S.one = one_fresh


def one_fresh(base, plies, final_lines, records, depth, side_of, stored_cost) -> list[dict]:
    """The game's "why it works now" sentences on a missed chance (kind C), each verdict searched as the app searches it."""
    from tools.xmap import say as S
    from tools.xmap import whynow as WN
    by_ply = {m.ply: m for m in plies}
    old = {}
    for ply, m in by_ply.items():
        side = side_of("white" if " w " in m.fen_before else "black")
        wn = S.why_now(by_ply, ply, final_lines, side)
        if not wn or not wn["said"] or wn["kind"] != "C":
            continue
        said = wn["said"] if wn["decided"] else WN.judge({"corpus": "lichess", "key": base["key"], "ply": ply, "item": wn["item"]}).get("sentence")
        if said:
            old[ply] = {"families": ["why_now"], "texts": [said], "why": said, "half": 1, "whose": "mover", "rule": None, "card": None, "loss": S.loss(m), "phase": None}
    _OLD.clear()
    _OLD[base["corpus"]] = {base["key"]: old}
    return one(base, plies, final_lines, records, depth, side_of, stored_cost)


def fresh_items(path: str, name: str) -> int:
    from tools.xmap import say as S
    C.as_packaged()
    from tools.why0.common import finish                  # it imports config: after as_packaged
    t0 = time.time()
    n, games, errs = 0, 0, []
    ex = ProcessPoolExecutor(2, initializer=_init_fresh)
    with open(DATA / f"{name}.jsonl", "w") as f:
        for g in ex.map(S.lichess, open(path).read().splitlines()):
            games += 1
            if "error" in g:
                errs.append(g["error"])
            for r in g.get("rows", ()):
                if "why_now" in r["families"]:
                    n += 1
                    f.write(json.dumps(r) + "\n")
    print(f"{name}: {n} missed-chance sentences in {games} games, {len(errs)} errors {errs[:3]}; {time.time() - t0:.0f} s, 2 engines", flush=True)
    finish(ex)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--half", choices=("A", "B"))
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="study")
    a = ap.parse_args()
    from tools.xmap import say as S
    C.as_packaged()
    t0 = time.time()
    old_rows()
    half = None if a.half is None else "AB".index(a.half)
    runs = [(r, {}) for r in S.his_runs() if half is None or C.half(r[2]) == half]
    li = C.LICHESS.read_text().splitlines()
    if a.limit:
        runs, li = runs[:a.limit], li[: a.limit // 10]
    n, errs, path = Counter(), [], DATA / f"{a.out}.jsonl"
    with ProcessPoolExecutor(a.workers, initializer=_init, initargs=(half,)) as ex, open(path, "w") as f:
        for corpus, it in (("his", ex.map(S.his, runs, chunksize=4)), ("lichess", ex.map(S.lichess, li, chunksize=2))):
            for g in it:
                if "error" in g:
                    errs.append(f"{g['key']}: {g['error']}\n{g['tb']}")
                for r in g.get("rows", ()):
                    n[corpus] += 1
                    n[f"{corpus}: changed"] += r["texts"] != r["old_texts"]
                    n[f"{corpus}: silent now"] += not r["families"]
                    f.write(json.dumps(r) + "\n")
    path.with_suffix(".meta.json").write_text(json.dumps({"copy_sha256": json.loads(C.COPY_JSON.read_text())["sha256"], "half": a.half}))
    print(f"EXPLAIN-FIX C, {time.strftime('%F %T')}: {dict(n)}; errors {len(errs)}; {time.time() - t0:.0f} s, {a.workers} processes, no engine")
    print("\n".join(errs[:5]))
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
