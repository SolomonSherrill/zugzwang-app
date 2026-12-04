"""EFFECTS-3 C1: why EFFECTS-2B's rounds leaned early (EVAL.md "EFFECTS-3", C1). No engine.

    python tools/effects3/phases.py lean     # stage by stage, his moves by phase and ply band -> review/scratch/effects3/lean.out
    python tools/effects3/phases.py draw     # C2: 30 middlegame + 30 endgame lines, unseen games of his; C5: his read's 10
                                             # -> .work/effects3/phases.key.jsonl, read.key.jsonl; review/scratch/effects3/phases.set.txt, phases_draw.out
    python tools/effects3/phases.py build    # the markers' parts (one per phase): .work/effects3/phases.partN.txt
    python tools/effects3/phases.py build3   # the third marker's part (where m1 and m2 disagree): .work/effects3/phases.part3.txt
    python tools/effects3/phases.py tally    # review/scratch/effects3/phases/m{1,2,3}.p{N}.tsv -> the table per phase (phases.out)

The stages (fixed in the plan before any count): (a) EVAL-0's moves of his games (sources "owner" and "his"); (b) those EFFECTS-2B
computed effects for; (c) with at least one effect; (d) with a line by the kept selector; (e) those E's and F's draws could take (half B,
games unseen then, at least one effect; E any source, F his games); (f) what E's 60 and F's 20 drew. Phase: EFFECTS-2B's (the stored
one, Lichess's divider). The cause named: the stage where the later phases' share falls most.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.effects2 import common as E  # noqa: E402

SCRATCH = ROOT / "review" / "scratch" / "effects3"
PHASES = ("opening", "middlegame", "endgame")
BANDS = ((0, 19), (20, 39), (40, 59), (60, 10 ** 6))


def band(ply: int) -> str:
    for lo, hi in BANDS:
        if lo <= ply <= hi:
            return f"{lo}-{hi}" if hi < 10 ** 6 else f"{lo}+"
    return "?"


def row(name: str, items: list[tuple[str, int]]) -> str:
    n = len(items)
    ph = Counter(p for p, _ in items)
    bd = Counter(band(k) for _, k in items)
    later = ph["middlegame"] + ph["endgame"]
    plies = sorted(k for _, k in items)
    med = plies[n // 2] if n else 0
    return (f"{name}\t{n}\t" + "\t".join(f"{ph[p]}" for p in PHASES) + f"\t{later / max(n, 1):.3f}\t"
            + "\t".join(f"{bd[band(lo)]}" for lo, _ in BANDS) + f"\t{med}\t{plies[-1] if plies else 0}")


def cmd_lean() -> int:
    t0 = time.time()
    from tools.effects2 import choose as CH
    from tools.effects2 import effects as EF
    from tools.effects2 import marks3 as M3
    d = EF.load2b()
    his = ("owner", "his")
    moves = [json.loads(l) for l in open(E.E1.EVAL0 / "moves.jsonl")]
    pos = {tuple(k): n for n, k in enumerate(d["keys"])}
    a = [(m, pos.get((m["key"], m["ply"], m["form"]))) for m in moves if m["source"] in his]
    ph = lambda n: d["phase"][n]  # noqa: E731
    sa = [(ph(n) if n is not None else (m.get("phase") or m.get("bphase")), m["ply"]) for m, n in a]
    sb = [(ph(n), m["ply"]) for m, n in a if n is not None]
    sc = [(ph(n), m["ply"]) for m, n in a if n is not None and d["effects"][n]]
    cfg = json.load(open(E.DATA / "select.json"))
    data = CH.Data()
    sel = CH.kept_selector()
    sd = []
    for m, n in a:
        if n is None or not d["effects"][n]:
            continue
        rows, mv = data.effect_rows(tuple(d["keys"][n]))
        inc, _ = sel(rows, CH.features(rows, mv))
        if inc:
            sd.append((ph(n), m["ply"]))
    seen_e = M3.seen_games(exclude=("lines.key.jsonl", "read2b.key.jsonl"))
    seen_f = M3.seen_games(exclude=("read2b.key.jsonl",))
    ee, ef_, ee_his = [], [], []
    for n, k in enumerate(d["keys"]):
        if d["half"][n] != 1 or not d["effects"][n]:
            continue
        if k[0] not in seen_e:
            ee.append((ph(n), k[1]))
            if d["source"][n] in his:
                ee_his.append((ph(n), k[1]))
        if k[0] not in seen_f and d["source"][n] in his:
            ef_.append((ph(n), k[1]))
    drawn_e = [json.loads(l) for l in open(E.DATA / "lines.key.jsonl")]
    drawn_f = [json.loads(l) for l in open(E.DATA / "read2b.key.jsonl")]
    fe = [(ph(pos[(s["key"], s["ply"], s["form"])]), s["ply"]) for s in drawn_e]
    ff = [(ph(pos[(s["key"], s["ply"], s["form"])]), s["ply"]) for s in drawn_f]
    games_e = Counter(k[0] for n, k in enumerate(d["keys"]) if d["half"][n] == 1 and d["effects"][n] and k[0] not in seen_e)
    hb_all = [(ph(n), k[1]) for n, k in enumerate(d["keys"]) if d["half"][n] == 1 and d["effects"][n]]
    hb_his = [(ph(n), k[1]) for n, k in enumerate(d["keys"]) if d["half"][n] == 1 and d["effects"][n] and d["source"][n] in his]
    out = [f"# EFFECTS-3 C1 ({time.strftime('%Y-%m-%d')}): why EFFECTS-2B's rounds leaned early; his moves (sources owner and his) unless "
           f"said; phase by EFFECTS-2B's (Lichess's divider); the kept selector {cfg['kept']} R0 {cfg['R0']} R1 {cfg['R1']}",
           "# stage\tmoves\topening\tmiddlegame\tendgame\tlater share\tply 0-19\t20-39\t40-59\t60+\tmedian ply\tlatest ply",
           row("(a) EVAL-0's moves", sa), row("(b) effects computed", sb), row("(c) at least one effect", sc),
           row("(d) a line by the kept selector", sd),
           row("half B, at least one effect, every source", hb_all), row("half B, at least one effect, his", hb_his),
           row("(e) E's pool (half B, unseen, every source)", ee), row("(e) E's pool, his", ee_his),
           row("(e) F's pool (half B, unseen, his)", ef_),
           row("(f) E's 60 drawn", fe), row("(f) F's 20 drawn", ff),
           f"E's pool: {len(games_e)} games, {sum(games_e.values())} moves (EFFECTS-2B reported 4108 moves); F's pool {len(ef_)} moves "
           f"(reported 2176)", f"{time.time() - t0:.0f}s, load {E.load_avg()}"]
    SCRATCH.mkdir(parents=True, exist_ok=True)
    (SCRATCH / "lean.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


# ---------------------------------------------------------------- C2: the markers' draw; C5: his read's draw

DATA = E.MAIN / ".work" / "effects3"
LATER = ("middlegame", "endgame")
PER_PHASE = 30
READ_PER_PHASE = 5
BAR = 0.90


def _draw(prefix: str, per: int, used: set[str], st, seen: set[str]) -> tuple[list[dict], dict]:
    """per lines a later phase from his games, one per game (none in used or seen), half B first then half A, in the order of
    sha1(prefix + ":" + key + ":" + ply + ":" + form); the line by the core's move_line (as the app has it), a move with none skipped."""
    from zugzwang.core.move_effects.line import move_line
    moves = [json.loads(l) for l in open(E.E1.EVAL0 / "moves.jsonl")]
    # the move before, for the markers, from EFFECTS-1's cards (the file the line's inputs come from: `prev_capture_on`): EVAL-0's
    # "his" rows carry none (C2's first parts left it out on 14 items: EVAL.md "EFFECTS-3", C's results; C's checker, round 1)
    before = {}
    for l in open(E.MAIN / ".work" / "effects1" / "cards.jsonl"):
        c = json.loads(l)
        if c.get("prev_uci"):
            before[(c["key"], c["ply"])] = c["prev_uci"]
    d = st.d2b
    chosen: list[dict] = []
    got = {p: 0 for p in LATER}
    info = {}
    for half in (1, 0):
        cand = []
        for m in moves:
            if m["source"] not in ("owner", "his") or m["half"] != half or m["key"] in seen:
                continue
            n = st.pos2b.get((m["key"], m["ply"], m["form"]))
            if n is None or d["phase"][n] not in LATER:
                continue
            cand.append((E.sha(f"{prefix}:{m['key']}:{m['ply']}:{m['form']}"), m, d["phase"][n]))
        cand.sort(key=lambda c: c[0])
        info[f"half {'B' if half else 'A'} candidates"] = {p: sum(c[2] == p for c in cand) for p in LATER}
        info[f"half {'B' if half else 'A'} games"] = len({c[1]["key"] for c in cand})
        for _, m, phase in cand:
            if all(got[p] >= per for p in LATER):
                break
            if got[phase] >= per or m["key"] in used:
                continue
            inp = st.inputs((m["key"], m["ply"], m["form"]))
            san = inp.pop("san")
            line = move_line(**inp)
            if not line:
                continue
            used.add(m["key"])
            got[phase] += 1
            chosen.append({"key": m["key"], "ply": m["ply"], "form": m["form"], "source": m["source"], "half": half, "phase": phase,
                           "fen": m["fen"], "uci": m["uci"], "san": san, "stored_after": m["stored_after"], "line": line,
                           "sentence": f"{san} {line}.", "prev_uci": m.get("prev_uci") or before.get((m["key"], m["ply"])), "card_says": inp["card_says"]})
        info[f"after half {'B' if half else 'A'}"] = dict(got)
        if all(got[p] >= per for p in LATER):
            break
    return chosen, info


