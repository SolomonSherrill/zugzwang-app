"""STORY-0 F: his read, one self-contained page in the shape of SHIP-2-read.html, and its key apart. No engine; nothing is published.

    python tools/story0/read_page.py            # .work/design/reads/STORY-0-read.html and STORY-0-read.key.json

Ten of his games of half B, the newest that fit, two of a kind at most, none in a marker's pack, an earlier check or a read (T12, T13).
"Copy my answers" gives his answers back; those words also put this page in the gate's "reads" check (check_page below)."""
from __future__ import annotations

import html
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402

from tools.story0 import common as S  # noqa: E402
from tools.story0 import marks_story as MS  # noqa: E402

from zugzwang.core import story as ST  # noqa: E402

READS = S.MAIN / ".work" / "design" / "reads"
OUT = READS / "STORY-0-read.html"
KEY = READS / "STORY-0-read.key.json"
N, PER_KIND, BEFORE, AFTER = 10, 2, 1, 9


def line(g: S.Game, start: int, end: int) -> dict:
    """The game's own moves from *start* to *end*, a board after each."""
    b = chess.Board(g.plies[start].fen_before)
    out = {"sans": [], "fens": [b.fen()], "last": [[]]}
    for i in range(start, min(end, len(g.plies))):
        m = chess.Move.from_uci(g.plies[i].played_uci)
        out["sans"].append(ST.numbered(b, m) if b.turn or i == start else b.san(m))
        out["last"].append([chess.square_name(m.from_square), chess.square_name(m.to_square)])
        b.push(m)
        out["fens"].append(b.fen())
    return out


def graph(v: ST.View, moves: list[int], you: str) -> str:
    """White's winning chances over the game, his side up, the moves named marked."""
    pts = [(j, e[-1] if you == "white" else 1 - e[-1]) for j, e in enumerate(v.est) if e]
    x = lambda j: round(6 + 588 * j / max(1, v.n), 1)               # noqa: E731
    y = lambda p: round(6 + 88 * (1 - p), 1)                        # noqa: E731
    path = " ".join(f"{'L' if k else 'M'}{x(j)} {y(p)}" for k, (j, p) in enumerate(pts))
    at = dict(pts)
    dots = "".join(f'<line x1="{x(i + 1)}" x2="{x(i + 1)}" y1="6" y2="94" stroke="#7B7BF0" stroke-width="1" stroke-dasharray="3 3"/><circle cx="{x(i + 1)}" cy="{y(at.get(i + 1, 0.5))}" r="5" fill="#7B7BF0"/>' for i in moves)
    names = ", ".join(v.label(i) for i in moves)
    return (f'<svg class="graph" viewBox="0 0 600 100" preserveAspectRatio="none" role="img" aria-label="The evaluation over the game, up is good for you{"; marked: " + html.escape(names) if names else ""}">'
            f'<rect x="0" y="0" width="600" height="100" rx="4" fill="#18191C"/><line x1="6" x2="594" y1="50" y2="50" stroke="#3F4046"/><path d="{path}" fill="none" stroke="#E4E4E7" stroke-width="2" vector-effect="non-scaling-stroke"/>{dots}</svg>'
            f'<p class="cap">Up is good for you.{" Marked: " + html.escape(names) + "." if names else ""}</p>')


def card_html(n: int, foe: str, won: str, result: str, you: str, date: str, text: str, chart: str, tabs: list[str]) -> str:
    return f"""<section class="card" id="c{n}" data-n="{n}"><header><span class="num">{n}</span><span class="mv">{html.escape(foe)}</span><span class="tag">{won}, {result.replace('1/2-1/2', '½-½')}</span><span class="tag">you were {you.capitalize()}</span><span class="meta">{date}</span></header><p class="say now">{html.escape(text)}</p>{chart}<div class="body"><div class="bwrap"><div class="board"></div><div class="ctl"><button class="first" aria-label="start">⏮</button><button class="prev" aria-label="back">◀</button><span class="step"></span><button class="next" aria-label="forward">▶</button><button class="last" aria-label="end">⏭</button></div></div><div class="side"><div class="tabs">{''.join(f'<button>{html.escape(a)}</button>' for a in tabs)}</div><div class="moves"></div></div></div><div class="verdict"><button data-v="That's the story" data-c="g">That's the story</button><button data-v="Partly" data-c="y">Partly</button><button data-v="Not what decided it" data-c="r">Not what decided it</button><input type="text" placeholder="Note (optional)" maxlength="300" aria-label="Note"></div></section>"""


