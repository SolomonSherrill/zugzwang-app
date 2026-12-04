"""EFFECTS-2B C: Claude's labels checked against his ticks (EVAL.md "EFFECTS-2, part two", "C"). No engine.

    python tools/effects2/labels.py build                 # C1: his 105 held-back moves in 3 parts of 35, with the teaching: .work/effects2/labels.partN.txt
    python tools/effects2/labels.py tally                 # C1: review/scratch/effects2/labels/l{1,2,3}.p{N}.tsv against his ticks -> labels.out
    python tools/effects2/labels.py bulk-draw             # C2: 400 half-A moves (200 his, 200 Lichess) with B's wording: .work/effects2/bulk.key.jsonl
    python tools/effects2/labels.py bulk-build [size]     # C2's parts: .work/effects2/bulk.partN.txt

Labellers (fresh subagents, no engine) are taught with his 25 teaching moves (as he saw them, with his ticks and star), his notes
verbatim, part one's question in his words and his EFFECTS-1 read; they label each move's effects: include or not, the main one, or none.
A (move, effect) is included when 2 of 3 labellers include it; the move's main is the effect most labellers starred among the included
(a tie: the first in the page's order); a move with none included is "none".
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.effects1 import common as E1  # noqa: E402
from tools.effects1 import marks as MK1  # noqa: E402
from tools.effects2 import common as E  # noqa: E402

TICKS = E1.ROOT / "review" / "reads" / "EFFECTS-2-owner-ticks.txt"
READ1 = E1.ROOT / "review" / "reads" / "EFFECTS-1-effects.md"
NOTES = ('"notes: "saving a piece from a cheaper attacker" is often akin to saving a hanging piece / adding a piece to the attack on '
         "their king is weirdly worded so you won't see it a great amount in my answers, making a piece more active makes sense, or "
         'putting it on a more active square / also, taking their rook off the nth rank makes no sense when the move is a pawn move / '
         '"giving a piece more safe squares" is also often akin to opening up that piece / the main point of t130 is threatening mate in 1"')
FAMILY = {"N1": "threats the move makes", "N2": "development", "N3": "attacks on their king", "N4": "captures", "N5": "defends",
          "N6": "offers a trade", "M": "threats of mate", "T": "threats and loose pieces (EFFECTS-1)", "K": "king safety (EFFECTS-1)",
          "A": "mobility and scope (EFFECTS-1)", "L": "piece placement (EFFECTS-1)", "P": "pawn structure (EFFECTS-1)",
          "S": "space and centre (EFFECTS-1)"}

QUESTION = """THE TASK. A chess app writes one line under a move saying what the move does, built from a list of the move's effects
(each one true on the board). For each move you get its effects, numbered. Decide, as the owner would, which effects to INCLUDE in the
move's line, and which one is the MAIN one (said first). The question is whether to include it, not whether it is the best thing to say:
in the owner's words, sentences get judged on "whether including" rather than the best thing to say. The line can say several effects,
the main one first. If none of the effects should be said, answer "none". "Your" in an effect is the side that moved.