def cmd_draw() -> int:
    from tools.effects2 import marks3 as M3
    from tools.effects3.core_check import Store
    t0 = time.time()
    st = Store()
    seen = M3.seen_games()
    used: set[str] = set()
    marks, info = _draw("effects3-phases", PER_PHASE, used, st, seen)
    read, rinfo = _draw("effects3-read", READ_PER_PHASE, used, st, seen)
    marks.sort(key=lambda s: (LATER.index(s["phase"]), E.sha(f"effects3-part:{s['key']}:{s['ply']}:{s['form']}")))
    for k, s in enumerate(marks, 1):
        s["id"] = f"P{k:03d}"
    read.sort(key=lambda s: (LATER.index(s["phase"]), E.sha(f"effects3-readorder:{s['key']}:{s['ply']}")))
    for k, s in enumerate(read, 1):
        s["id"] = f"L{k:02d}"
    DATA.mkdir(parents=True, exist_ok=True)
    for name, rows in (("phases", marks), ("read", read)):
        with open(DATA / f"{name}.key.jsonl", "w") as f:
            for s in rows:
                f.write(json.dumps(s) + "\n")
    SCRATCH.mkdir(parents=True, exist_ok=True)
    head = "# id\tphase\thalf\tsource\tplatform game id\tply\tform\tmove\tsentence\n"
    for name, rows in (("phases", marks), ("read", read)):
        (SCRATCH / f"{name}.set.txt").write_text(head + "".join(
            f"{s['id']}\t{s['phase']}\t{'B' if s['half'] else 'A'}\t{s['source']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\t"
            f"{s['sentence']}\n" for s in rows))
    out = [f"# EFFECTS-3 C2 and C5 ({time.strftime('%Y-%m-%d')}): the later phases' lines from unseen games of his (the core's line, R15 on), "
           f"one per game; seen games {len(seen)}",
           f"markers' round: {len(marks)} lines: " + ", ".join(f"{p} {sum(s['phase'] == p for s in marks)}" for p in LATER)
           + "; from half B " + str(sum(s['half'] == 1 for s in marks)) + ", half A " + str(sum(s['half'] == 0 for s in marks)),
           f"  the draw: {info}",
           f"his read: {len(read)} lines: " + ", ".join(f"{p} {sum(s['phase'] == p for s in read)}" for p in LATER)
           + "; from half B " + str(sum(s['half'] == 1 for s in read)) + ", half A " + str(sum(s['half'] == 0 for s in read)),
           f"  the draw: {rinfo}",
           "lines by ply: " + ", ".join(f"{p} median ply {sorted(s['ply'] for s in marks if s['phase'] == p)[len([s for s in marks if s['phase'] == p]) // 2] if any(s['phase'] == p for s in marks) else '-'}" for p in LATER),
           f"{time.time() - t0:.0f}s, load {E.load_avg()}"]
    (SCRATCH / "phases_draw.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


GLOSSARY_R15 = """
EFFECTS-3's change (this holds for these sentences, over "saves your X" above):
- "saves your X": before the move your X would be lost (the other side's capture on it wins material by the exchange count); the move is
  your X itself moving away, and on its new square it is no longer lost.
- "defends your X": before the move your X would be lost; after the move it no longer is, because the move gave it a new defender: the
  moved piece now defends it, or the move cleared the line of another piece of yours that now defends it.
- "takes back the X": the move before this one (given with the item) captured on the square this move captures on.
"""


def item_text(s: dict) -> str:
    from tools.effects1 import marks as MK1
    prev = ""
    if s.get("prev_uci"):
        import chess
        b = chess.Board(s["fen"])
        prev = f"The move before it (the other side's): {s['prev_uci']} (from-square, to-square)\n"
        del b
    return MK1.item_text(s).replace("The move: ", prev + "The move: ", 1)


def cmd_build() -> int:
    from tools.effects2 import marks3 as M3
    items = [json.loads(l) for l in open(DATA / "phases.key.jsonl")]
    for p, phase in enumerate(LATER, 1):
        chunk = [s for s in items if s["phase"] == phase]
        txt = [f"EFFECTS-3, round phases, part {p} of {len(LATER)} ({phase}): {len(chunk)} items.\n", M3.INSTRUCTIONS,
               M3.GLOSSARY_LINES, GLOSSARY_R15]
        txt += [item_text(s) for s in chunk]
        (DATA / f"phases.part{p}.txt").write_text("\n".join(txt))
    print(f"built: {len(items)} items in {len(LATER)} parts")
    return 0


def cmd_build3() -> int:
    """The third marker's part: the items where m1 and m2 disagree, in the item text as built now (C2's first parts left out the
    move before on 14 items; two of them, P049 and P050, are among the disagreements: EVAL.md "EFFECTS-3", C's results)."""
    from tools.effects2 import marks3 as M3
    marks = read_marks()
    items = [json.loads(l) for l in open(DATA / "phases.key.jsonl")]
    split = [s for s in items if len(marks.get(s["id"], {})) == 2 and verdict(marks[s["id"]]) is None]
    txt = [f"EFFECTS-3, round phases, the third marker: {len(split)} items.\n", M3.INSTRUCTIONS, M3.GLOSSARY_LINES, GLOSSARY_R15]
    txt += [item_text(s) for s in split]
    (DATA / "phases.part3.txt").write_text("\n".join(txt))
    print(f"built: {len(split)} items for the third marker: {' '.join(s['id'] for s in split)}")
    return 0


def read_marks() -> dict[str, dict[str, tuple[str, str]]]:
    marks: dict = {}
    for path in sorted((SCRATCH / "phases").glob("m*.p*.tsv")):
        mk = path.name.split(".")[0]
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].strip().startswith("P") and p[0].strip()[1:].isdigit():
                marks.setdefault(p[0].strip(), {})[mk] = (p[1].strip().lower(), p[2].strip() if len(p) > 2 else "")
    return marks