def page(data: list[dict], body: list[str]) -> str:
    """read_template.html (READS-2026-12-27.html's head and script, each board opening just after the move named) with the cards in it."""
    t = (Path(__file__).parent / "read_template.html").read_text(encoding="utf-8")
    return t.replace("@@N@@", str(len(data))).replace("@@CARDS@@", "\n".join(body)).replace("@@DATA@@", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))


def check_page(out: Path) -> dict:
    """The gate's "reads" check (tools/read_pages/build.py): the page from made-up games, and its controls."""
    b = chess.Board()
    ln = {"sans": [], "fens": [b.fen()], "last": [[]]}
    for u in ("e2e4", "e7e5", "g1f3", "b8c6"):
        m = chess.Move.from_uci(u)
        ln["sans"].append(ST.numbered(b, m) if b.turn else b.san(m))
        ln["last"].append([u[:2], u[2:4]])
        b.push(m)
        ln["fens"].append(b.fen())
    data = [{"n": str(n), "move": "A player, 2026-01-01", "flipped": n == 2, "lines": [{"name": "2.Nf3", "at": 3, **ln}]} for n in range(1, 4)]
    text = "A made-up story: it's \"quoted\", <b>marked</b> & long enough to wrap on a phone's screen."
    out.write_text(page(data, [card_html(n, "A player", "You won", "1-0", "white", "2026-01-01", text, "", ["2.Nf3"]) for n in range(1, 4)]), encoding="utf-8")
    return {"yes": '.verdict button[data-c="g"]', "no": '.verdict button[data-c="r"]', "note": ".verdict input[type=text]"}


def main() -> int:
    rows = sorted((r for r in MS.fresh_stories() if r["corpus"] == "his"), key=lambda r: (r["played_at"], r["key"]), reverse=True)
    mine = json.loads(KEY.read_text()) if KEY.exists() else []
    again = {k["game"] for k in mine}                                # its own last draft is no read of his
    if again:
        rows = [r for r in MS.fresh_stories(keep=again) if r["corpus"] == "his"]
        rows.sort(key=lambda r: (r["played_at"], r["key"]), reverse=True)
    per: Counter = Counter()
    pick = []
    for r in rows:
        if len(pick) < N and per[r["kind"]] < PER_KIND and (r["moves"] or r["kind"] != "under 20 moves"):
            per[r["kind"]] += 1
            pick.append(r)
    assert len(pick) == N and len(per) >= 5, (len(pick), per)
    data, key, body = [], [], []
    for n, r in enumerate(pick, 1):
        g = MS.his_game(r["key"])
        v = ST.View(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination)
        foe = g.black if g.you == "white" else g.white
        won = "Drawn" if v.winner is None else "You won" if v.winner == g.you else "You lost"
        tabs = [(v.label(i), line(g, max(0, i - BEFORE), i + AFTER), i - max(0, i - BEFORE) + 1) for i in r["moves"]] or [("The end", line(g, max(0, v.n - 8), v.n), 8)]
        data.append({"n": str(n), "move": f"{foe}, {r['played_at'][:10]}", "flipped": g.you == "black", "lines": [{"name": a, "at": k, **x} for a, x, k in tabs]})
        key.append({"n": n, "game": r["key"], "plies": r["moves"], "kind": r["kind"], "silent": r["silent"], "headline": r["headline"], "story": r["text"]})
        body.append(card_html(n, foe, won, g.result, g.you, r['played_at'][:10], r['text'], graph(v, r['moves'], g.you), [a for a, _, _ in tabs]))
    OUT.write_text(page(data, body))
    KEY.write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n")
    S.SCRATCH.joinpath("read.set.txt").write_text("".join(f"{k['n']}\t{k['game']}\t{','.join(map(str, k['plies']))}\n" for k in key))
    S.draw([(k["game"], q) for k in key for q in k["plies"] or [0]])
    for k in key:
        print(k["n"], k["game"], f"[{k['kind']}]", k["story"], "| headline:", k["headline"])
    print(dict(per), OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
