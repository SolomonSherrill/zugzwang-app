"""COST-2 E: the markers' lesson, sample, batches and tally (EXPLANATIONS.md "COST-2", Q13). No engine.

    python tools/cost2/marks.py draw .work/cost2/items2.jsonl --tag R1 > review/scratch/cost2/marks.set.txt
    python tools/cost2/marks.py tally review/scratch/cost2/marks.set.txt .work/cost2/marks/R1 > review/scratch/cost2/marks.out

draw: half B; games no COST-1 marker item or read came from (Q1), nor --exclude's; one item per game across the whole set; items
ordered by sha1("cost2-item:" + game id + ply + kind); M 40 per phase, G 10, C 10, L 40, each with a COST-2 sentence (L: a line).
It writes the lesson (lesson.md: his 20 COST-1 cards with his answers and notes, the rulings, the glossary), the items and their keys,
and batches of at most 36 to .work/cost2/marks/<tag>/, and prints the set (key, platform game id, ply, kind, phase).
tally: two markers per item (answers_b<k>_m<j>.txt; a third, answers_third*.txt, where they differ on true / partly / false or on the
real reason); the majority of three decides, three different answers count as partly. True per set with the Wilson 95% interval; the
real reason beside it.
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

from tools.cost1 import cards as CA1  # noqa: E402
from tools.cost1 import marks as MK1  # noqa: E402
from tools.cost2 import cards as CA  # noqa: E402
from tools.cost2 import common as C  # noqa: E402

PHASES = ("opening", "middlegame", "endgame")
MARKS = C.DATA / "marks"
BATCH = 36
WANT = {("M", "opening"): 40, ("M", "middlegame"): 40, ("M", "endgame"): 40, ("G", None): 10, ("C", None): 10, ("L", None): 40}
KIND_WORDS = {"M": "a mistake of his", "C": "a missed chance (the opponent's move before it was a mistake or blunder)",
              "G": "a good move of his", "L": "a bad move of his (inaccuracy, mistake, miss or blunder): the line under the move"}
ROLE_WORDS = {"punish": "the punishment: his move, then the engine's best line for both sides",
              "missed": "the line he missed: the engine's best line from the position before his move",
              "own": "his move's own line: the engine's best line for both sides"}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    return MK1.wilson(k, n, z)


def new_text(it: dict, kind: str) -> str | None:
    if kind == "L":
        return CA.good_bad(it)[0]
    s = CA.new_sentences(it, kind)
    return " ".join(s) if s else None


def end_words(lj: dict, key: str) -> str:
    v = lj.get(key)
    if v is None:
        return "not read"
    side = "White" if lj["x"] == "white" else "Black"
    if v >= 1e8:
        return "mate for " + side
    if v <= -1e8:
        return "mate against " + side
    return f"{v:+.2f} for {side}"


def item_text(key: str, it: dict, kind: str) -> str:
    b = chess.Board(it["fen"])
    out = [f"### {key}", f"Position before the move (FEN): {it['fen']}", "", "```", str(b), "```",
           f"{'White' if b.turn else 'Black'} to move (the player is {'White' if b.turn else 'Black'}). The player's move: "
           f"{CA1.move_label(it['fen'], it['uci'])} (labelled {it['label']}). Kind: {KIND_WORDS[kind]}. Phase: {it['phase']}."]
    if kind == "C" or ("C" in it["kinds"] and kind == "M"):
        out.append(f"The opponent's move before it: {CA1.move_label(it['prev_fen'], it['prev_uci'])} (labelled {it['prev_label']}).")
    out.append(f"Today's card: {it.get('today') or '(none)'}")
    if kind == "L":
        out.append(f"Today's line under the move: {it.get('today_line') or '(none: the app hides it on mistakes, misses and blunders)'}")
        out.append(f"NEW LINE: {new_text(it, kind)}")
    else:
        out.append(f"NEW SENTENCE(S): {new_text(it, kind)}")
    roles = ("own",) if kind == "G" else ("punish", "missed")
    for r in roles:
        lj = it["lines"].get(r)
        if lj is None:
            continue
        out.append(f"- {ROLE_WORDS[r]}: {MK1.numbered(lj['root'], lj['ucis'], 30)}")
        out.append(f"  its end (Stockfish 18, read before this round): depth 18 {end_words(lj, 'sc')}"
                   + (f"; depth 22 {end_words(lj, 'stable')}" if lj.get("stable") is not None else ""))
    sb, sa = it["score_before"], it["score_after"]
    fmt = lambda p: (f"mate in {p[1]}" if p[1] is not None else f"{(p[0] or 0) / 100:+.2f}") + " for the player"  # noqa: E731
    out.append(f"The app's stored score: before the move {fmt(sb)}, after it {fmt(sa)}.")
    return "\n".join(out) + "\n"


def draw(items: list[dict], excl_games: set[str], want=WANT) -> list[tuple[str, dict]]:
    cands = []
    for it in items:
        if it["half"] != 1 or it["key"] in excl_games:
            continue
        for k in it["kinds"]:
            if k == "M" and it.get("m_kind") == "explained":
                continue
            slot = (k, it["phase"]) if k == "M" else (k, None)
            if slot not in want:
                continue
            cands.append((C.item_order(it["key"], it["ply"], k), k, it))
    cands.sort(key=lambda x: x[0])
    have, used, out = Counter(), set(), []
    for _o, k, it in cands:
        slot = (k, it["phase"]) if k == "M" else (k, None)
        if have[slot] >= want[slot] or it["key"] in used:
            continue
        if not new_text(it, k):
            continue
        have[slot] += 1
        used.add(it["key"])
        out.append((k, it))
    return out


LESSON_HEAD = """# Your lesson before marking (COST-2)

