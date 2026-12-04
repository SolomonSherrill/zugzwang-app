"""EFFECTS-2 C: the markers' round on truth (EVAL.md "EFFECTS-2", "C"). No engine.

    python tools/effects2/marks.py draw            # 13 sets of 60 from half B: .work/effects2/marks.key.jsonl, review/scratch/effects2/marks.set.txt
    python tools/effects2/marks.py build [size]    # the markers' parts (52 items): .work/effects2/marks.partN.txt
    python tools/effects2/marks.py tally [round]   # review/scratch/effects2/<round>/m{1,2,3}.p{N}.tsv -> the table (marks.out)

The sets (half B, fresh moves: no game of EFFECTS-1's judged or read items; one item per game across the round, in the order of
sha1("effects2-marks:" + key + ":" + ply + ":" + form + ":" + set)): 60 per new effect (N1-N6; N2 takes W2's renamed phrase too), 60 per
fixed class (G1-G5, W1: an effect said within the class's scope after its fix), 60 combined lines (two or three effects); the sets drawn
smallest first (decided: G5 has 12 moves in half B and lost 7 to games the larger sets took first). Each item a
sentence: "{move} {phrase}." for an effect, the whole line for a combined one. Three markers per item answer true? (yes / no) and a note;
true when 2 of 3 say yes. The bar: 0.90 on true per set (the point estimate), Wilson 95 % beside it.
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

SETS = ("N1", "N2", "N3", "N4", "N5", "N6", "G1", "G2", "G3", "G4", "G5", "W1", "combined")
SET_NAMES = {"N1": "threats the move makes", "N2": "development", "N3": "attacks on their king", "N4": "captures", "N5": "defends",
             "N6": "offers a trade", "G1": "passed pawns (G1)", "G2": "captures read as the board is (G2)",
             "G3": "no cost of a winning move (G3)", "G4": "a king's own move (G4)", "G5": "\"frees\" (G5)",
             "W1": "space in the centre (W1)", "combined": "combined lines"}
PER_SET = 60
BAR = 0.90

GLOSSARY = MK1.GLOSSARY + """
The effects added in this round (also read off the board before and after the move; "your" is the side that moved). For a capture,
what these say about "before the move" holds both on the board as it was and on the board with the captured piece already off:
- "threatens their X": after the move a piece or pawn of yours attacks their X (a knight, bishop, rook or queen) that it did not attack
  before (the moved piece, or a piece the move uncovered); X is undefended or worth more than that attacker; taking X now wins material
  by the usual exchange count, and did not before the move. The moved piece is no new attacker when they can take it without losing
  material by the exchange count.
- "develops your knight / bishop": in the opening, a knight or bishop leaves its first square, or moves from its side's first two ranks
  to its third rank or further.
- "checks their king"; "adds your X to the attack on their king": one more of your knights, bishops, rooks and queens attacks their
  king's square or a square next to it than before the move ("adds 2 pieces": two more); the moved piece is not counted when they can
  take it without losing material by the exchange count.
- captures, by the exchange count on the square (pawn 1, knight 3, bishop 3, rook 5, queen 9; each side may stop taking): "takes back the
  X" when the previous move took on that square; "wins a X" when what you get back is at least X's value (they cannot take back
  profitably); "trades Xs" / "trades your X for their Y" when the exchange is even and the pieces are worth the same; otherwise "takes
  their X (they can take back)".
- "protects your X": after the move your X (not the moved piece) is attacked; the moved piece (or a piece it uncovered) defends it; without
  that defence their capture would win material, with it it does not; not said when X was attacked before the move and their capture
  did not win then (a defence handed from one piece to another).
- "offers a queen / rook trade": the moved queen or rook faces their piece of the same kind that attacks it, and the exchange is even both
  ways.
- "makes a passed pawn" / "gives them a passed pawn": a pawn becomes passed (for you / for them) that was not passed before the move;
  "pushes your passed pawn closer to queening": a pawn that was already passed moved forward and is still passed.
- "takes space in the centre" (and "gains / gives up / gives them space in the centre"): the space count changes on at least one square of
  the d- or e-file.
