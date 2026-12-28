"""SHIP-2 G: his read, one self-contained page for his phone in the shape of READS-2026-12-27.html, and its key apart. No engine; nothing is published.

    python tools/ship2/read_page.py CARDS COST        # .work/design/reads/SHIP-2-read.html and SHIP-2-read.key.json

16 of his own moves on half B by seed, none in an earlier round, check or read (by game and ply, and by position in the read pages): 4 of B (the gain's
move named), 4 of C (the whole card with a text of the cost), 3 of D (the cost's arrows drawn), 3 of F (brilliants by M or X), 2 of E (a lost piece in the new words)."""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402

from tools.ship2 import common as S2  # noqa: E402
from tools.ship2 import cost as CO  # noqa: E402
from tools.ship2 import marks as MK  # noqa: E402

READS = MK.READS
OUT = READS / "SHIP-2-read.html"
SECTIONS = {
    "B": ("The move that wins it", "Your mistakes. The sentence used to count to a far-off move; now it names the move that wins the piece, or says nothing."),
    "C": ("What your move allowed", "The whole card as the app shows it: the sentence, and the line under the move where there is one."),
    "D": ("Arrows on the board", "Red arrow: the reply. Green arrow: the move you missed. Red squares: what is hit or won."),
    "F": ("Why a move is brilliant", "Brilliant moves from other players' games (you have seen all your own). The red square is the piece left hanging or given up; the green arrow is the mate."),
    "E": ("A piece lost, in plain words", "The same facts as before, said shorter: whose piece, and the move that takes it."),
}
COLOUR = {"red": "#E5484D", "green": "#26C2A3", "yellow": "#E6A23C"}


def sans(fen: str, ucis: list[str], n: int = 12) -> dict:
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


def cost_marks(m: dict | None) -> dict:
    m = m or {}
    a = ([[*m["reply"], "red", 0]] if m.get("reply") else []) + ([[*m["missed"], "green", 0]] if m.get("missed") else []) + [[x, y, "yellow", 1] for x, y in m.get("check") or []]
    return {"arrows": a, "squares": [[s, "red"] for s in m.get("red") or []] + ([[m["yellow"], "yellow"]] if m.get("yellow") else [])}


def card_marks(ms: list | None) -> dict:
    here = [m for m in ms or [] if (m.get("position") or "after") == "after" and not m.get("step")]
    return {"arrows": [[m["from"], m["to"], m["color"], int(bool(m.get("dashed")))] for m in here if m["kind"] == "arrow"],
            "squares": [[m["sq"], m["color"]] for m in here if m["kind"] == "square"]}


def app_marks(r: dict) -> dict:
    """The marks the app draws for the card's own sentence, after the move (the study keeps only their number)."""
    from tools.why0 import common as W
    from zugzwang.core.card import build_card
    from zugzwang.core.compose import explain_ply_full
    from zugzwang.core.explain import stored_ply_row
    global RUNS
    RUNS = RUNS or {str(x[2]): x for x in W.owner_runs(S2.C.COPY)}
    g = W.owner_game(RUNS[r["key"]], S2.C.COPY)
    rows = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": None} for m in g.plies}
    card = build_card(rows, r["ply"], g.player, explain_ply_full(rows, r["ply"], g.player, final_lines=g.final_lines), depth=14, final_lines=g.final_lines)
    assert card and card["sentence"] == (r["card"] if "card" in r else r["today"]), (r["key"], r["ply"], card and card["sentence"])
    return card_marks(card["marks"])


def joined(a: dict, b: dict) -> dict:
    """Today's marks and the cost's, one arrow for the same two squares (costModel.ts `joined`)."""
    have = [{x[0], x[1]} for x in a["arrows"]]
    return {"arrows": a["arrows"] + [x for x in b["arrows"] if {x[0], x[1]} not in have], "squares": a["squares"] + [s for s in b["squares"] if s[0] not in [q[0] for q in a["squares"]]]}


RUNS: dict = {}


def card_html(n: str, move: str, label: str, first: str | None, line: str | None, tabs: list[str]) -> str:
    say = (f"<p class=\"say now\">{html.escape(first)}</p>" if first else "") + (f"<p class=\"say\">{html.escape(line)}</p>" if line else "")
    return f"""<section class="card" id="c{n}" data-n="{n}"><header><span class="num">{n}</span><span class="mv">{html.escape(move)}</span><span class="tag">{label}</span></header>{say}<div class="body"><div class="bwrap"><div class="board"></div><div class="ctl"><button class="first" aria-label="start">⏮</button><button class="prev" aria-label="back">◀</button><span class="step"></span><button class="next" aria-label="forward">▶</button><button class="last" aria-label="end">⏭</button></div></div><div class="side"><div class="tabs">{''.join(f'<button>{html.escape(a)}</button>' for a in tabs)}</div><div class="moves"></div></div></div><div class="verdict"><button data-v="show it" data-c="g">Show it</button><button data-v="not worth showing" data-c="y">Not worth showing</button><button data-v="wrong" data-c="r">Wrong</button><input type="text" placeholder="Note (optional)" maxlength="300" aria-label="Note"></div></section>"""


def page(data: list[dict], body: list[str]) -> str:
    """read_template.html (the head and script of READS-2026-12-27.html with this read's marks drawn; committed since DESIGN-1b C) with the cards in it."""
    t = (Path(__file__).parent / "read_template.html").read_text()
    return t.replace("@@N@@", str(len(data))).replace("@@CARDS@@", "\n".join(body)).replace("@@DATA@@", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))