You will judge short explanations of chess moves from one player's games ("he", "the player"). First learn what **he** counts as a
good explanation: below are 20 explanations from an earlier round (COST-1) with his own answers. "true" is whether the sentence is
right; "better" whether it beats the app's older card; his notes say why. Read every note.

What his notes teach (the rulings drawn from them, which the new sentences try to follow):
- **The horizon.** Name what happens within about 3-5 moves. Further only when the line is forcing (checks, captures, threats that must
  be met), "a good use of a 5 move sequence due to it being forcing". Far-off quiet consequences are not the reason; at most a forecast
  ("leaves you clearly worse").
- **The immediate tactic first.** If a fork, pin, skewer, discovered attack, loose piece or mating pattern decides it, that is the reason
  ("black wins a rook for the bishop 1 move later on 11. Bxf1, after skewering the queen and rook").
- **Cause, not consequence.** The sentence must name what *this* move allows that the best move would not; a loss coming anyway (a piece
  pinned the whole time, a pawn lost either way) is not this move's fault; the right move in the line gets the blame ("bishop takes d6
  didn't let black play rxd5, bxe7 did").
- **Not what the score already shows, and no bare mate threat** that is neither immediate nor forcing (the sentences now name no mate
  threat as the reason; a mate itself is still named, and the first half of a good-and-bad line may say "threatens mate in one").

His COST-1 answers (the card he read, his answers, his note):

"""

GLOSSARY = """
## Glossary: what the new sentences' words mean (as the code makes them)

- "X lets {side} …": after the player's move X, the engine's best line for both sides (the punishment) does this.
- "Instead, B …" / "B was better: it …": B is the engine's best move from the position before; the clause is what its line does.
- "Their M was a mistake: B would have …": the opponent's previous move was bad; B, the best reply, and what its line does.
- "a move later", "k moves later": counted in moves of the side that gains, before the move in brackets; "at once": that side's
  first move in the line does it. The move in brackets is the capture that completes the gain: that side's last capture not answered by
  a capture of the same value.
