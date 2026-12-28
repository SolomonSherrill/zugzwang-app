"""CHAIN-1 F: his read, one self-contained page for his phone ("Copy my answers" at the bottom) in the shape of SHIP-2-read.html (tools/ship2/read_page.py), and its key apart. No engine; nothing is published.

    python tools/chain1/read_page.py RUN,RUN        # judged runs of his own moves; .work/design/reads/CHAIN-1-read.html and CHAIN-1-read.key.json

At most 14 of his own moves by seed, none in an earlier round, check or read: 6 where the piece goes at once, 8 short forced sequences. The markers were given every fresh one of
his half B, so what is left to show him is half A's (EXPLANATIONS.md "CHAIN-1", F).
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.chain1 import common as K  # noqa: E402
from tools.chain1 import marks as M  # noqa: E402
from tools.ship2 import read_page as S2  # noqa: E402

OUT = S2.READS / "CHAIN-1-read.html"
KEY = S2.READS / "CHAIN-1-read.key.json"
SECTIONS = {
    "near": ("A", 6, "A piece goes at once", "Your mistakes the app says nothing about today. The sentence names the piece you left, or the one you could have taken."),
    "chain": ("B", 8, "Two or three moves deep", "The tactic takes a few forced moves. The sentence names the move that does it."),
}


def page(data: list[dict], body: list[str]) -> str:
    """SHIP-2's page (its template) under this read's name: the title, the lead, the key the answers are kept by."""
    t = S2.page(data, body)
    lead = (f"{len(data)} of your own moves, none you have seen in a read before. Today the app says nothing on them; the text is what it would say, word for word. Each board opens just "
            "after the move; step back for the position before it. Stop whenever you like and copy what you have. Your answers stay in this browser.")
    t, n = re.subn(r'<p class="lead">.*?</p>', lambda _: f'<p class="lead">{lead}</p>', t, count=1, flags=re.S)
    assert n == 1
    for a, b in (("The new sentences", "Tactics named"), ("zz-ship2-read", "zz-chain1-read"), ("SHIP-2 read", "CHAIN-1 read")):
        assert a in t, a
        t = t.replace(a, b)
    return t


def check_page(out: Path) -> dict:
    """The gate's "reads" check (tools/read_pages/build.py): the page with made-up items."""
    fen, line = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", ["g1f3", "b8c6", "f1b5", "a7a6"]
    say, tabs = 'A made-up sentence: it\'s "quoted", <b>marked</b> & long enough to wrap on a phone\'s screen.', ["After the move", "The better move"]
    data = [{"n": n, "move": "2.Nf3", "flipped": False, "lines": [{"name": a, **S2.sans(fen, line)} for a in tabs], "arrows": [["b8", "c6", "red", 0]], "squares": [["e5", "red"]]}
            for n in ("A1", "A2", "B1")]
    out.write_text(page(data, [S2.card_html(d["n"], d["move"], "mistake", say, None, tabs) for d in data]))
    return {"yes": '#cA1 .verdict button[data-v="show it"]', "no": "#cB1 .verdict button[data-v=wrong]", "note": "#cA1 .verdict input"}


def main() -> int:
    for old in (OUT, KEY, K.SCRATCH / "read.set.txt"):                # its own last draft is no read of his
        old.unlink(missing_ok=True)
    rows = [r for run in sys.argv[1].split(",") for r in M.said(run)]
    assert all(r["corpus"] == "his" for r in rows)
    pages = "\n".join(p.read_text(errors="ignore") for p in S2.READS.glob("*.html"))
    F = [r for r in M.fresh(rows, {str(r["key"]) for r in rows}) if " ".join(r["fen"].split()[:2]) not in pages]
    data, key, body, used = [], [], [], set()
    for g, (letter, n, title, lead) in SECTIONS.items():
        pool = sorted((r for r in F if M.group(r) == g), key=lambda r: K.order("chain1-read", r["key"], r["ply"]))
        got, kinds = [], {}
        for most in (2, 99):                                          # two of a kind at most, while other kinds are left
            for r in pool:
                k = (r["out"]["role"], r["out"]["kind"])
                if len(got) < n and r not in got and r["key"] not in used and kinds.get(k, 0) < most:
                    got.append(r)
                    used.add(r["key"])
                    kinds[k] = kinds.get(k, 0) + 1
        print(f"{g}: {len(pool)} fresh, {len(got)} drawn")
        body.append(f'<h2>{html.escape(title)}</h2><p class="lead">{html.escape(lead)}</p>')
        for i, r in enumerate(got, 1):
            tabs = [("After the move", S2.sans(r["fen"], [r["uci"], *r["after"]])), ("The better move", S2.sans(r["fen"], r["pv"]))]
            q, m = f"{letter}{i}", S2.cost_marks(r["out"]["marks"])
            data.append({"n": q, "move": tabs[0][1]["sans"][0], "flipped": " b " in r["fen"], "lines": [{"name": a, **x} for a, x in tabs], **m})
            key.append({"n": q, "game": r["key"], "ply": r["ply"], "half": r["half"], "label": r["label"], "kind": f"{r['out']['span']} {r['out']['role']} {r['out']['kind']}",
                        "sentence": r["out"]["sentence"], "marks": m})
            body.append(S2.card_html(q, data[-1]["move"], r["label"], r["out"]["sentence"], None, [a for a, _ in tabs]))
    OUT.write_text(page(data, body))
    KEY.write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n")
    (K.SCRATCH / "read.set.txt").write_text("".join(f"{k['n']}\t{k['game']}\t{k['ply']}\n" for k in key))
    with open(K.XP / "drawn" / "CHAIN-1.txt", "a") as f:
        f.write("".join(f"{k['game']}\t{k['ply']}\n" for k in key))
    for k in key:
        print(k["n"], k["game"], k["ply"], k["half"], k["label"], k["kind"], "|", k["sentence"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
