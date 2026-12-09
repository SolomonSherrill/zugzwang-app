"""COST-4 D: the markers' lesson, sample, batches and tally (EXPLANATIONS.md "COST-4", V6). No engine.

    python tools/cost4/marks.py draw --tag R1 > review/scratch/cost4/marks.set.txt
    python tools/cost4/marks.py tally review/scratch/cost4/marks.set.txt .work/cost4/marks/R1 > review/scratch/cost4/marks.out

draw: half B; games no COST-1, COST-2 or COST-3 marker item or read card came from, nor COST-3's D items, nor an earlier COST-4 set
(common.seen_games; the checkers' files are not read: EXPLANATIONS.md "COST-4 D"); --fresh: no game of COST-4's sets and no move an
earlier round showed; one item per game across the whole set; items ordered by sha1("cost4-item:" + game id + ply + set); M middlegame
40, G 30, C 30, each with a COST-4 sentence. It writes the lesson (his COST-1 and COST-2 reads with every note, the rulings, this
round's fixes, the glossary), the items and their keys, and batches of at most 36 to .work/cost4/marks/<tag>/, and prints the set.
tally: two markers per item, a third where they differ on true / partly / false or on the real reason; the majority of three decides,
three different answers count as partly. Per set: true and "the real reason" with Wilson 95% intervals; bars 0.90 and 0.80.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from tools.cost4 import common as C  # noqa: E402

import chess  # noqa: E402

from tools.cost1 import marks as MK1  # noqa: E402
from zugzwang.core.cost import cards1 as CA1  # noqa: E402
from zugzwang.core.cost import reason as RS  # noqa: E402

MARKS = C.DATA / "marks"
BATCH = 36
WANT = {"M": 40, "G": 30, "C": 30}
SET_NAMES = {"M": "M middlegame", "G": "G", "C": "C"}
BAR_TRUE, BAR_REASON = 0.90, 0.80
KIND_WORDS = {"M": "a middlegame mistake of his (mistake or blunder)",
              "C": "a missed chance (the opponent's move before it was a mistake or blunder; his move was not the best)",
              "G": "a good move of his (best, excellent, great or brilliant)"}
ROLE_WORDS = {"punish": "the punishment: his move, then the engine's best line for both sides",
              "missed": "the line he missed: the engine's best line from the position before his move",
              "own": "his move's own line: the engine's best line for both sides"}


def new_text(it: dict, kind: str) -> str | None:
    s = RS.sentences(it, kind)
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
    if it.get("prev_uci") and it.get("prev_fen"):
        out.append(f"The opponent's move before it: {CA1.move_label(it['prev_fen'], it['prev_uci'])} (labelled {it['prev_label']}); "
                   f"the position before that move (FEN): {it['prev_fen']}")
    out.append(f"Today's card: {it.get('today') or '(none)'}")
    out.append(f"NEW SENTENCE(S): {new_text(it, kind)}")
    roles = ("own",) if kind == "G" else (("missed",) if kind == "C" else ("punish", "missed"))
    for r in roles:
        lj = it["lines"].get(r)
        if lj is None:
            continue
        out.append(f"- {ROLE_WORDS[r]}: {MK1.numbered(lj['root'], lj['ucis'], 30)}")
        out.append(f"  its end (Stockfish 18, read before this round): depth 18 {end_words(lj, 'sc')}"
                   + (f"; depth 22 {end_words(lj, 'stable')}" if lj.get("stable") is not None else ""))
    if kind == "C" and it["lines"].get("punish"):
        lj = it["lines"]["punish"]
        out.append(f"- what he played instead, and the engine's best line after it: {MK1.numbered(lj['root'], lj['ucis'], 30)}")
    if kind == "G" and it.get("second"):
        sec = it["second"]
        sc = (f"mate in {sec['mate']}" if sec.get("mate") is not None else f"{(sec.get('cp') or 0) / 100:+.2f}") + " for the player"
        out.append(f"- the second-best stored line (the next best move): {MK1.numbered(sec['root'], sec['ucis'], 30)}; its stored "
                   f"score {sc}")
    sb, sa = it["score_before"], it["score_after"]
    fmt = lambda p: (f"mate in {p[1]}" if p[1] is not None else f"{(p[0] or 0) / 100:+.2f}") + " for the player"  # noqa: E731
    out.append(f"The app's stored score: before the move {fmt(sb)}, after it {fmt(sa)}.")
    return "\n".join(out) + "\n"


def draw(want: dict, excl: set[str], excl_items: set | None = None) -> list[tuple[str, dict]]:
    cands = []
    for it in C.items():
        if C.half(it["key"]) != 1 or it["key"] in excl or (excl_items and (it["key"], it["ply"]) in excl_items):
            continue
        for k in RS.sets_of(it):
            if k in want:
                cands.append((C.item_order(it["key"], it["ply"], k), k, it))
    cands.sort(key=lambda x: x[0])
    have, used, out = Counter(), set(), []
    # the scarcest set first (C, then M, then G), so one item per game does not starve it; each set in the item order
    for want_k in ("C", "M", "G"):
        for _o, k, it in cands:
            if k != want_k or k not in want or have[k] >= want[k] or it["key"] in used:
                continue
            if not new_text(it, k):
                continue
            have[k] += 1
            used.add(it["key"])
            out.append((k, it))
    out.sort(key=lambda x: C.item_order(x[1]["key"], x[1]["ply"], x[0]))
    return out


LESSON_HEAD = """# Your lesson before marking (COST-4)