def main() -> int:
    cards, cost = sys.argv[1:3]
    for old in (OUT, READS / "SHIP-2-read.key.json"):          # its own last draft is no read of his
        old.unlink(missing_ok=True)
    pages = "\n".join(p.read_text(errors="ignore") for p in READS.glob("*.html") if p != OUT)
    checks = "\n".join(p.read_text() for p in S2.SCRATCH.glob("check-*.md"))
    read = lambda r: " ".join(r["fen"].split()[:2]) in pages or r["key"] in checks            # noqa: E731
    rows = {(r["key"], r["ply"]): r for r in S2.rows(cards) if r["corpus"] == "his"}
    R = [r for r in rows.values() if r["half"] == "B" and r["whose"] == "his" and r["card"] and r["label"] in ("mistake", "blunder", "miss", "inaccuracy")]
    R = [r for r in MK.fresh(R, "read") if not read(r)]
    P = [r for r in CO.out_rows(cost) if (r["key"], r["ply"]) in rows and rows[r["key"], r["ply"]]["whose"] == "his" and (r["sentence"] or r["line"])]
    P = [r for r in MK.fresh(P, "read") if not read(r)]
    said = {(r["key"], r["ply"]): r for r in P}
    used: set = set()

    def take(pool, n, sec, ok=lambda r: True):
        got, games = [], {k for k, _ in used}
        for r in sorted(pool, key=lambda r: S2.order("read", sec, r["key"], r["ply"])):
            if len(got) < n and r["key"] not in games and ok(r):
                got.append(r)
                games.add(r["key"])
                used.add((r["key"], r["ply"]))
        return got
    brilliant = [json.loads(x) for x in open(S2.DATA / "brilliants.jsonl")]
    # every one of his own stood in a read of the brilliants (BRIL-5, BRIL-6): BRIL-6's fresh moves, from strong players' games on Lichess, instead
    F = [r for r in MK.fresh([r for r in brilliant if r["now"] and r["now"] != r["was"] and r["who"] in ("his", "fresh")], "read") if not read(r)]
    alone = lambda r: (r["key"], r["ply"]) not in said                                        # noqa: E731
    pick = {
        "F": take([r for r in F if " is mate" in r["now"]], 2, "F") + take([r for r in F if " and threatens " in r["now"]], 1, "Ft"),
        "D": take([r for r in P if (r["marks"] or {}).get("reply")], 2, "D") + take([r for r in P if (r["marks"] or {}).get("missed")], 1, "Dm"),
        "C": take([r for r in P if r["today"] and not r["instead"]], 2, "C") + take([r for r in P if r["sentence"]], 2, "Cs"),
        "B": take([r for r in R if MK.group(r) == "soon" and alone(r)], 4, "B"),
        "E": take([r for r in R if MK.group(r) in ("plain", "reworded") and alone(r) and (" for " in r["card"] or " only " in r["card"])], 1, "Ef")
        + take([r for r in R if MK.group(r) in ("plain", "reworded") and alone(r)], 1, "E"),
    }
    data, key, body = [], [], []
    for sec, (title, lead) in SECTIONS.items():
        body.append(f"<h2>{html.escape(title)}</h2><p class=\"lead\">{html.escape(lead)}</p>")
        for i, r in enumerate(pick[sec], 1):
            uci = r.get("uci") or r["played"]
            first, line, marks = r["card"] if "card" in r else r.get("now"), None, None
            if sec in "CD":
                first, line = CO.shown(r)
                marks = cost_marks(r["marks"])
                if r["today"] and not r["instead"]:
                    marks = joined(app_marks(r), marks)
            elif sec == "F":
                marks = card_marks(r["marks"])
            else:
                marks = app_marks(r)
            after = r["reply"] if sec == "F" else r["after"]
            tabs = [("After the move", sans(r["fen"], [uci, *after]))]
            if sec == "F":
                b = chess.Board(r["fen"])
                b.push_uci(uci)
                m = re.search(r"if \d+\.+(\S+?), (\S+) is mate", first)
                if m:
                    c = b.push_san(m[1])
                    tabs.insert(0, ("If the piece is taken", sans(r["fen"], [uci, c.uci(), b.parse_san(m[2]).uci()])))
            else:
                tabs.append(("The better move", sans(r["fen"], r["pv"])))
            label = "brilliant" if sec == "F" else r["label"]
            n = f"{sec}{i}"
            data.append({"n": n, "move": tabs[0][1]["sans"][0], "flipped": " b " in r["fen"], "lines": [{"name": a, **x} for a, x in tabs], **(marks or {"arrows": [], "squares": []})})
            key.append({"n": n, "game": r["key"], "ply": r["ply"], "label": label, "card": first or None, "line": line, "marks": marks})
            body.append(card_html(n, data[-1]["move"], label, first, line, [a for a, _ in tabs]))
    OUT.write_text(page(data, body))
    (READS / "SHIP-2-read.key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n")
    S2.SCRATCH.joinpath("read.set.txt").write_text("".join(f"{k['n']}\t{k['game']}\t{k['ply']}\n" for k in key))
    for k in key:
        print(k["n"], k["game"], k["ply"], k["label"], "|", k["card"], "|", k["line"])
    print({a: len(b) for a, b in pick.items()}, OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