def verdict(m: dict) -> bool | None:
    """True: both of m1, m2 say yes, or 2 of 3; None while two disagree and no third has marked."""
    ys = [v[0] == "yes" for k, v in sorted(m.items())]
    if len(ys) < 2:
        return None
    if len(ys) == 2:
        return ys[0] if ys[0] == ys[1] else None
    return sum(ys) >= 2


def cmd_tally() -> int:
    from tools.effects1 import marks as MK1
    items = [json.loads(l) for l in open(DATA / "phases.key.jsonl")]
    marks = read_marks()
    out = [f"# EFFECTS-3 C3 ({time.strftime('%Y-%m-%d')}): the markers' round on the later phases' lines; two markers (m1, m2), a third (m3) "
           f"where they disagree; true = both yes, or 2 of 3; the bar 0.90 on true per phase (the point estimate), Wilson 95 % beside"]
    pending = [s["id"] for s in items if verdict(marks.get(s["id"], {})) is None]
    if pending:
        out.append(f"waiting for a verdict: {len(pending)} ({', '.join(pending)})")
    shown = []
    for phase in LATER:
        sub = [s for s in items if s["phase"] == phase]
        v = [verdict(marks.get(s["id"], {})) for s in sub]
        n, t = len(sub), sum(1 for x in v if x)
        lo, hi = MK1.wilson(t, n)
        agree = sum(1 for s in sub if len({x[0] for k, x in marks.get(s["id"], {}).items() if k in ("m1", "m2")}) == 1)
        third = sum(1 for s in sub if "m3" in marks.get(s["id"], {}))
        ok = n > 0 and t / n >= BAR
        shown += [phase] if ok else []
        out.append(f"{phase:11s} n {n}  true {t}/{n} = {t / max(n, 1):.3f} [{lo:.3f}, {hi:.3f}]  {'PASSES' if ok else 'MISSES'}  "
                   f"m1 and m2 agree {agree}, third marker on {third}")
    out.append(f"shown in: opening (EFFECTS-2B) + {', '.join(shown) if shown else 'no later phase'}")
    out.append("\nthe false items, with the markers' notes:")
    for s in items:
        if verdict(marks.get(s["id"], {})) is False:
            notes = " | ".join(f"{k}: {v[1][:240]}" for k, v in sorted(marks[s["id"]].items()) if v[0] == "no")
            out.append(f"  [{s['phase']}] {s['id']} {s['sentence']}\n      {notes}")
    out.append("\nthe items where m1 and m2 disagreed:")
    for s in items:
        m = marks.get(s["id"], {})
        if len({x[0] for k, x in m.items() if k in ("m1", "m2")}) == 2:
            out.append(f"  {s['id']} " + ", ".join(f"{k} {x[0]}" for k, x in sorted(m.items())))
    (SCRATCH / "phases.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit({"lean": cmd_lean, "draw": cmd_draw, "build": cmd_build, "build3": cmd_build3, "tally": cmd_tally}[sys.argv[1]]())