- "win {pieces}" / "you lose {pieces}": the material that side ends up with against the line's start, counted at the line's cut (the
  exchange on the last capture's square played out), the pieces named by which captures were not answered by a capture of the same value;
  an immediate recapture on the same square is paired first; "a rook for the bishop" = took a rook, gave a bishop. Said only when the
  engine's score at the line's end still shows the gain, the whole line does not give it back, and (on a bad move) the best line does not
  win that side material too.
- "fork / skewer / pin / uncover an attack / discovered check / take your loose piece / mate on the back rank / smothered mate": found by
  the app's own tactic detectors within five half-moves from that side's first move in the line, said with what it wins (a gain at or after
  the tactic's move, within two of that side's moves).
- "trade(s) queens into an ending {side} wins": both queens come off for each other; "wins" only where the end score is +2.00 or more;
  not said beside material won (the material is the reason).
- "trap(s) the {piece} on {square} and win(s) it": the piece has no safe square and is then taken.
- "leaves you clearly worse / better by the line's end": the engine's deeper score at the line's end is 2.00 or more against / for you,
  where the stored score at the move did not already say so.
- The good-and-bad line (kind L): "{move} {what the move does}, but {its cost}", or the cost alone (where the move does nothing
  concrete worth saying, or what it does contradicts the cost). What the move does drops its clauses that begin with a positional
  phrase on a fixed list (aims, opens, closes, takes safe squares, loosens, splits, doubles, leaves your …: `cards._POSITIONAL`) and keeps the
  rest, so some positional clauses not on the list stay (a backward pawn, space in the centre, a hemmed-in piece). The cost is the
  punishment's first event other than a mate threat (a loss, a trap, a lost ending, a promotion, a mate, or the immediate tactic with what
  it wins), said even where today's card says it; else "misses B, which …": the best move B and what
  its line does; else the forecast. With no cost there is no line.
- Lines are shown whole; a sentence names events only up to five moves (ten half-moves) into the line, or further while every move of the
  side that gains is forcing.

## What to answer, for each item

`KEY | true | yes | note` — one line per item, in a file you are told to write:
- **true / partly / false**: is every claim in the NEW sentence or line true of the line shown? partly: true in the main but one claim
  wrong or misleading (a wrong piece, a wrong move named, a wrong count).
- **yes / no**: is it **the real reason**, as he would count it from the lesson: the immediate cause of the move's cost or worth, within a
  few moves or forcing, caused by this move, not what the score already shows? For L, judge the whole line: does it say what is good and
  what is bad, and is the bad the real reason?
- a short note, especially on partly, false and no.