Learn the owner's taste from his own answers below (his 25 teaching moves, his notes, and his read of an earlier round of lines), and
answer the way he would. Each effect is true as worded (you do not need to check it); judge only whether he would include it. You may use
python-chess to look at a board; do NOT run any chess engine.
"""

ANSWER = """Answer every move, one line each, tab-separated, nothing else:
<id>\tinclude <k,k,...>\tmain <k>      (the effects to include, by number, and the main one)
<id>\tnone\tmain -                       (say nothing)
"""


def parse_ticks(path=TICKS) -> dict:
    """id -> {"inc": set, "main": int|None, "none": bool, "role": "T"/"H", "key": ..., "tags": [...]}."""
    out = {}
    lines = open(path).read().split("\n")
    k = lines.index("key")
    for l in lines[1:k]:
        f = l.split("\t")
        if len(f) != 3:
            continue
        none = f[1] == "none"
        inc = set() if none else {int(x) for x in f[1].split(" ", 1)[1].split(",")}
        star = None if f[2] == "main -" else int(f[2].split(" ")[1])
        if star is None and len(inc) == 1:
            star = next(iter(inc))                 # the plan: one effect included and no star -> that effect is his main
        out[f[0]] = {"inc": inc, "main": star, "none": none}
    for l in lines[k + 1:]:
        f = l.split("\t")
        if len(f) < 7:
            continue
        out[f[0]].update({"role": f[1], "key": f[2], "ply": int(f[3]), "form": f[4], "uci": f[5],
                          "tags": [x.split("=")[1] for x in f[6].split(" | ")]})
    return out


def page_items() -> dict:
    return {json.loads(l)["id"]: json.loads(l) for l in open(E.DATA / "ticks.key.jsonl")}


def move_text(r: dict, effects: list[str], answer: str | None = None) -> str:
    b = chess.Board(r["fen"])
    line = MK1.numbered_line(r["fen"], [r["uci"]] + list(r.get("stored_after") or [])[:11])
    effs = "\n".join(f"  {k}. {p}" for k, p in enumerate(effects, 1))
    out = (f"=== {r['id']}\nFEN: {r['fen']} ({'White' if b.turn else 'Black'} to move)\n{MK1.board_text(b)}\n"
           f"The move: {r['san']}\nThe engine's line from the move: {line}\nIts effects:\n{effs}\n")
    if answer:
        out += f"THE OWNER'S ANSWER: {answer}\n"
    return out


def his_answer(t: dict) -> str:
    if t["none"]:
        return "none (say nothing)"
    s = f"include {','.join(map(str, sorted(t['inc'])))}"
    return s + (f"; main {t['main']}" if t["main"] else "; no star")


def read1_text() -> str:
    rows = []
    for l in open(READ1):
        if not l.startswith("| F"):
            continue
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        rows.append(f"{c[0]} {c[2]}: \"{c[3]}\"  his read: true {c[5]}, worth saying {c[6]}" + (f"; his note: \"{c[7]}\"" if c[7] else ""))
    return ("HIS READ OF AN EARLIER ROUND (EFFECTS-1, 20 lines; one or two effects a line, older wording; true: ok / partly / wrong; worth "
            "saying: yes / no; his notes show what he thought was missing):\n" + "\n".join(rows) + "\n")


def teaching_text() -> str:
    ticks = parse_ticks()
    page = page_items()
    teach = [t for t in sorted(ticks) if ticks[t]["role"] == "T"]
    parts = [QUESTION, f"HIS NOTES WITH HIS ANSWERS (verbatim):\n{NOTES}\n", read1_text(),
             "HIS 25 TEACHING MOVES (the effects as he saw them, and his answer):\n"]
    for t in teach:
        parts.append(move_text(page[t], [e["phrase"] for e in page[t]["effects"]], his_answer(ticks[t])))
    return "\n".join(parts)


def cmd_build(size: int = 35):
    ticks = parse_ticks()
    page = page_items()
    held = [t for t in sorted(ticks) if ticks[t]["role"] == "H"]
    teach = teaching_text()
    parts = [held[i:i + size] for i in range(0, len(held), size)]
    for p, chunk in enumerate(parts, 1):
        txt = [f"EFFECTS-2B, labels, part {p} of {len(parts)}: {len(chunk)} moves to label.\n", teach, ANSWER,
               "\nTHE MOVES TO LABEL:\n"]
        txt += [move_text(page[t], [e["phrase"] for e in page[t]["effects"]]) for t in chunk]
        txt.append(ANSWER)
        (E.DATA / f"labels.part{p}.txt").write_text("\n".join(txt))
    print(f"built labels: {len(held)} held-back moves in {len(parts)} parts of at most {size}")


def read_labels(rnd: str = "labels") -> dict:
    """id -> labeller -> (inc set, main or None)."""
    out: dict = defaultdict(dict)
    for path in sorted((E.SCRATCH / rnd).glob("l*.p*.tsv")):
        lb = path.name.split(".")[0]
        for line in open(path):
            f = [x.strip() for x in line.rstrip("\n").split("\t")]
            if len(f) < 2 or not re.fullmatch(r"[A-Z]\d{3}", f[0]):
                continue
            if f[1].lower().startswith("none"):
                out[f[0]][lb] = (set(), None)
                continue
            inc = {int(x) for x in re.findall(r"\d+", f[1])}
            m = re.findall(r"\d+", f[2]) if len(f) > 2 else []
            out[f[0]][lb] = (inc, int(m[0]) if m and int(m[0]) in inc else None)
    return out


def majority(labs: dict, n: int) -> tuple[set, int | None]:
    inc = {k for k in range(1, n + 1) if sum(k in v[0] for v in labs.values()) >= 2}
    if not inc:
        return set(), None
    stars = Counter(v[1] for v in labs.values() if v[1] in inc)
    if not stars:
        return inc, min(inc)
    best = max(stars.values())
    return inc, min(k for k, c in stars.items() if c == best)


def kappa(pairs) -> float:
    n = len(pairs)
    if not n:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    pa = sum(a for a, _ in pairs) / n
    pb = sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def score(ticks: dict, pred: dict, ids: list[str], drop=lambda t, k, tag: False) -> dict:
    """pred: id -> (inc set, main). Agreement per (move, effect), kappa, the main effect's match."""
    pairs, fam = [], defaultdict(list)
    mains = 0
    for t in ids:
        tags = ticks[t]["tags"]
        inc, main = pred[t]
        for k, tag in enumerate(tags, 1):
            if drop(t, k, tag):
                continue
            p = (k in ticks[t]["inc"], k in inc)
            pairs.append(p)
            fam[tag].append(p)
        mains += (ticks[t]["main"] == main)
    agree = sum(a == b for a, b in pairs)
    return {"n": len(pairs), "agree": agree, "kappa": kappa(pairs), "mains": mains, "moves": len(ids), "fam": fam,
            "his_inc": sum(a for a, _ in pairs), "pred_inc": sum(b for _, b in pairs)}


