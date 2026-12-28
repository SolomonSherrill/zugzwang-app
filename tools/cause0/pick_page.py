"""CAUSE-0 C: his page, "which one is why?" One self-contained file in the shape of SHIP-2's read, its key apart. No engine; nothing is published.

    python tools/cause0/pick_page.py        # .work/design/reads/CAUSE-0-pick.html, CAUSE-0-pick.key.json; review/scratch/cause0/pick.set.txt

12 of his quiet half-A mistakes by hash that no read, marker or checker has shown: those with a cause by B first, then the ones whose used change
closes most over its placebos. Up to four reasons each, all true on the board, in an order by hash; the one B picks among them.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import changes as CH  # noqa: E402
from tools.cause0 import common as C  # noqa: E402
from tools.cause0 import fresh as FR  # noqa: E402
from tools.cause0 import judge as J  # noqa: E402
from tools.cause0 import strict as ST  # noqa: E402
from tools.cause0 import words as W  # noqa: E402

READS = C.MAIN / ".work" / "design" / "reads"
OUT = READS / "CAUSE-0-pick.html"
N, MOST, LEAST = 12, 4, 3


def sans(fen: str, ucis: list[str], n: int = 10) -> dict:
    b = chess.Board(fen)
    out = {"sans": [], "fens": [b.fen()], "last": [[]]}
    for i, u in enumerate(ucis[:n]):
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        num = f"{b.fullmove_number}." if b.turn else f"{b.fullmove_number}..." if i == 0 else ""
        out["sans"].append(num + b.san(m))
        out["last"].append([chess.square_name(m.from_square), chess.square_name(m.to_square)])
        b.push(m)
        out["fens"].append(b.fen())
    return out


def card(n: str, move: str, label: str, better: str, why: list[str], tabs: list[str]) -> str:
    opts = "".join(f'<button class="why" data-v="{"ABCD"[k]}" data-c="g"><b>{"ABCD"[k]}</b> {html.escape(x)}</button>' for k, x in enumerate(why))
    opts += '<button class="why" data-v="none" data-c="y">None of these / I can\'t tell</button>'
    ctl = "".join(f'<button class="{a}" aria-label="{b}">{c}</button>{"<span class=step></span>" if a == "prev" else ""}' for a, b, c in
                  (("first", "start", "⏮"), ("prev", "back", "◀"), ("next", "forward", "▶"), ("last", "end", "⏭")))
    return (f"""<section class="card" id="c{n}" data-n="{n}"><header><span class="num">{n}</span><span class="mv">{html.escape(move)}</span><span class="tag">{label}</span></header><p class="say">Better was {html.escape(better)}. Which one is why your move was a mistake?</p><div class="body"><div class="bwrap"><div class="board"></div><div class="ctl">{ctl}</div></div><div class="side"><div class="tabs">{''.join(f'<button>{html.escape(a)}</button>' for a in tabs)}</div><div class="moves"></div></div></div><div class="verdict">{opts}<input type="text" placeholder="Note (optional): what you would say" maxlength="300" aria-label="Note"></div></section>""")


def page(data: list[dict], body: list[str]) -> str:
    old = (Path(__file__).resolve().parents[2] / "tools" / "ship2" / "read_template.html").read_text()
    head = old[: old.index("<h1>")].replace("<title>The new sentences</title>", "<title>Which one is why?</title>")
    head = head.replace("</style>", ".why{flex:1 1 100%;text-align:left;line-height:1.45;padding:11px 12px;min-height:44px;overflow-wrap:anywhere}.why b{margin-right:6px}.verdict input{flex:1 1 100%;min-height:44px}.ctl button{min-width:44px;min-height:44px}.tabs button{min-height:44px}#copy{min-height:44px}</style>")
    js = old[old.index("const DATA="):].replace("@@N@@", str(len(data)))
    js = js[js.index(",K='"):].replace("zz-ship2-read", "zz-cause0-pick").replace("SHIP-2 read", "CAUSE-0 pick")
    assert "zz-cause0-pick" in js and "CAUSE-0 pick" in js and "Which one" in head
    foot = '<div class="bar"><div class="in"><b id="count"></b><button id="copy">Copy my answers</button><span id="copied"></span></div><textarea id="out" rows="6" readonly aria-label="Your answers"></textarea></div>'
    return (head + f"<h1>Which one is why?</h1><p class=\"lead\">{len(data)} quiet mistakes of yours that you have not been shown before. Nothing is won or lost at once in any of them. Step through both lines, then pick the reason you would give. "
            "Every reason is true on the board; the question is which one is <i>why</i>. Stop whenever you like and copy what you have. Your answers stay in this browser.</p>\n" + "\n".join(body) + "</main>" + foot
            + "<script>const DATA=" + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + js)


def check_page(out) -> dict:
    """The gate's "reads" check (tools/read_pages/build.py): the page with two made-up items, and its controls."""
    data, body = [], []
    for n, (a, b) in (("1", ("e2e4", "d2d4")), ("2", ("g1f3", "b1c3"))):
        tabs = [("After your move", sans(chess.STARTING_FEN, [a, "g8f6"])), ("The better move", sans(chess.STARTING_FEN, [b, "d7d5"]))]
        data.append({"n": n, "move": tabs[0][1]["sans"][0], "flipped": False, "lines": [{"name": t, **x} for t, x in tabs], "arrows": [], "squares": []})
        body.append(card(n, data[-1]["move"], "mistake", tabs[1][1]["sans"][0], ["It is \"quoted\" & <b>marked</b>.", "It stops guarding e5."], [t for t, _ in tabs]))
    out.write_text(page(data, body))
    return {"yes": '.why[data-v="A"]', "no": '.why[data-v="none"]', "note": ".verdict input"}