Judge from the boards and lines given: you may replay the moves with python-chess. **Do NOT run a chess engine** (no Stockfish, no
engine of any kind). No database, nothing written anywhere but your own scratch folder.
"""


def lesson() -> str:
    tsv = (C.MAIN / ".work" / "design" / "reads" / "COST-1-owner-read.tsv").read_text().strip().splitlines()[1:]
    md = (C.ROOT / "review" / "reads" / "COST-1-read.md").read_text().splitlines()
    rows = [line.split(" | ") for line in md if re.match(r"^\| \d+ \|", line)]
    out = [LESSON_HEAD]
    for t, r in zip(tsv, rows):
        h = t.split("\t") + ["", "", "", ""]
        mv = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", r[1])
        out.append(f"{h[0]}. {mv} — {r[2]}, {r[3]}. The COST-1 card: {r[5]}\n   His answers: true **{h[1]}**, better "
                   f"**{h[2]}**. His note: {h[3] or '(none)'}\n")
    return "\n".join(out) + GLOSSARY


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("draw", "tally"))
    ap.add_argument("path")
    ap.add_argument("answers", nargs="?")
    ap.add_argument("--exclude", action="append", default=[])
    ap.add_argument("--tag", default="R1")
    ap.add_argument("--sets", default="M,G,C,L", help="the sets drawn (a fresh sample only for a set below the bar)")
    a = ap.parse_args()
    if a.cmd == "tally":
        return tally(Path(a.path), Path(a.answers))
    items = [json.loads(line) for line in open(a.path)]
    excl = set(C.cost1_games())
    for p in a.exclude:
        for line in open(p):
            m = re.match(r"^\S+ (\S+) ply \d+ ", line)
            if m and not line.startswith("#"):
                excl.add(m.group(1))
    sets = set(a.sets.split(","))
    want = {k: v for k, v in WANT.items() if k[0] in sets or f"{k[0]} {k[1]}" in sets}
    got = draw(items, excl, want)
    d = MARKS / a.tag
    d.mkdir(parents=True, exist_ok=True)
    (d / "lesson.md").write_text(lesson())
    keyed = [(f"{a.tag}-{i + 1:03d}", k, it) for i, (k, it) in enumerate(got)]
    json.dump([{"key": key, "kind": k, "game": it["key"], "ply": it["ply"], "phase": it["phase"], "new": new_text(it, k),
                "today": it.get("today")} for key, k, it in keyed], open(d / "keys.json", "w"), indent=1)
    nb = max(1, math.ceil(len(keyed) / BATCH))
    for b in range(nb):
        part = [x for j, x in enumerate(keyed) if j % nb == b]
        (d / f"batch{b + 1}.md").write_text("\n".join(item_text(key, it, k) for key, k, it in part))
    print(f"# COST-2 E: the markers' set {a.tag} (half B, unseen games, one item per game, order sha1(\"cost2-item:\" + game + ply + "
          f"kind)); {len(keyed)} items in {nb} batches: " + ", ".join(f"{k} {ph or 'mixed'} {n}" for (k, ph), n in sorted(
              Counter((k, it["phase"] if k == "M" else None) for _key, k, it in keyed).items(), key=str)))
    for key, k, it in keyed:
        print(f"{key} {it['key']} ply {it['ply']} {k} {it['phase']}")
    return 0


ANS = re.compile(r"^\s*\W*([A-Z0-9]+-\d{3})\W*\s*\|\s*(true|partly|false)\s*\|\s*(yes|no)\s*\|?(.*)$", re.I)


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
    final, disagree, missing = {}, [], []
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
        c = Counter([a[0][0], a[1][0], t[0]]).most_common(1)[0]
        verdict = c[0] if c[1] >= 2 else "partly"
        final[key] = (verdict, Counter([a[0][1], a[1][1], t[1]]).most_common(1)[0][0])
    print(f"# COST-2 E: the markers' tally over {set_path.name} (answers in {d})")
    print(f"items {len(rows)}; with two answers {len(rows) - len(missing)}; the two differ on {len(disagree)}; "
          f"a third answer on {sum(1 for k in disagree if k in third)}; decided {len(final)}")
    if missing:
        print("missing two answers: " + " ".join(missing))
    groups = [("M " + ph, [r for r in rows if r[3] == "M" and r[4] == ph]) for ph in PHASES]
    groups += [("G and C together", [r for r in rows if r[3] in ("G", "C")]), ("G", [r for r in rows if r[3] == "G"]),
               ("C", [r for r in rows if r[3] == "C"]), ("L", [r for r in rows if r[3] == "L"])]
    groups = [(n, rs) for n, rs in groups if rs]
    print()
    print("| set | items | true | partly | false | true share [Wilson 95%] | bar 0.90 | the real reason (yes) [Wilson 95%] |")
    print("|---|---|---|---|---|---|---|---|")
    for name, rs in groups:
        dec = [final[r[0]] for r in rs if r[0] in final]
        n = len(dec)
        t = sum(1 for v in dec if v[0] == "true")
        p = sum(1 for v in dec if v[0] == "partly")
        f = sum(1 for v in dec if v[0] == "false")
        y = sum(1 for v in dec if v[1] == "yes")
        lo, hi = wilson(t, n)
        ylo, yhi = wilson(y, n)
        bar = "" if name in ("G", "C") else ("met" if n and t / n >= 0.90 else "NOT met")
        print(f"| {name} | {n} | {t} | {p} | {f} | {t}/{n} = {t / n if n else 0:.3f} [{lo:.3f}, {hi:.3f}] | {bar} | "
              f"{y}/{n} = {y / n if n else 0:.3f} [{ylo:.3f}, {yhi:.3f}] |")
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
