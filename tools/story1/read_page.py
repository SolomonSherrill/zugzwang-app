"""STORY-1 F: his read, one self-contained page in the shape of STORY-0-read.html, and its key apart. No engine; nothing is published.

    python tools/story1/read_page.py            # .work/design/reads/STORY-1-read.html and STORY-1-read.key.json

Five games of his last read, the text he saw above the new one, and five new that no marker, check or read saw (three set aside before the first round,
marks.py aside; two still fresh after the last), at least five characters among the ten and no opening twice. "Copy my answers" gives his answers back; those words also put this page in the gate's "reads" check (check_page below)."""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.story0 import read_page as R0  # noqa: E402
from tools.story1 import common as S  # noqa: E402
from tools.story1 import tell as T  # noqa: E402

from zugzwang.core import story as ST  # noqa: E402

OUT = R0.READS / "STORY-1-read.html"
KEY = R0.READS / "STORY-1-read.key.json"
LAST = R0.READS / "STORY-0-read.key.json"
PICK = S.DATA / "read.pick.json"                 # {"old": [the last read's numbers], "new": [games]}, chosen by hand
VERDICT = (("Describes the game", "g"), ("Partly", "y"), ("Doesn't", "r"))


def opening(text: str) -> str:
    """The first sentence without its moves, sides and numbers: how the text begins."""
    return re.sub(r"\b(?:White|Black|you|your)\b", "_", re.sub(r"\d+\.+\S+|\d+", "_", re.split(r"[.:,](?:\s|$)", text)[0]), flags=re.I)


def card_html(n: int, foe: str, won: str, result: str, you: str, date: str, old: str | None, text: str, chart: str, tabs: list[str]) -> str:
    x = R0.card_html(n, foe, won, result, you, date, "@@SAY@@", chart, tabs)
    say = f'<p class="say was"><b>What you read last time</b>{html.escape(old)}</p><p class="say now"><b>Now</b>{html.escape(text)}</p>' if old else f'<p class="say now">{html.escape(text)}</p>'
    x = x.replace('<p class="say now">@@SAY@@</p>', say)
    a, z = x.index('<div class="verdict">') + len('<div class="verdict">'), x.index('<input type="text"')
    return x[:a] + "".join(f'<button data-v="{html.escape(v)}" data-c="{c}">{html.escape(v)}</button>' for v, c in VERDICT) + x[z:]


def page(data: list[dict], body: list[str], old: int) -> str:
    t = (Path(__file__).parent / "read_template.html").read_text(encoding="utf-8")
    return (t.replace("@@N@@", str(len(data))).replace("@@OLD@@", {1: "one", 5: "five"}.get(old, str(old))).replace("@@CARDS@@", "\n".join(body))
            .replace("@@DATA@@", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))


def check_page(out: Path) -> dict:
    """The gate's "reads" check (tools/read_pages/build.py): the page from made-up games, and its controls."""
    b = ST.chess.Board()
    ln: dict = {"sans": [], "fens": [b.fen()], "last": [[]]}
    for u in ("e2e4", "e7e5", "g1f3", "b8c6"):
        m = ST.chess.Move.from_uci(u)
        ln["sans"].append(ST.numbered(b, m) if b.turn else b.san(m))
        ln["last"].append([u[:2], u[2:4]])
        b.push(m)
        ln["fens"].append(b.fen())
    data = [{"n": str(n), "move": "A player, 2026-01-01", "flipped": n == 2, "lines": [{"name": "2.Nf3", "at": 3, **ln}]} for n in range(1, 4)]
    text = "A made-up story: it's \"quoted\", <b>marked</b> & long enough to wrap on a phone's screen."
    out.write_text(page(data, [card_html(n, "A player", "You won", "1-0", "white", "2026-01-01", "What it said before." if n == 1 else None, text, "", ["2.Nf3"]) for n in range(1, 4)], 1), encoding="utf-8")
    return {"yes": '.verdict button[data-c="g"]', "no": '.verdict button[data-c="r"]', "note": ".verdict input[type=text]"}


def main() -> int:
    pick, last = json.loads(PICK.read_text()), {k["n"]: k for k in json.loads(LAST.read_text())}
    want = [(last[n]["game"], last[n]["story"]) for n in pick["old"]] + [(k, None) for k in pick["new"]]
    G = S.games([("his", k) for k, _ in want])
    data, key, body = [], [], []
    for n, (k, old) in enumerate(want, 1):
        g = G["his", k]
        r = T.tell(g)
        v = ST.View(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination)
        plies = sorted({q for _t, _f, q in r["clauses"] if q is not None and q < v.n and v.label(q) in r["text"]})
        foe = g.black if g.you == "white" else g.white
        won = "Drawn" if v.winner is None else "You won" if v.winner == g.you else "You lost"
        tabs = [(v.label(i), R0.line(g, max(0, i - R0.BEFORE), i + R0.AFTER), i - max(0, i - R0.BEFORE) + 1) for i in plies] or [("The end", R0.line(g, max(0, v.n - 8), v.n), 8)]
        data.append({"n": str(n), "move": f"{foe}, {r['played_at'][:10]}", "flipped": g.you == "black", "lines": [{"name": a, "at": q, **x} for a, x, q in tabs]})
        key.append({"n": n, "game": k, "plies": plies, "kinds": r["kinds"], "old": old, "story": r["text"], "opening": opening(r["text"])})
        body.append(card_html(n, foe, won, g.result, g.you, r["played_at"][:10], old, r["text"], R0.graph(v, plies, g.you), [a for a, _, _ in tabs]))
    for k in key:
        print(k["n"], k["game"], k["kinds"], k["story"], f"[{k['opening']}]")
    assert all(k["kinds"] for k in key) and len({k["kinds"][0] for k in key} | {x for k in key for x in k["kinds"]}) >= 5, "characters"
    assert len({k["opening"] for k in key}) == len(key), "an opening twice"
    OUT.write_text(page(data, body, len(pick["old"])), encoding="utf-8")
    KEY.write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    S.SCRATCH.joinpath("read.set.txt").write_text("".join(f"{k['n']}\t{k['game']}\t{','.join(map(str, k['plies']))}\n" for k in key))
    S.draw([(k["game"], q) for k in key for q in k["plies"] or [0]])
    print(OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
