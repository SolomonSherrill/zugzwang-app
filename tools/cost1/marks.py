"""COST-1 E: the markers' sample, their batches and their tally (EXPLANATIONS.md "COST-1", P10). No engine.

    python tools/cost1/marks.py draw .work/cost1/items.jsonl [--exclude set.txt ...] > review/scratch/cost1/marks.set.txt
    python tools/cost1/marks.py tally review/scratch/cost1/marks.set.txt .work/cost1/marks/ > review/scratch/cost1/marks.out

draw: half B; one item per game across the whole set; items ordered by sha1("cost1-item:" + game id + ply + kind); mistakes 40 per
phase (opening, middlegame, endgame), plus 10 good moves and 10 missed chances (phases mixed); only items COST-1 says something on.
It writes the items, blind keys and four batches to .work/cost1/marks/ (batch<k>.md) and prints the set (key, platform game id,
ply, kind, phase).
tally: two markers per item (answers_b<k>_m<j>.txt; a third, answers_third*.txt, where they differ on true / partly / false or
on "says why it matters"); the majority of three decides, three different answers count as partly. True per phase and over the 20,
with the Wilson 95% interval; "says why it matters" beside it.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost1 import cards as CA  # noqa: E402
from tools.cost1 import common as C  # noqa: E402

PHASES = ("opening", "middlegame", "endgame")
MARKS = C.DATA / "marks"
BATCHES = 4


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def numbered(fen: str, ucis: list[str], limit: int = 24) -> str:
    b = chess.Board(fen)
    out = []
    for i, u in enumerate(ucis[:limit]):
        m = chess.Move.from_uci(u)
        n = b.fullmove_number
        san = b.san(m)
        out.append(f"{n}. {san}" if b.turn == chess.WHITE else (f"{n}... {san}" if i == 0 else san))
        b.push(m)
    return " ".join(out) + (" …" if len(ucis) > limit else "")


def end_words(ln: dict) -> str:
    e = ln["end"]
    if e["how"] is None:
        return "not read (no event needed it)"
    if e["how"] == "board":
        return "read off the board (mate or stalemate)"
    sc = e["sc"]
    side = "White" if ln["x"] == "white" else "Black"
    s = ("mate for " + side) if sc >= 1e8 else (("mate against " + side) if sc <= -1e8 else f"{sc:+.2f} for {side}")
    return f"Stockfish 18 at depth {e['depth']} on the line's last position: {s}"


ROLES = {"M": ("punish", "missed"), "C": ("missed",), "G": ("own",)}
ROLE_WORDS = {"punish": "the punishment: the move played, then the engine's best line for the other side",
              "missed": "the line he missed: the engine's best line before the move", "own": "the move's own line"}


def item_text(key: str, it: dict, kind: str) -> str:
    b = chess.Board(it["fen"])
    lines = [f"### {key}", f"Position before the move (FEN): {it['fen']}", "", "```", str(b), "```",
             f"{'White' if b.turn else 'Black'} to move. The player's move: {CA.move_label(it['fen'], it['uci'])} "
             f"(labelled {it['label']}). Kind: {dict(M='a mistake', C='a missed chance', G='a good move')[kind]}."]
    if kind != "G" and it.get("prev_uci"):
        lines.append(f"The opponent's move before it: {CA.move_label(it['prev_fen'], it['prev_uci'])} (labelled {it['prev_label']}).")
    lines.append(f"Today's card: {it.get('today') or '(none)'}")
    lines.append(f"NEW SENTENCE(S): {' '.join(CA.new_sentences(it, kind))}")
    for r in ROLES[kind]:
        ln = it["lines"].get(r)
        if ln is None:
            continue
        lines.append(f"- {ROLE_WORDS[r]} ({'the player' if ln['x'] == ('white' if b.turn else 'black') else 'the opponent'}'s "
                     f"line): {numbered(ln['root'], ln['ucis'])}")
        lines.append(f"  its end: {end_words(ln)}")
    return "\n".join(lines) + "\n"


def draw(items: list[dict], exclude: set[tuple[str, int]], exclude_games: set[str],
         kinds: str = "MGC") -> list[tuple[str, dict, str]]:
    cands = []
    for it in items:
        if it["half"] != 1 or (it["key"], it["ply"]) in exclude or it["key"] in exclude_games:
            continue
        for k in it["kinds"]:
            if k == "M" and it.get("m_kind") == "explained":
                continue
            if CA.new_sentences(it, k):
                cands.append((C.item_order(it["key"], it["ply"], k), k, it))
    cands.sort(key=lambda x: x[0])
    want = {("M", ph): 40 for ph in PHASES} if "M" in kinds else {}
    if "G" in kinds:
        want[("G", None)] = 10
    if "C" in kinds:
        want[("C", None)] = 10
    have = Counter()
    used = set()
    out = []
    for _o, k, it in cands:
        slot = (k, it["phase"]) if k == "M" else (k, None)
        if have[slot] >= want.get(slot, 0) or it["key"] in used:
            continue
        have[slot] += 1
        used.add(it["key"])
        out.append((k, it, it["phase"]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("draw", "tally"))
    ap.add_argument("path")
    ap.add_argument("answers", nargs="?")
    ap.add_argument("--exclude", action="append", default=[])
    ap.add_argument("--tag", default="")
    ap.add_argument("--kinds", default="MGC", help="the sets drawn (E: a fresh sample only for a set below the bar)")
    a = ap.parse_args()
    if a.cmd == "draw":
        items = [json.loads(line) for line in open(a.path)]
        excl, games = set(), set()
        for p in a.exclude:                                         # R2: --exclude the R1 set and F's read set
            for line in open(p):
                m = re.match(r"^\S+ (\S+) ply (\d+)", line)
                if m:
                    excl.add((m.group(1), int(m.group(2))))
                    games.add(m.group(1))
        got = draw(items, excl, games, a.kinds)
        d = MARKS / a.tag if a.tag else MARKS
        d.mkdir(parents=True, exist_ok=True)
        keyed = []
        for i, (k, it, ph) in enumerate(got):
            key = f"{a.tag or 'R1'}-{i + 1:03d}"
            keyed.append((key, k, it, ph))
        json.dump([{"key": key, "kind": k, "game": it["key"], "ply": it["ply"], "phase": ph, "sentence": CA.new_sentences(it, k),
                    "today": it.get("today")} for key, k, it, ph in keyed], open(d / "keys.json", "w"), indent=1)
        for b in range(BATCHES):
            part = [x for j, x in enumerate(keyed) if j % BATCHES == b]
            (d / f"batch{b + 1}.md").write_text("\n".join(item_text(key, it, k) for key, k, it, _ph in part))
        print(f"# COST-1 E: the markers' set (half B, one item per game, seed order sha1(\"cost1-item:\" + game + ply + kind)); "
              f"{len(keyed)} items: " + ", ".join(f"{k} {ph or 'mixed'} {n}" for (k, ph), n in
                                                  sorted(Counter((k, ph if k == 'M' else None) for _key, k, _it, ph in keyed).items(),
                                                         key=str)))
        for key, k, it, ph in keyed:
            print(f"{key} {it['key']} ply {it['ply']} {k} {ph}")
        return 0
    # tally
    return tally(Path(a.path), Path(a.answers))


ANS = re.compile(r"^\s*([A-Z0-9]+-\d{3})\s*\|\s*(true|partly|false)\s*\|\s*(yes|no)\s*\|?(.*)$", re.I)


def read_answers(p: Path) -> dict:
    out = {}
    for line in p.read_text().splitlines():
        m = ANS.match(line)
        if m:
            out[m.group(1)] = (m.group(2).lower(), m.group(3).lower(), m.group(4).strip())
    return out


def tally(set_path: Path, d: Path) -> int:
    rows = []
    for line in set_path.read_text().splitlines():
        m = re.match(r"^(\S+-\d{3}) (\S+) ply (\d+) (\S) (\S+)$", line)
        if m:
            rows.append((m.group(1), m.group(2), int(m.group(3)), m.group(4), m.group(5)))
    two = defaultdict(list)
    for p in sorted(d.glob("answers_b*_m*.txt")):
        for k, v in read_answers(p).items():
            two[k].append(v)
    third = {}
    for p in sorted(d.glob("answers_third*.txt")):
        third.update(read_answers(p))
    final = {}
    disagree = []
    missing = []
    for key, *_ in rows:
        a = two.get(key, [])
        if len(a) < 2:
            missing.append(key)
            continue
        if a[0][0] == a[1][0] and a[0][1] == a[1][1]:
            final[key] = (a[0][0], a[0][1])
            continue
        disagree.append(key)
        t = third.get(key)
        if t is None:
            continue
        tv = [a[0][0], a[1][0], t[0]]
        c = Counter(tv).most_common(1)[0]
        verdict = c[0] if c[1] >= 2 else "partly"
        wv = Counter([a[0][1], a[1][1], t[1]]).most_common(1)[0][0]
        final[key] = (verdict, wv)
    print(f"# COST-1 E: the markers' tally over {set_path.name} (answers in {d})")
    print(f"items {len(rows)}; with two answers {len(rows) - len(missing)}; the two differ on {len(disagree)}; "
          f"a third answer on {sum(1 for k in disagree if k in third)}; decided {len(final)}")
    if missing:
        print("missing two answers: " + " ".join(missing))
    groups = [("M " + ph, [r for r in rows if r[3] == "M" and r[4] == ph]) for ph in PHASES]
    groups.append(("G and C together", [r for r in rows if r[3] in ("G", "C")]))
    groups.append(("G", [r for r in rows if r[3] == "G"]))
    groups.append(("C", [r for r in rows if r[3] == "C"]))
    groups = [(name, rs) for name, rs in groups if rs]           # R2 draws only the sets below the bar
    print()
    print("| set | items | true | partly | false | true share [Wilson 95%] | bar 0.90 | says why it matters (yes) |")
    print("|---|---|---|---|---|---|---|---|")
    for name, rs in groups:
        dec = [final[r[0]] for r in rs if r[0] in final]
        n = len(dec)
        t = sum(1 for v in dec if v[0] == "true")
        p = sum(1 for v in dec if v[0] == "partly")
        f = sum(1 for v in dec if v[0] == "false")
        y = sum(1 for v in dec if v[1] == "yes")
        lo, hi = wilson(t, n)
        bar = "" if name in ("G", "C") else ("met" if n and t / n >= 0.90 else "NOT met")
        print(f"| {name} | {n} | {t} | {p} | {f} | {t}/{n} = {t / n if n else 0:.3f} [{lo:.3f}, {hi:.3f}] | {bar} | {y}/{n} |")
    print()
    print("## Every item (key, platform game id, ply, kind, phase: marker 1, marker 2, third, decided)")
    for key, game, ply, kind, ph in rows:
        a = two.get(key, [])
        t = third.get(key)
        print(f"{key} {game} ply {ply} {kind} {ph}: " + "; ".join(f"{x[0]}/{x[1]}" + (f" ({x[2]})" if x[2] else "") for x in a)
              + (f"; third {t[0]}/{t[1]}" + (f" ({t[2]})" if t[2] else "") if t else "") + f" => {final.get(key)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
