"""BRIL-5 C: examples of a move whose depth-14 after-score beats its before-score: position, move, both scores, label, and the depth-22
check, confirmed or not. Up to four a gap class and set, ordered by sha1("bril5-examples:" + key + ":" + ply). No engine.   python tools/bril5/examples.py -> examples.out"""
import json

from common import OUT, Deep, order
from data import show
from deep import after

from zugzwang.core import labelling as L

D = Deep()
out = []
for name in ("his", "lichess"):
    rows = json.loads((OUT / f"scan_{name}.jsonl").read_text())["rows"]
    for cls in ("0-0.02", "0.02-0.05", "0.05-0.10", "0.10-0.20", "a mate found"):
        rs = sorted((r for r in rows if r.get("gap") == cls and after(r, r["uci"]) in D.cache and after(r, r["best"]) in D.cache),
                    key=lambda r: order("bril5-examples", r["key"], r["ply"]))
        for r in rs[:4]:
            pl, be = (L._neg(*D(after(r, u))) for u in (r["uci"], r["best"]))
            out.append(f"{name} | {cls} | {r['key']} ply {r['ply']} {r['san']} ({r['who']}) | {r['label']} | {show(*r['before'])} -> {show(*r['after'])} | "
                       f"depth 22 {show(*pl)}, the best move {r['best']} {show(*be)} | {'confirmed' if L.confirmed_better(pl, be) else 'not confirmed'} | {r['fen']}")
(OUT / "examples.out").write_text("\n".join(out) + "\n")
print("\n".join(out))