def fmt(s: dict) -> str:
    lo, hi = MK1.wilson(s["agree"], s["n"])
    mlo, mhi = MK1.wilson(s["mains"], s["moves"])
    return (f"agreement {s['agree']}/{s['n']} = {s['agree'] / s['n']:.3f} [{lo:.3f}, {hi:.3f}], kappa {s['kappa']:.3f}; "
            f"main {s['mains']}/{s['moves']} = {s['mains'] / s['moves']:.3f} [{mlo:.3f}, {mhi:.3f}]; included: his {s['his_inc']}, "
            f"theirs {s['pred_inc']}")


KS = lambda t, k, tag: tag in ("N3", "K")          # noqa: E731  without king safety
MOBILITY = lambda t, k, tag: tag == "A"            # noqa: E731  without mobility and scope
T105 = lambda t, k, tag: t == "T105" and k == 3    # noqa: E731  T105's false third effect


def cmd_tally(rnd: str = "labels"):
    ticks = parse_ticks()
    held = [t for t in sorted(ticks) if ticks[t]["role"] == "H"]
    labs = read_labels(rnd)
    missing = [t for t in held if len(labs.get(t, {})) < 3]
    print(f"# EFFECTS-2B C1 (2026-12-04): Claude labellers against his ticks on his {len(held)} held-back moves "
          f"({sum(len(ticks[t]['tags']) for t in held)} effects), the wording he saw; three labellers; included when 2 of 3 include; "
          f"Wilson 95 %; the bar 0.85 on agreement (the point estimate)")
    if missing:
        print(f"moves with fewer than three labels: {len(missing)} {missing[:10]}")
    ids = [t for t in held if t not in missing]
    pred = {t: majority(labs[t], len(ticks[t]["tags"])) for t in ids}
    s = score(ticks, pred, ids)
    verdict = "MEETS the bar" if s["agree"] / s["n"] >= 0.85 else f"MISSES the bar by {0.85 - s['agree'] / s['n']:.3f}"
    print(f"the majority of three: {fmt(s)}  -> {verdict}")
    for name, drop in (("without T105's false third effect", T105), ("without king safety (N3, K)", KS),
                       ("without mobility and scope (A)", MOBILITY),
                       ("without both", lambda t, k, tag: KS(t, k, tag) or MOBILITY(t, k, tag))):
        print(f"  {name}: {fmt(score(ticks, pred, ids, drop))}")
    for lb in ("l1", "l2", "l3"):
        p1 = {t: labs[t][lb] for t in ids if lb in labs[t]}
        s1 = score(ticks, {t: p1.get(t, (set(), None)) for t in ids}, ids)
        print(f"  labeller {lb}: {fmt(s1)}")
    print("\nper family (the page's effects): his included / pairs, agreement")
    for tag in sorted(s["fam"], key=lambda x: (x[0] != "N", x)):
        ps = s["fam"][tag]
        a = sum(x == y for x, y in ps)
        lo, hi = MK1.wilson(a, len(ps))
        print(f"  {tag:3s} {FAMILY[tag]:38s} pairs {len(ps):3d}  his included {sum(x for x, _ in ps):3d}  labellers included "
              f"{sum(y for _, y in ps):3d}  agreement {a}/{len(ps)} = {a / len(ps):.3f} [{lo:.3f}, {hi:.3f}]")
    print("\nwhere they differ (move: his answer | the labellers' majority | each labeller):")
    for t in ids:
        his = ticks[t]
        inc, main = pred[t]
        if inc != his["inc"] or main != his["main"]:
            each = "  ".join(f"{lb} {sorted(v[0]) or 'none'}/{v[1]}" for lb, v in sorted(labs[t].items()))
            print(f"  {t} tags {his['tags']}: his {sorted(his['inc']) or 'none'}/{his['main']} | majority {sorted(inc) or 'none'}/{main} | {each}")



