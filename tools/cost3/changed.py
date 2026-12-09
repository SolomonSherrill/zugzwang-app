"""COST-3 D: the texts the two fixes (the cap, the trigger) changed or added, over every move of his the app gives a cost to, and the
seeded 40 a fresh checker replays (EXPLANATIONS.md "COST-3", D).

    python tools/cost3/changed.py [--n 40] [--seed cost3-check] [--exclude review/scratch/cost3/d_set.txt]

The moves are COST-2's items (.work/cost2/items2.jsonl: the stored lines and their reads), in the app's sets: M (a mistake with no card
or an under-explained one, the opening or the endgame) and L (a bad move's good-and-bad line). Each text is made as the app makes it
(`zugzwang/core/cost/item.say`) with the fixes off (`events.CAP`, `tactics.TRIGGER`) and on. A text is "changed or added" where the fixes'
text is not empty and differs. Under the cap a line can need a read COST-2 never made (a stable read for a forecast): such texts are
counted apart ("needs a read"); no read is made here, so such a text is drawn as it reads without it (the app makes the read at run
time).
The draw: by sha1(seed + ":" + game id + ":" + ply + ":" + set), M opening 13, M endgame 13, L 14, one per game; --exclude leaves out
the games of an earlier draw. Writes review/scratch/cost3/<prefix>_changed.out (the counts and the set, keyed by platform game id and ply)
and .work/cost3/<prefix>_items.json (each drawn item, its lines in UCI and SAN, both texts, for the checker).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.cost2 import common as C  # noqa: E402

WANT = {"M opening": 13, "M endgame": 13, "L": 14}
PIDS = C.MAIN / ".work" / "cost3" / "pids.txt"


def build(o: dict, sets: list[str]) -> dict:
    it = {k: v for k, v in o.items() if k != "lines"}
    it["sets"] = sets
    it["lines"] = {r: {"root": lj["root"], "ucis": lj["ucis"], "x": lj["x"], "sc": lj.get("sc"),
                       "sc_how": lj.get("sc_how") or ("copied" if lj.get("sc") is not None else None), "stable": lj.get("stable")}
                   for r, lj in o["lines"].items() if r in ("punish", "missed")}
    return it


def texts(it: dict, on: bool) -> dict:
    from zugzwang.core.cost import events as EV
    from zugzwang.core.cost import item as IT
    from zugzwang.core.cost import tactics as TA
    EV.CAP, TA.TRIGGER = on, on
    try:
        return IT.say(json.loads(json.dumps(it)))
    finally:
        EV.CAP, TA.TRIGGER = True, True


def fix_of(after: str) -> str:
    return "trigger" if (" hit your " in after or "uncover an attack on your" in after) else "cap"


def sans(root: str, ucis: list[str]) -> list[str]:
    import chess
    b = chess.Board(root)
    out = []
    for u in ucis:
        m = chess.Move.from_uci(u)
        n = b.fullmove_number
        out.append(f"{n}. {b.san(m)}" if b.turn == chess.WHITE else f"{n}... {b.san(m)}")
        b.push(m)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="cost3-check")
    ap.add_argument("--prefix", default="d")
    ap.add_argument("--exclude", action="append", default=[])
    a = ap.parse_args()
    from zugzwang.core.cost import item as IT
    t0 = time.time()
    load0 = C.load_avg()
    excl = set()
    for p in a.exclude:
        for ln in open(p):
            if ln.strip() and not ln.startswith("#"):
                excl.add(ln.split()[1])
    counts: dict = {}
    cands: dict = {k: [] for k in WANT}
    n_items = 0
    with open(C.DATA / "items2.jsonl") as f:
        for ln in f:
            o = json.loads(ln)
            sets = ((["M"] if "M" in o["kinds"] and o.get("m_kind") != "explained" and o["phase"] in IT.M_PHASES else [])
                    + (["L"] if "L" in o["kinds"] else []))
            if not sets:
                continue
            n_items += 1
            it = build(o, sets)
            before, after = texts(it, False), texts(it, True)
            for s in sets:
                k = "sentence" if s == "M" else "line"
                name = f"M {o['phase']}" if s == "M" else "L"
                c = counts.setdefault(name, {"moves": 0, "said before": 0, "said after": 0, "changed": 0, "added": 0,
                                             "silenced": 0, "trigger": 0, "cap": 0, "needs a read": 0})
                c["moves"] += 1
                c["said before"] += before[k] is not None
                c["said after"] += after[k] is not None
                if before[k] == after[k]:
                    continue
                if after[k] is None:
                    c["silenced"] += 1
                    continue
                c["changed" if before[k] is not None else "added"] += 1
                c[fix_of(after[k])] += 1
                cands[name].append((C.sha(f"{a.seed}:{o['key']}:{o['ply']}:{s}"), o, s, before[k], after[k]))
            # under the cap, a forecast may need a read COST-2 never made
            from zugzwang.core.cost import events as EV
            from zugzwang.core.cost import tactics as TA
            EV.CAP, TA.TRIGGER = True, True
            if IT.needs_stable(json.loads(json.dumps(it))) or IT.needs_end(json.loads(json.dumps(it))):
                for s in sets:
                    counts[f"M {o['phase']}" if s == "M" else "L"]["needs a read"] += 1
    drawn, games = [], set(excl)
    for name, want in WANT.items():
        got = 0
        for _h, o, s, b, af in sorted(cands[name], key=lambda x: x[0]):
            if got >= want:
                break
            if str(o["key"]) in games:
                continue
            games.add(str(o["key"]))
            drawn.append((name, o, s, b, af))
            got += 1
    out_items = []
    for name, o, s, b, af in drawn:
        it = build(o, [s])
        out_items.append({"set": name, "game": str(o["key"]), "ply": o["ply"], "label": o["label"], "phase": o["phase"],
                          "fen": o["fen"], "move": __import__("zugzwang.core.cost.cards1", fromlist=["x"]).move_label(o["fen"], o["uci"]),
                          "today": o.get("today"), "before": b, "after": af, "fix": fix_of(af),
                          "lines": {r: {"root": lj["root"], "x": lj["x"], "ucis": lj["ucis"], "sans": sans(lj["root"], lj["ucis"]),
                                        "end_read_X_pawns": lj["sc"], "stable_read_X_pawns": lj["stable"]}
                                    for r, lj in it["lines"].items()}})
    (C.MAIN / ".work" / "cost3").mkdir(parents=True, exist_ok=True)
    json.dump(out_items, open(C.MAIN / ".work" / "cost3" / f"{a.prefix}_items.json", "w"), indent=1)
    out = [f"# COST-3 D changed.py ({time.strftime('%Y-%m-%d')}): his moves in the app's sets {n_items} (COST-2's items2.jsonl, every game "
           f"of his); each text with the cap and the trigger off and on; {time.time() - t0:.0f} s, no engine; load {load0} -> "
           f"{C.load_avg()}",
           "# set: moves, said before, said after, changed, added, silenced; of the changed and added, by fix (trigger, cap); "
           "moves whose texts under the cap need a read COST-2 never made"]
    for name, c in counts.items():
        out.append(f"{name}: moves {c['moves']}, said before {c['said before']}, said after {c['said after']}, changed {c['changed']}, "
                   f"added {c['added']}, silenced {c['silenced']}; trigger {c['trigger']}, cap {c['cap']}; needs a read {c['needs a read']}")
    out.append(f"# the draw (seed {a.seed!r}; one per game; excluded games {len(excl)}): set, platform game id, ply, label, fix")
    for i, x in enumerate(out_items, 1):
        out.append(f"{i} {x['game']} ply {x['ply']} {x['set']} {x['label']} {x['fix']}")
    Path(ROOT / "review" / "scratch" / "cost3" / f"{a.prefix}_changed.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
