"""EFFECTS-2B B6 and E: the markers' rounds on part two's wording and on the assembled lines (EVAL.md "EFFECTS-2, part two"). No engine.

    python tools/effects2/marks3.py draw marks3                 # B6: S1-S6, 60 each from half B: .work/effects2/marks3.key.jsonl, review/scratch/effects2/marks3.set.txt
    python tools/effects2/marks3.py build marks3 [size]         # the markers' parts: .work/effects2/marks3.partN.txt
    python tools/effects2/marks3.py tally marks3                # review/scratch/effects2/marks3/m{1,2,3}.p{N}.tsv -> the table
    python tools/effects2/marks3.py now marks3                  # the round's named effects against the effects built now

B6's sets (half B; games no earlier round used: EVAL-0's, EFFECTS-1's, part one's marks, marks2 and ticks; one item per game across the
round, in the order of sha1("effects2b-marks:" + key + ":" + ply + ":" + form + ":" + set); smallest set first): S1 "saves your ..." (B1),
S2 "puts your ... on a more active square" (B2), S3 "opens up your ..." (B2), S4 the attack on their king as B3 words it (the joined form
among them), S5 B4's said cases, S6 "threatens mate in one" (B5). Each item "{move} {phrase}."; three markers; true when 2 of 3 say yes;
the bar 0.90 on true per set (the point estimate), Wilson 95 % beside it. E's rounds ("lines", "lines2") are drawn by choose.py.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.effects1 import common as E1  # noqa: E402
from tools.effects1 import marks as MK1  # noqa: E402
from tools.effects2 import common as E  # noqa: E402
from tools.effects2 import effects as EF  # noqa: E402
from tools.effects2 import marks as MK2  # noqa: E402

SETS = ("S1", "S2", "S3", "S4", "S5", "S6")
SET_NAMES = {"S1": '"saves your ..." (B1)', "S2": '"puts your ... on a more active square" (B2)', "S3": '"opens up your ..." (B2)',
             "S4": "the attack on their king (B3)", "S5": "a pawn move's file (B4)", "S6": '"threatens mate in one" (B5)',
             "line": "assembled lines"}
PER_SET = 60
BAR = 0.90

GLOSSARY_B = """
The phrases this round's sentences use (read off the board before and after the move; "your" is the side that moved; pawn 1, knight 3,
bishop 3, rook 5, queen 9; "the exchange count" on a square: the two sides take there in turn with legal captures only (a pinned piece
cannot take), each side free to stop, and the count says what the side starting it wins):
- "saves your X": before the move your X would be lost: the other side's capture on it wins material by the exchange count (it was
  attacked by a cheaper piece, or attacked and not defended); after the move it no longer is (it moved away, or is now defended enough,
  or its attacker is gone). Two units: "saves your X and Y".
- "safe squares" of a piece: the squares it attacks that are empty or hold an enemy piece, and are not attacked by an enemy pawn or by an
  enemy piece worth less than it (pins ignored).
- "puts your X on a more active square": the moved X has more safe squares on its new square than it had on its old square.
- "opens up your X" ("your Xs"): one or more of your Xs that did not move have more safe squares after the move than before.
- "their king zone": their king's square, the squares next to it, and the three squares two ranks in front of it (towards your side).
- "aims your X at their king": the moved X now attacks a square of their king zone, and did not before the move (castling moves the
  rook too). "aims your X and Y at their king": several of your pieces do (moved, or with their line cleared by the move).
- "opens your X's line to their king": your X did not move; the move cleared its line so that it now attacks a square of their king zone.
- "puts your X on a more active square, aimed at their king": both "puts your X on a more active square" and "aims your X at their king",
  of the moved X.
- "checks their king": the move gives check.
- "opens the F-file for your rook" / "for their rook": the move (a pawn move) took a pawn off the F-file, where that rook stands: the file
  now has no pawn, or none of the rook's side. "closes the F-file on your rook" / "on their rook": the pawn move put a pawn on that rook's
  file. The rook itself does not move.