BULK_NOTE = """THE MOVES TO LABEL use the newer wording, changed after his notes: "saves your X" (a piece or pawn that would have been lost is
no longer), "puts your X on a more active square" / "opens up your X" (more safe squares for the moved piece / for pieces that did not
move), "aims your X at their king" / "opens your X's line to their king" / "puts your X on a more active square, aimed at their king"
(a piece newly bearing on the squares around their king), "opens the F-file for your rook" / "closes the F-file on their rook" (a pawn move
that changes the rook's file), and a new effect "threatens mate in one". The teaching moves above show the older wording he saw; judge
the newer wording by the same taste (his notes say what he thought of the older one).
"""


def shown_b(e: dict, failed: set[str]) -> bool:
    """An effect B says that may be shown: its markers' set passed (part one's sets all passed; B6's: S1-S6)."""
    from tools.effects2 import marks3 as M3
    if e["tag"] == "M":
        return "S6" not in failed
    return not any(M3.in_set(e, s) for s in failed)


def cmd_bulk_draw(failed: str = ""):
    from tools.effects2 import effects as EF
    from tools.effects2 import marks3 as M3
    bad = {s for s in failed.split(",") if s}
    d = EF.load2b()
    items = M3.moves_by_key()
    seen = M3.seen_games(exclude=("bulk.key.jsonl",))
    pools = {"his": [], "lichess": []}
    for n in range(len(d["i"])):
        if d["half"][n] != 0:
            continue
        key, ply, form = d["keys"][n]
        if key in seen:
            continue
        shown = [k for k, e in enumerate(d["effects"][n]) if shown_b(e, bad)]
        if not shown:
            continue
        src = "lichess" if d["source"][n] == "lichess" else "his"
        pools[src].append((E.sha(f"effects2b-bulk:{key}:{ply}:{form}"), n, shown))
    chosen = []
    for src in ("his", "lichess"):
        games = set()
        for _, n, shown in sorted(pools[src]):
            if len([c for c in chosen if c["src"] == src]) >= 200:
                break
            key = d["keys"][n][0]
            if key in games:
                continue
            games.add(key)
            it = items[tuple(d["keys"][n])]
            chosen.append({"src": src, "key": it["key"], "ply": it["ply"], "form": it["form"], "source": it["source"], "fen": it["fen"],
                           "uci": it["uci"], "san": it["san"], "stored_after": it["stored_after"], "shown": shown,
                           "effects": [d["effects"][n][k]["phrase"] for k in shown]})
    chosen.sort(key=lambda s: E.sha(f"effects2b-bulk-part:{s['key']}:{s['ply']}:{s['form']}"))
    for m, s in enumerate(chosen, 1):
        s["id"] = f"U{m:03d}"
    with open(E.DATA / "bulk.key.jsonl", "w") as f:
        for s in chosen:
            f.write(json.dumps(s) + "\n")
    (E.SCRATCH / "bulk.set.txt").write_text("# id\tsource\tplatform game id\tply\tform\tmove\teffects shown\n" + "".join(
        f"{s['id']}\t{s['src']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\t{' | '.join(s['effects'])}\n" for s in chosen))
    print(f"# EFFECTS-2B C2 (2026-12-04): the bulk, half A, one move per game, none from a game any round or page used; sets left out: "
          f"{sorted(bad) or 'none'}")
    print(f"available moves: his {len(pools['his'])}, Lichess {len(pools['lichess'])}; drawn {len(chosen)} "
          f"(his {sum(c['src'] == 'his' for c in chosen)}, Lichess {sum(c['src'] == 'lichess' for c in chosen)}); "
          f"effects shown {sum(len(c['effects']) for c in chosen)}")
    print("effects per move: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(len(c['effects']) for c in chosen).items())))


def cmd_bulk_build(size: int = 40):
    teach = teaching_text()
    items = [json.loads(l) for l in open(E.DATA / "bulk.key.jsonl")]
    parts = [items[i:i + size] for i in range(0, len(items), size)]
    for p, chunk in enumerate(parts, 1):
        txt = [f"EFFECTS-2B, bulk labels, part {p} of {len(parts)}: {len(chunk)} moves to label.\n", teach, ANSWER, BULK_NOTE,
               "\nTHE MOVES TO LABEL:\n"]
        txt += [move_text(s, s["effects"]) for s in chunk]
        txt.append(ANSWER)
        (E.DATA / f"bulk.part{p}.txt").write_text("\n".join(txt))
    print(f"built bulk: {len(items)} moves in {len(parts)} parts of at most {size}")


def cmd_bulk_tally():
    """C2's labels as read: moves labelled, said nothing, effects included, and the rate of inclusion by B's effect kind."""
    from tools.effects2 import effects as EF
    items = [json.loads(l) for l in open(E.DATA / "bulk.key.jsonl")]
    labs = read_labels("bulk")
    d = EF.load2b()
    pos = {tuple(k): n for n, k in enumerate(d["keys"])}
    got = [s for s in items if s["id"] in labs]
    none = sum(1 for s in got if not next(iter(labs[s["id"]].values()))[0])
    by = defaultdict(lambda: [0, 0])
    for s in got:
        inc = next(iter(labs[s["id"]].values()))[0]
        effs = d["effects"][pos[(s["key"], s["ply"], s["form"])]]
        for j, k in enumerate(s["shown"], 1):
            e = effs[k]
            kind = e["tag"] + ("/" + "+".join(c for c in e.get("classes", []) if c.startswith("B")) if any(
                c.startswith("B") for c in e.get("classes", [])) else "")
            by[kind][1] += 1
            by[kind][0] += j in inc
    tot = sum(v[1] for v in by.values())
    inc_n = sum(v[0] for v in by.values())
    print(f"# EFFECTS-2B C2 (2026-12-04): the bulk's labels (one labeller a part, 10 parts); labelled {len(got)} of {len(items)} moves "
          f"(his {sum(s['src'] == 'his' for s in got)}, Lichess {sum(s['src'] == 'lichess' for s in got)}); said nothing {none}; "
          f"effects shown {tot}, included {inc_n}")
    print("by effect kind (tag / B's class): included / shown")
    for k, (i, n) in sorted(by.items(), key=lambda kv: -kv[1][1]):
        print(f"  {k:14s} {i:4d} / {n:4d}")


if __name__ == "__main__":
    a = sys.argv[1:]
    {"build": lambda: cmd_build(int(a[1]) if len(a) > 1 else 35), "tally": lambda: cmd_tally(a[1] if len(a) > 1 else "labels"),
     "bulk-draw": lambda: cmd_bulk_draw(a[1] if len(a) > 1 else ""),
     "bulk-build": lambda: cmd_bulk_build(int(a[1]) if len(a) > 1 else 40), "bulk-tally": cmd_bulk_tally}[a[0]]()