You will judge short explanations of chess moves from one player's games ("he", "the player"). First learn what **he** counts as a
good explanation. Below are 40 explanations from two earlier rounds (COST-1 and COST-2) with his own answers: "true" is whether the
sentence is right; "better" whether it beats the app's older card; his notes say why. Read every note. **He judges the reason first**:
a sentence that is true but names something other than why the move was bad (or good) is not what he wants.

What his notes teach (the rulings drawn from them, which the new sentences try to follow):
- **The horizon.** Name what happens within about 3-5 moves; nothing past five moves is named, forcing or not. Far-off quiet
  consequences are not the reason ("very far in the future, also very quiet move for a whole nine move sequence").
- **The immediate tactic first.** If a fork, pin, skewer, discovered attack, loose piece, removed or overloaded defender or mating
  pattern decides it, that is the reason ("black wins a rook for the bishop 1 move later on 11. Bxf1, after skewering the queen and
  rook"; "Rd8 loses the rook due to a discovered attack following a bishop sac with check").
- **Cause, not consequence; the right move gets the blame.** The sentence must name what *this* move allows that the best move would not
  ("bishop takes d6 didn't let black play rxd5, bxe7 did"; "the rook was pinned the whole time"; "wasn't qg3 what let black win the
  bishop?"). The move that sets it up (the attack that makes a piece move away) may be named: "lets Black hit your queen on the e-file
  (17... Rae8): when it moves, you lose the bishop on e2 (19... Rxe2)".
- **Not what the score already shows** ("no need to say, this is shown in eval"), no bare mate threat ("leading to a mate threat isn't
  inherently worth saying").

This round (COST-4) changed the sentences for middlegame mistakes, good moves and missed chances:
1. Material is said only **with the tactic that wins it**; a queen trade or a forecast ("leaves you clearly worse") is never said alone.
2. **The move's own immediate cost first**: the nearest tactic, trap or mate whose worth is at least half of what the move lost (by the
   app's score) is named; a later one only when nothing nearer explains the loss.
3. **Good moves:** what the move does that the second-best move does not ("; the next best, 21. Qd2, wins nothing").
4. **Missed chances:** the opponent's mistake is named where the board shows it ("Their 20... Qe7 put their queen on e7, and 21. Rd1
   would have pinned …"), then the punishment's first move and its tactic.

His COST-1 answers (the card he read, his answers, his note):

"""

GLOSSARY = """
## Glossary: what the new sentences' words mean (as the code makes them)

- "X lets {side} …": after the player's move X, the engine's best line for both sides (the punishment) does this.
- "Instead, B …" / "B was better: it …": B is the engine's best move from the position before; the clause is what its line does.
- "Their M was a {label}: B would have …" / "Their M put their {piece} on {square}, and B would have …" / "Their M left their {piece}
  on {square} unguarded, and B would have …": the opponent's previous move; "put" where the piece the tactic wins is the piece that move
  moved there; "left … unguarded" where that move took away the piece's only guard.
- "{move} …; the next best, N, wins nothing" (good moves): N is the second-best stored line's first move; within five moves N's line
  wins no material (or "does not mate": it gives no mate), and the app's score of N is worse by at least half of what the move wins.
- The tactic clauses, each found by the app's own tactic detectors on the line, up to five moves (ten half-moves) in, said with what it
  wins: "fork(s) … ({move})", "skewer(s) …", "pin(s) your {piece} to your {piece}", "uncover(s) an attack on …", "give(s) a discovered
  check", "take(s) your loose {piece} on {square} ({move})" (the piece the player's move left with no defender, taken at once),
  "remove(s) the guard of your {piece} on {square} ({move})" (the piece guarding it is captured first), "deflect(s) your {piece} from your
  {piece} on {square} ({move})" (the guard is drawn away by a check or a piece offered), "hit(s) your {piece} ({move}): when it moves, you
  lose …" (the attack that makes a piece move away, after which something falls), "mate(s) … in N", "trap(s) the {piece} on {square} and
  win(s) it" (it has no safe square, and the line nets the whole piece).
- "you lose {pieces} ({move})" / "it wins {pieces} ({move})": the material that side ends up with, counted two of that side's moves
  after the tactic's move, held by the engine's score at the line's end, the pieces named by which captures were not answered by a
  capture of the same value ("a rook for the bishop" = took a rook, gave a bishop); the move in brackets is where the gain completes.
- Lines are shown whole; a sentence names nothing past five moves (ten half-moves) into the line.

## What to answer, for each item

`KEY | true | yes | note` — one line per item, in a file you are told to write:
- **true / partly / false**: is every claim in the NEW sentence(s) true of the lines shown? partly: true in the main but one claim
  wrong or misleading (a wrong piece, a wrong move named, a wrong count, a piece given back left out).
- **yes / no**: is it **the real reason**, as he would count it from the lesson: for a mistake, the immediate cause of what the move
  lost, caused by this move, within a few moves; for a good move, why this move is good (what it does that the alternatives do not); for a
  missed chance, what the opponent's mistake allowed and the move that punishes it? Not what the score already shows.
- a short note, especially on partly, false and no.

Judge from the boards and lines given: you may replay the moves with python-chess. **Do NOT run a chess engine** (no Stockfish, no
engine of any kind). No database, nothing written anywhere but your own scratch folder.
"""


def _strip_links(s: str) -> str:
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)


def lesson() -> str:
    out = [LESSON_HEAD]
    for read, tsvname, mdname in (("COST-1", "COST-1-owner-read.tsv", "COST-1-read.md"),
                                  ("COST-2", "COST-2-owner-read.tsv", "COST-2-read.md")):
        if read == "COST-2":
            out.append("\nHis COST-2 answers (the card he read, his answers, his note). COST-3 then changed card 8 to \"17. Qe3 lets "
                       "Black hit your queen on the e-file (17... Rae8): when it moves, you lose the bishop on e2 (19... Rxe2).\" "
                       "and silenced card 18 (past five moves):\n")
        tsv = (C.MAIN / ".work" / "design" / "reads" / tsvname).read_text().strip().splitlines()[1:]
        md = (C.ROOT / "review" / "reads" / mdname).read_text().splitlines()
        rows = [line.split(" | ") for line in md if re.match(r"^\| \d+ \|", line)]
        for t, r in zip(tsv, rows):
            h = t.split("\t") + ["", "", "", ""]
            card = r[5] if read == "COST-1" else (r[5] if r[4] == "(no card)" else f"{r[4]} {r[5]}")
            out.append(f"{h[0]}. {_strip_links(r[1])} — {r[2]}, {r[3]}. The card: {card}\n   His answers: true **{h[1]}**, better "
                       f"**{h[2]}**. His note: {h[3] or '(none)'}\n")
    return "\n".join(out) + GLOSSARY


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("draw", "tally"))
    ap.add_argument("path", nargs="?")
    ap.add_argument("answers", nargs="?")
    ap.add_argument("--tag", default="R1")
    ap.add_argument("--sets", default="M,G,C", help="the sets drawn (a fresh sample only for a set below a bar)")
    ap.add_argument("--fresh", action="store_true", help="the fresh sample (decided, for the owner to confirm): half B, no game of "
                    "COST-4's own sets, no move an earlier round showed; games of COST-1 to COST-3 allowed for their other moves")
    a = ap.parse_args()
    if a.cmd == "tally":
        return tally(Path(a.path), Path(a.answers))
    want = {k: v for k, v in WANT.items() if k in a.sets.split(",")}
    excl, excl_items = (C.cost4_games(), C.seen_items()) if a.fresh else (C.seen_games(), None)
    got = draw(want, excl, excl_items)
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
    print(f"# COST-4 D: the markers' set {a.tag} (half B, " + (f"fresh: no game of COST-4's sets ({len(excl)}), no move an earlier "
          f"round showed ({len(excl_items or ())})" if a.fresh else f"unseen games ({len(excl)} excluded)") + ", one item per game, order "
          f"sha1(\"cost4-item:\" + game + ply + set)); {len(keyed)} items in {nb} batches: "
          + ", ".join(f"{SET_NAMES[k]} {n}" for k, n in sorted(Counter(k for _key, k, _it in keyed).items())))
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
    print(f"# COST-4 D: the markers' tally over {set_path.name} (answers in {d})")
    print(f"items {len(rows)}; with two answers {len(rows) - len(missing)}; the two differ on {len(disagree)}; "
          f"a third answer on {sum(1 for k in disagree if k in third)}; decided {len(final)}")
    if missing:
        print("missing two answers: " + " ".join(missing))
    print()
    print(f"| set | items | true | partly | false | true share [Wilson 95%] | bar {BAR_TRUE:.2f} | the real reason (yes) "
          f"[Wilson 95%] | bar {BAR_REASON:.2f} |")
    print("|---|---|---|---|---|---|---|---|---|")
    for k in ("M", "G", "C"):
        rs = [r for r in rows if r[3] == k]
        if not rs:
            continue
        dec = [final[r[0]] for r in rs if r[0] in final]
        n = len(dec)
        t = sum(1 for v in dec if v[0] == "true")
        p = sum(1 for v in dec if v[0] == "partly")
        f = sum(1 for v in dec if v[0] == "false")
        y = sum(1 for v in dec if v[1] == "yes")
        lo, hi = MK1.wilson(t, n)
        ylo, yhi = MK1.wilson(y, n)
        print(f"| {SET_NAMES[k]} | {n} | {t} | {p} | {f} | {t}/{n} = {t / n if n else 0:.3f} [{lo:.3f}, {hi:.3f}] | "
              f"{'met' if n and t / n >= BAR_TRUE else 'NOT met'} | {y}/{n} = {y / n if n else 0:.3f} [{ylo:.3f}, {yhi:.3f}] | "
              f"{'met' if n and y / n >= BAR_REASON else 'NOT met'} |")
    print()
    print("## Every item (key, platform game id, ply, set, phase: marker 1, marker 2, third, decided)")
    for key, game, ply, kind, ph in rows:
        a = two.get(key, [])
        t = third.get(key)
        print(f"{key} {game} ply {ply} {kind} {ph}: " + "; ".join(f"{x[0]}/{x[1]}" + (f" ({x[2]})" if x[2] else "") for x in a)
              + (f"; third {t[0]}/{t[1]}" + (f" ({t[2]})" if t[2] else "") if t else "") + f" => {final.get(key)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