- "threatens mate in one": the move is not a check, and if the other side passed (made no move) you would have a move that checkmates.
"""

INSTRUCTIONS = """You are marking sentences that say what a chess move does. For each item you get the position before the move (FEN and
a board, White's pieces upper case), the move, the sentence, and a strong engine's line from the move (for context: what follows).

Answer one question per item: TRUE? (yes / no): is every claim in the sentence correct on the board, and not misleading about what the
move does? Check each claim against the position before and after the move with the definitions below (python-chess is available to you
for board facts; do NOT run any chess engine, judge from the boards and the line given). "no" when any claim is wrong, or when it is
technically true but misleading. A sentence that lists several effects ("A, B and C", "A but B") is true only when every one of them is.

Be strict and independent. Answer every item, one line each, tab-separated, nothing else:
<id>\t<yes|no>\t<a short note: what you checked, or what is wrong>
"""


def seen_games(exclude: tuple[str, ...] = ()) -> set[str]:
    """Every game an earlier round or page used (EVAL-0's, EFFECTS-1's, part one's), and this run's rounds so far; `exclude` names key
    files left out (a round's own, so that drawing it again draws the same games)."""
    out = set()
    for p in (E1.EVAL0 / "effect_marks.key.jsonl", E1.EVAL0 / "concept_marks.key.jsonl", E1.DATA / "worth_marks.key.jsonl",
              E1.DATA / "remark.key.jsonl", E1.DATA / "judge.key.jsonl", E.DATA / "marks.key.jsonl", E.DATA / "marks2.key.jsonl",
              E.DATA / "ticks.key.jsonl", E.DATA / "marks3.key.jsonl", E.DATA / "marks4.key.jsonl", E.DATA / "labels.key.jsonl",
              E.DATA / "bulk.key.jsonl", E.DATA / "lines.key.jsonl", E.DATA / "lines2.key.jsonl", E.DATA / "read2b.key.jsonl"):
        if p.exists() and p.name not in exclude:
            for l in open(p):
                r = json.loads(l)
                if "key" in r:
                    out.add(r["key"])
    for l in open(E1.ROOT / "review" / "scratch" / "effects1" / "read.set.txt"):
        if not l.startswith("#"):
            out.add(l.split("\t")[2])
    return out


def in_set(e: dict, s: str) -> bool:
    c = e.get("classes", [])
    if s == "S1":
        return "B1" in c
    if s == "S2":
        return "B2" in c and e["phrase"].endswith("on a more active square")
    if s == "S3":
        return "B2" in c and e["phrase"].startswith("opens up your")
    if s == "S4":
        return "B3" in c
    if s == "S5":
        return "B4" in c
    if s == "S6":
        return e["tag"] == "M"
    return False


def moves_by_key() -> dict:
    out = {}
    for l in open(E1.EVAL0 / "moves.jsonl"):
        it = json.loads(l)
        out[(it["key"], it["ply"], it["form"])] = it
    return out


def item(it: dict, sentence: str, effs: list[dict], **kw) -> dict:
    return {"key": it["key"], "ply": it["ply"], "form": it["form"], "source": it["source"], "fen": it["fen"], "uci": it["uci"],
            "san": it["san"], "sentence": sentence, "effects": [[e["tag"], e["phrase"], e.get("classes", [])] for e in effs],
            "stored_after": it["stored_after"], **kw}


def write_round(rnd: str, chosen: list[dict], prefix: str):
    chosen.sort(key=lambda s: E.sha(f"{rnd}-part:{s['key']}:{s['ply']}:{s['form']}"))   # parts mix the sets
    for m, s in enumerate(chosen, 1):
        s["id"] = f"{prefix}{m:03d}"
    with open(E.DATA / f"{rnd}.key.jsonl", "w") as f:
        for s in chosen:
            f.write(json.dumps(s) + "\n")
    (E.SCRATCH / f"{rnd}.set.txt").write_text("# id\tset\tplatform game id\tply\tform\tmove\tsentence\n" + "".join(
        f"{s['id']}\t{s['set']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\t{s['sentence']}\n" for s in chosen))


def cmd_draw(rnd: str = "marks3", sets: tuple = SETS):
    d = EF.load2b()
    items = moves_by_key()
    old = seen_games(exclude=(f"{rnd}.key.jsonl",))
    cand = defaultdict(list)
    for n in range(len(d["i"])):
        if d["half"][n] != 1:
            continue
        key, ply, form = d["keys"][n]
        if key in old:
            continue
        for s in sets:
            for r, e in enumerate(d["effects"][n]):
                if in_set(e, s):
                    cand[s].append((E.sha(f"effects2b-{rnd}:{key}:{ply}:{form}:{s}"), n, r))
                    break
    used, chosen = set(), []
    for s in sorted(sets, key=lambda s: (len(cand[s]), s)):
        got = 0
        for o, n, r in sorted(cand[s]):
            if got >= PER_SET:
                break
            key = d["keys"][n][0]
            if key in used:
                continue
            used.add(key)
            got += 1
            it = items[tuple(d["keys"][n])]
            e = d["effects"][n][r]
            chosen.append(item(it, f"{it['san']} {e['phrase']}.", [e], set=s))
        print(f"{SET_NAMES[s]}: drawn {got}; available moves {len(cand[s])}")
    write_round(rnd, chosen, "B" if rnd == "marks3" else "Q")
    print(f"items {len(chosen)}")


def cmd_build(rnd: str = "marks3", size: int = 45):
    items = [json.loads(l) for l in open(E.DATA / f"{rnd}.key.jsonl")]
    parts = [items[i:i + size] for i in range(0, len(items), size)]
    gl = GLOSSARY_B if rnd.startswith("marks") else GLOSSARY_LINES
    for p, chunk in enumerate(parts, 1):
        txt = [f"EFFECTS-2B, round {rnd}, part {p} of {len(parts)}: {len(chunk)} items.\n", INSTRUCTIONS, gl]
        txt += [MK1.item_text(s) for s in chunk]
        (E.DATA / f"{rnd}.part{p}.txt").write_text("\n".join(txt))
    print(f"built {rnd}: {len(items)} items in {len(parts)} parts of at most {size}")


# E's rounds: the whole glossary (EFFECTS-1's phrases, part one's new effects, B's), with the phrases B replaced marked as such
GLOSSARY_LINES = MK2.GLOSSARY + GLOSSARY_B + """
Where the two lists differ, this one holds for these sentences: "your X on a more active square", "opens up your X", "aims ... at their
king", "opens ...'s line to their king" and "saves your X" are as defined just above (they replace "gives your Xs more safe squares", "adds
your X to the attack on their king" and "saves a hanging piece of yours" where they apply).
"""


def cmd_tally(rnd: str = "marks3"):
    key = [json.loads(l) for l in open(E.DATA / f"{rnd}.key.jsonl")]
    marks = MK2.read_marks(rnd)
    rows = [(s, marks[s["id"]]) for s in key if len(marks.get(s["id"], {})) >= 3]
    print(f"# EFFECTS-2B (2026-12-04): the markers' round on truth ({rnd}), three markers per item; marked {len(rows)} of {len(key)}; "
          f"true when 2 of 3 say yes; Wilson 95 %; the bar 0.90 on true (the point estimate)")
    true = {s["id"]: sum(v[0] == "yes" for v in m.values()) >= 2 for s, m in rows}
    for st in list(SETS) + ["line"]:
        sub = [(s, m) for s, m in rows if s["set"] == st]
        if not sub:
            continue
        n = len(sub)
        t = sum(true[s["id"]] for s, _ in sub)
        lo, hi = MK1.wilson(t, n)
        un = sum(all(v[0] == "yes" for v in m.values()) for _, m in sub)
        pm = [sum(m.get(k, ("",))[0] == "yes" for _, m in sub) for k in ("m1", "m2", "m3")]
        verdict = "PASSES" if t / n >= BAR else ("close" if t / n >= 0.80 else "under")
        print(f"{SET_NAMES[st]:46s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{lo:.3f}, {hi:.3f}]  {verdict}  unanimous true {un}  "
              f"per marker true {pm}")
    n = len(rows)
    t = sum(true.values())
    lo, hi = MK1.wilson(t, n)
    print(f"{'all':46s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{lo:.3f}, {hi:.3f}]")
    if any(s["set"] == "line" for s, _ in rows):
        ln = Counter(len(s["effects"]) for s, _ in rows)
        tl = Counter(len(s["effects"]) for s, _ in rows if true[s["id"]])
        print("lines by length: " + ", ".join(f"{k} effects {tl[k]}/{ln[k]}" for k in sorted(ln)))
        ph = Counter()
        pt = Counter()
        for s, _ in rows:
            for tag, p, cl in s["effects"]:
                ph[tag] += 1
                pt[tag] += true[s["id"]]
        print("effects in the lines by tag (in true lines / all): " + ", ".join(f"{k} {pt[k]}/{ph[k]}" for k in sorted(ph)))
    print("\nthe false items (2 of 3 said no), by set, with the markers' notes:")
    for st in list(SETS) + ["line"]:
        for s, m in rows:
            if s["set"] == st and not true[s["id"]]:
                notes = " | ".join(f"{k}: {v[1][:220]}" for k, v in sorted(m.items()) if v[0] == "no")
                print(f"  [{SET_NAMES[st]}] {s['id']} {s['sentence']}\n      {notes}")


def cmd_now(rnd: str = "marks3"):
    d = EF.load2b()
    pos = {tuple(k): n for n, k in enumerate(d["keys"])}
    key = [json.loads(l) for l in open(E.DATA / f"{rnd}.key.jsonl")]
    marks = MK2.read_marks(rnd)
    gone = []
    for s in key:
        now = {e["phrase"] for e in d["effects"][pos[(s["key"], s["ply"], s["form"])]]}
        true = sum(v[0] == "yes" for v in marks.get(s["id"], {}).values()) >= 2
        for tag, ph, _ in s["effects"]:
            if ph not in now:
                gone.append((s["id"], s["set"], "true" if true else "false", tag, ph))
    print(f"# EFFECTS-2B: round {rnd}'s named effects silenced or reworded since it was marked: {len(gone)}")
    for g in gone:
        print("  " + "  ".join(g))


if __name__ == "__main__":
    a = sys.argv[1:]
    {"draw": lambda: cmd_draw(a[1] if len(a) > 1 else "marks3", tuple(a[2].split(",")) if len(a) > 2 else SETS),
     "build": lambda: cmd_build(a[1] if len(a) > 1 else "marks3", int(a[2]) if len(a) > 2 else 45),
     "tally": lambda: cmd_tally(a[1] if len(a) > 1 else "marks3"),
     "now": lambda: cmd_now(a[1] if len(a) > 1 else "marks3")}[a[0]]()