def where(t: dict) -> int | None:
    return t.get("s", t.get("z", t.get("p")))


def reasons(r: dict, first: dict) -> list[tuple[str, str]]:
    """(name, sentence) of B's pick and of up to three other changes, the used ones first, each about another square."""
    p0, u, line = chess.Board(r["fen"]), chess.Move.from_uci(r["played"]), r["f"]["line"]
    got, seen = [], set()
    for t in [first, *CH.atoms(p0, u, line)]:
        if where(t) in seen or len(got) == MOST or ST.fault(t, p0, u, line, use=False):
            continue
        s = W.reason(t, p0, u, line)
        if s in [x for _, x in got]:
            continue
        seen.add(where(t))
        got.append((J.name(t), s))
        if t is first and t["kind"] in ("tempo", "break"):
            f = W.foils(p0, u, line, seen)[:1]
            if not f:
                return []                           # nothing else in the same words: the form would give the pick away
            seen.add(f[0][0])
            got.append(("foil", f[0][1]))
    return got


def main() -> int:
    ch = json.load(open(C.DATA / "chosen.json"))
    rs = [r for r in C.rows(C.DATA / "facts.jsonl")]
    by = {r["id"]: r for r in rs}
    old = C.SCRATCH / "pick.set.txt"
    if old.exists():                                # this page's own last draft was shown to nobody
        FR.undraw([tuple(x.split("\t")[1:3]) for x in old.read_text().splitlines()])
        old.unlink()
    seen = FR.seen(skip=OUT.name)
    pool = []
    for r in rs:
        if r["set"] != "main" or r["corpus"] != "his" or FR.is_seen(r, seen):
            continue
        g = J.gap(r, by)
        if g is None:
            continue
        p0, u, line = chess.Board(r["fen"]), chess.Move.from_uci(r["played"]), r["f"]["line"]
        ps = [s for s in J.passing(r, g, ch["c"], ch["d"]) if ST.fault(s["t"], p0, u, line, use=False) is None]
        x = J.pick(ps)
        rank, best = (0, x) if x else (1, ps[0]) if ps else (2, None)
        if best is None:
            sc = [s for s in J.scored(r, g) if s["t"]["used"] is not None and s["margin"] is not None and s["close"] > 0 and ST.fault(s["t"], p0, u, line, use=False) is None]
            if not sc:
                continue
            best = max(sc, key=lambda s: s["margin"])
        q = reasons(r, best["t"])
        if len(q) >= LEAST:
            pool.append((rank, C.sha(f"cause0-pick:{r['key']}:{r['ply']}") if rank < 2 else f"{9 - best['margin']:.4f}", r, best, q))
    pool.sort(key=lambda t: t[:2])
    got, games = [], set()
    for t in pool:
        if t[2]["key"] not in games and len(got) < N:
            games.add(t[2]["key"])
            got.append(t)
    got.sort(key=lambda t: C.sha(f"cause0-page:{t[2]['key']}:{t[2]['ply']}"))
    data, key, body = [], [], []
    for i, (rank, _, r, best, q) in enumerate(got, 1):
        order = sorted(q, key=lambda x: C.sha(f"cause0-order:{r['id']}:{x[0]}"))
        tabs = [("After your move", sans(r["fen"], [r["played"], *r["f"]["line"]])), ("The better move", sans(r["fen"], [r["best"], *r["f"]["bline"]]))]
        n = str(i)
        data.append({"n": n, "move": tabs[0][1]["sans"][0], "flipped": " b " in r["fen"], "lines": [{"name": a, **x} for a, x in tabs], "arrows": [], "squares": []})
        key.append({"n": n, "game": r["key"], "ply": r["ply"], "label": r["label"], "picked": "ABCD"[[x[0] for x in order].index(J.name(best["t"]))], "change": J.name(best["t"]),
                    "closes": round(best["close"], 3), "margin": round(best["margin"], 3), "passed": rank < 2, "clear": rank == 0, "reasons": {"ABCD"[k]: x[1] for k, x in enumerate(order)}})
        body.append(card(n, data[-1]["move"], r["label"], tabs[1][1]["sans"][0], [x[1] for x in order], [a for a, _ in tabs]))
    text = page(data, body)
    OUT.write_text(text)
    (READS / "CAUSE-0-pick.key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n")
    (C.SCRATCH / "pick.set.txt").write_text("".join(f"{k['n']}\t{k['game']}\t{k['ply']}\t{k['change']}\t{'passed' if k['passed'] else 'filled'}\n" for k in key))
    FR.draw([(k["game"], k["ply"]) for k in key])
    for k, (_, _, r, _, _) in zip(key, got):
        print(k["n"], k["game"], k["ply"], r["phase"], "picked", k["picked"], k["change"], k["closes"], k["margin"], "passed" if k["passed"] else "filled")
        print("   ", C.line_san(r["fen"], [r["played"], *r["f"]["line"]]), "| better", C.line_san(r["fen"], [r["best"], *r["f"]["bline"]]))
        for a, s in k["reasons"].items():
            print("   ", a, s)
    print(len(pool), "in the pool;", len(text), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
