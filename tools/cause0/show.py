"""CAUSE-0: an item's facts in words, to be read. python tools/cause0/show.py <facts file> [ids...]"""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import common as C  # noqa: E402

SQ = {"s", "z", "p", "t", "q", "a", "b", "from", "to"}


def words(t: dict) -> str:
    return " ".join(f"{k}={chess.square_name(v) if k in SQ and isinstance(v, int) else chess.PIECE_NAMES[v] if k in ('man', 'by', 'slider') and v else v}"
                    for k, v in t.items() if k not in ("edits", "n", "lost", "kind"))


def show(r: dict) -> str:
    f = r["f"]
    b = chess.Board(r["fen"])
    out = [f"== {r['id']} {r['corpus']} {r['phase']} {r['label']} y {r['y']:.2f}  {r['fen']}",
           f"   played {C.line_san(r['fen'], [r['played'], *f.get('line', [])], 8)}", f"   best   {C.line_san(r['fen'], [r['best'], *f.get('bline', [])], 8)}"]
    if "error" in f:
        return "\n".join(out + ["   " + f["error"]])
    g = f["bb"] - f["bp"]

    def c(v):
        return "-" if v is None else f"{(v - f['bp']) / g:+.2f}" if abs(g) > .01 else f"{v - f['bp']:+.3f}"
    out.append(f"   G {g:.3f}  without r1 {c(f['without'])}  walk {c(f['walk'])} denied {c(f['walk_denied'])}  {'NO GAP' if f.get('nogap') else ''}")
    for t in f.get("atoms", []):
        out.append(f"   {t['kind']:10s} {words(t)} ({t['n']} edits): " + "; ".join(
            f"{e['cls']} {chess.square_name(e['from']) + chess.square_name(e['to']) if 'from' in e else ''} closes {c(e['v'])} r1 {c(e['r'])} sq {e['squares']} at {e['atoms']}" for e in t["edits"]))
    out += [f"   placebo {k}: " + " ".join(f"{chess.square_name(e['from'])}{chess.square_name(e['to'])} {c(e['v'])}" for e in v) for k, v in f.get("placebo", {}).items()]
    if f.get("tempo_controls"):
        out.append("   tempo controls " + " ".join(c(v) for v in f["tempo_controls"]))
    _ = b
    return "\n".join(out)


if __name__ == "__main__":
    ids = set(sys.argv[2:])
    print("\n".join(show(r) for r in C.rows(sys.argv[1]) if not ids or r["id"] in ids))