"""

INSTRUCTIONS = """You are marking sentences that say what a chess move does. For each item you get the position before the move (FEN and
a board, White's pieces upper case), the move, the sentence, and a strong engine's line from the move (for context: what follows).

Answer one question per item: TRUE? (yes / no): is every claim in the sentence correct on the board, and not misleading about what the
move does? Check each claim against the position before and after the move with the definitions below (python-chess is available to you
for board facts; do NOT run any chess engine, judge from the boards and the line given). "no" when any claim is wrong, or when it is
technically true but misleading (for example a cost the engine's line shows does not happen, or "but" joining two gains). A sentence that
lists several effects ("A, B and C", "A but B") is true only when every one of them is.

Be strict and independent. Answer every item, one line each, tab-separated, nothing else:
<id>\t<yes|no>\t<a short note: what you checked, or what is wrong>
"""


def fresh_games() -> set[str]:
    """EFFECTS-1's judged and read games (left out whole)."""
    out = {json.loads(l)["key"] for l in open(E1.DATA / "judge.key.jsonl")}
    for l in open(E1.ROOT / "review" / "scratch" / "effects1" / "read.set.txt"):
        if not l.startswith("#"):
            out.add(l.split("\t")[2])
    return out


def in_set(e: dict, s: str) -> bool:
    if s == "N2":
        return e["tag"] == "N2" or "W2" in e["classes"]
    if s.startswith("N"):
        return e["tag"] == s
    return s in e["classes"]


def cmd_draw(rnd: str = "marks", sets: tuple = SETS):
    """A round's sets. Round 1 ("marks"): every set. A fresh sample ("marks2", C's standing rule for a close set after its fixes):
    the sets named, from games no earlier round used."""
    d = EF.load()
    ef_items = {}
    for l in open(E1.EVAL0 / "moves.jsonl"):
        it = json.loads(l)
        if it["half"] == 1:
            ef_items[(it["key"], it["ply"], it["form"])] = it
    old = fresh_games()
    if rnd != "marks":
        old |= {json.loads(l)["key"] for l in open(E.DATA / "marks.key.jsonl")}
    cand = defaultdict(list)
    for n in range(len(d["i"])):
        if d["half"][n] != 1:
            continue
        key, ply, form = d["keys"][n]
        if key in old:
            continue
        for s in sets:
            if s == "combined":
                if len(d["line"][n]) >= 2:
                    cand[s].append((E.sha(f"effects2-{rnd}:{key}:{ply}:{form}:{s}"), n, None))
                continue
            for r, e in enumerate(d["effects"][n]):
                if in_set(e, s):
                    cand[s].append((E.sha(f"effects2-{rnd}:{key}:{ply}:{form}:{s}"), n, r))
                    break
    used, chosen = set(), []
    for s in sorted(sets, key=lambda s: (len(cand[s]), s)):         # the smallest sets first, so the one-per-game rule takes least from them
        got = 0
        for o, n, r in sorted(cand[s]):
            if got >= PER_SET:
                break
            key = d["keys"][n][0]
            if key in used:
                continue
            used.add(key)
            got += 1
            it = ef_items[d["keys"][n]]
            if r is None:
                named = d["line"][n]
                sentence = f"{it['san']} {EF.say(named)}."
                effs = [[e["tag"], e["phrase"], e["classes"]] for e in named]
            else:
                e = d["effects"][n][r]
                sentence = f"{it['san']} {e['phrase']}."
                effs = [[e["tag"], e["phrase"], e["classes"]]]
            chosen.append({"set": s, "key": it["key"], "ply": it["ply"], "form": it["form"], "source": it["source"], "fen": it["fen"],
                           "uci": it["uci"], "san": it["san"], "sentence": sentence, "effects": effs,
                           "stored_after": it["stored_after"]})
        print(f"{SET_NAMES[s]}: drawn {got}; available moves {len(cand[s])}")
    chosen.sort(key=lambda s: E.sha(f"effects2-{rnd}-part:{s['key']}:{s['ply']}:{s['form']}"))   # parts mix the sets
    for m, s in enumerate(chosen, 1):
        s["id"] = f"{'M' if rnd == 'marks' else 'R'}{m:03d}"
    E.DATA.mkdir(parents=True, exist_ok=True)
    with open(E.DATA / f"{rnd}.key.jsonl", "w") as f:
        for s in chosen:
            f.write(json.dumps(s) + "\n")
    E.SCRATCH.mkdir(parents=True, exist_ok=True)
    (E.SCRATCH / f"{rnd}.set.txt").write_text("# id\tset\tplatform game id\tply\tform\tmove\n" + "".join(
        f"{s['id']}\t{s['set']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\n" for s in chosen))
    print(f"items {len(chosen)}")


def cmd_build(size: int = 52, rnd: str = "marks"):
    items = [json.loads(l) for l in open(E.DATA / f"{rnd}.key.jsonl")]
    parts = [items[i:i + size] for i in range(0, len(items), size)]
    for p, chunk in enumerate(parts, 1):
        txt = [f"EFFECTS-2, round {rnd}, part {p} of {len(parts)}: {len(chunk)} items.\n", INSTRUCTIONS, GLOSSARY]
        txt += [MK1.item_text(s) for s in chunk]
        (E.DATA / f"{rnd}.part{p}.txt").write_text("\n".join(txt))
    print(f"built {rnd}: {len(items)} items in {len(parts)} parts of at most {size}")


def read_marks(rnd: str) -> dict[str, dict[str, tuple[str, str]]]:
    """id -> marker -> (true, note)."""
    marks: dict = defaultdict(dict)
    for path in sorted((E.SCRATCH / rnd).glob("m*.p*.tsv")):
        mk = path.name.split(".")[0]
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].strip()[:1].isalpha() and p[0].strip()[1:].isdigit():
                marks[p[0].strip()][mk] = (p[1].strip().lower(), p[2].strip() if len(p) > 2 else "")
    return marks


def cmd_tally(rnd: str = "marks"):
    key = [json.loads(l) for l in open(E.DATA / f"{rnd}.key.jsonl")]
    marks = read_marks(rnd)
    rows = [(s, marks[s["id"]]) for s in key if len(marks.get(s["id"], {})) >= 3]
    print(f"# EFFECTS-2 C (2026-12-03): the markers' round on truth ({rnd}), three markers per item; marked {len(rows)} of {len(key)}; "
          f"true when 2 of 3 say yes; Wilson 95 %; the bar 0.90 on true (the point estimate)")
    true = {s["id"]: sum(v[0] == "yes" for v in m.values()) >= 2 for s, m in rows}
    for st in SETS:
        sub = [(s, m) for s, m in rows if s["set"] == st]
        if not sub:
            continue
        n = len(sub)
        t = sum(true[s["id"]] for s, _ in sub)
        lo, hi = MK1.wilson(t, n)
        un = sum(all(v[0] == "yes" for v in m.values()) for _, m in sub)
        pm = [sum(m.get(k, ("",))[0] == "yes" for _, m in sub) for k in ("m1", "m2", "m3")]
        verdict = "PASSES" if t / n >= BAR else ("close" if t / n >= 0.80 else "under")
        print(f"{SET_NAMES[st]:38s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{lo:.3f}, {hi:.3f}]  {verdict}  unanimous true {un}  "
              f"per marker true {pm}")
    n = len(rows)
    t = sum(true.values())
    lo, hi = MK1.wilson(t, n)
    print(f"{'all':38s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{lo:.3f}, {hi:.3f}]")
    # N4 by kind, and the combined lines by length
    sub = [(s, m) for s, m in rows if s["set"] == "N4"]
    kinds = Counter()
    tk = Counter()
    for s, _ in sub:
        ph = s["effects"][0][1]
        k = ("takes back" if ph.startswith("takes back") else "wins" if ph.startswith("wins") else "trades" if ph.startswith("trades")
             else "takes")
        kinds[k] += 1
        tk[k] += true[s["id"]]
    print("captures by kind: " + ", ".join(f"{k} {tk[k]}/{kinds[k]}" for k in sorted(kinds)))
    sub = [(s, m) for s, m in rows if s["set"] == "combined"]
    ln = Counter(len(s["effects"]) for s, _ in sub)
    tl = Counter(len(s["effects"]) for s, _ in sub if true[s["id"]])
    print("combined lines by length: " + ", ".join(f"{k} effects {tl[k]}/{ln[k]}" for k in sorted(ln)))
    print("\nthe false items (2 of 3 said no), by set, with the markers' notes:")
    for st in SETS:
        for s, m in rows:
            if s["set"] == st and not true[s["id"]]:
                notes = " | ".join(f"{k}: {v[1][:200]}" for k, v in sorted(m.items()) if v[0] == "no")
                tags = " ".join(e[0] + (":" + "/".join(e[2]) if e[2] else "") for e in s["effects"])
                print(f"  [{SET_NAMES[st]}] {s['id']} {s['sentence']}  ({tags})\n      {notes}")


def cmd_now(rnd: str = "marks"):
    """A round's items against the effects as built now (after the fixes that followed it): each named effect still said, or not."""
    d = EF.load()
    pos = {tuple(k): n for n, k in enumerate(d["keys"])}
    key = [json.loads(l) for l in open(E.DATA / f"{rnd}.key.jsonl")]
    marks = read_marks(rnd)
    tab = Counter()
    gone = []
    for s in key:
        n = pos[(s["key"], s["ply"], s["form"])]
        now = {e["phrase"] for e in d["effects"][n]}
        true = sum(v[0] == "yes" for v in marks[s["id"]].values()) >= 2
        for tag, ph, _ in s["effects"]:
            said = ph in now
            tab[(s["set"], true, said)] += 1
            if not said:
                gone.append((s["id"], s["set"], "true" if true else "false", tag, ph))
    print(f"# EFFECTS-2 C (2026-12-03): round {rnd}'s named effects against the effects built now; per set: (true items' effects still "
          f"said / silenced), (false items' effects still said / silenced)")
    for st in SETS:
        if any(k[0] == st for k in tab):
            print(f"{SET_NAMES[st]:38s} true {tab[(st, True, True)]}/{tab[(st, True, False)]}  false {tab[(st, False, True)]}/"
                  f"{tab[(st, False, False)]}")
    print("silenced since the round:")
    for g in gone:
        print("  " + "  ".join(g))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "draw":
        cmd_draw(a[1] if len(a) > 1 else "marks", tuple(a[2].split(",")) if len(a) > 2 else SETS)
    elif a[0] == "build":
        cmd_build(int(a[1]) if len(a) > 1 else 52, a[2] if len(a) > 2 else "marks")
    elif a[0] == "now":
        cmd_now(a[1] if len(a) > 1 else "marks")
    elif a[0] == "tally":
        cmd_tally(a[1] if len(a) > 1 else "marks")
