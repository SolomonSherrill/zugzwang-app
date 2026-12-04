"""EFFECTS-3 B: the core's line (`zugzwang/core/move_effects/`) against the study's (EVAL.md "EFFECTS-3", B). No engine.

    python tools/effects3/core_check.py fixture   # the read's 20 and E's 60: inputs and lines into tests/fixtures/effects3_lines.json,
                                                  # each line from the core (R15 on) against the set's -> review/scratch/effects3/fixture.out
    python tools/effects3/core_check.py equiv [workers]   # every half-B move with an effect: the core's line (R15 off, then on)
                                                  # against the tools' kept selector on EFFECTS-2B's stored effects -> equiv.out
    python tools/effects3/core_check.py cost [n]  # the core's line per move, one process, with the load -> cost.out
Reads EVAL-0's and EFFECTS-1/2's data under ~/zugzwang/.work read only.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.effects2 import common as E  # noqa: E402

SCRATCH = ROOT / "review" / "scratch" / "effects3"
FIXTURE = ROOT / "tests" / "fixtures" / "effects3_lines.json"
#: the items R15's rule says "defends" of: R15 itself (a knight move covering the pawn) and E026 (a pawn push uncovering the queen's
#: cover of c7; found by this check, decided for the owner)
RENAMED = ("R15", "E026")


def sets() -> list[dict]:
    """The read's 20 (line without the move) and E's 60 (sentence with the move), keyed by platform game id + ply + form."""
    out = []
    for name in ("read2b.set.txt", "lines.set.txt"):
        for ln in open(ROOT / "review" / "scratch" / "effects2" / name):
            if ln.startswith("#") or not ln.strip():
                continue
            f = ln.rstrip("\n").split("\t")
            if name == "read2b.set.txt":
                iid, _src, key, ply, form, uci, sent = f
            else:
                iid, _set, key, ply, form, uci, sent = f
            out.append({"id": iid, "key": key, "ply": int(ply), "form": form, "uci": uci, "sentence": sent})
    return out


class Store:
    """EVAL-0's moves with EFFECTS-1's per-move card and previous capture and EFFECTS-2B's phase."""

    def __init__(self):
        from tools.effects1 import fixes as X
        from tools.effects2 import effects as EF
        self.ef = X.Effects()
        self.d2b = EF.load2b()
        self.pos2b = {tuple(k): n for n, k in enumerate(self.d2b["keys"])}

    def inputs(self, key) -> dict:
        i = self.ef.index[tuple(key)]
        it = self.ef.items[i]
        return {"fen": it["fen"], "uci": it["uci"], "after": it["stored_after"], "phase": self.d2b["phase"][self.pos2b[tuple(key)]],
                "prev_capture_on": self.ef.d["prev_capture_on"][i], "card_says": self.ef.d["card"][i] is not None,
                "san": it["san"]}


def cmd_fixture() -> int:
    from zugzwang.core.move_effects.line import move_line
    st = Store()
    rows, out = [], []
    same = diff = 0
    for s in sets():
        inp = st.inputs((s["key"], s["ply"], s["form"]))
        san = inp.pop("san")
        sent = s["sentence"]
        study = sent[len(san) + 1:].rstrip(".") if sent.startswith(san + " ") else sent.rstrip(".")
        got = move_line(**inp)
        expect = study.replace("saves your pawn", "defends your pawn") if s["id"] in RENAMED else study
        ok = got == expect
        same += ok
        diff += not ok
        out.append(f"{s['id']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{'same' if ok else 'DIFFERENT'}\t{san} {got}.\t(study: {sent})")
        rows.append({"id": s["id"], "key": s["key"], "ply": s["ply"], "form": s["form"], **inp, "san": san, "study": study,
                     "line": got})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(rows, indent=1) + "\n")
    SCRATCH.mkdir(parents=True, exist_ok=True)
    head = (f"# EFFECTS-3 B ({time.strftime('%Y-%m-%d')}): the core's line (R15 on) on the read's 20 and E's 60: as expected {same}, "
            f"different {diff} (expected: the study's line; R15's and E026's with \"defends\")\n# id\tplatform game id\tply\tform\tresult\tcore\tstudy\n")
    (SCRATCH / "fixture.out").write_text(head + "\n".join(out) + "\n")
    print(head.splitlines()[0])
    for ln in out:
        if "DIFFERENT" in ln:
            print(ln)
    return 0 if diff == 0 else 1


_ST = None


def _init():
    global _ST
    os.nice(5)
    from tools.effects2 import choose as CH
    _ST = (Store(), CH.Data(), CH.kept_selector())


def _one(key):
    from zugzwang.core.move_effects import effects as CE
    from zugzwang.core.move_effects.line import move_line
    from tools.effects2 import choose as CH
    st, data, sel = _ST
    text, _named = CH.line_of(data, key, sel)
    inp = st.inputs(key)
    inp.pop("san")
    off = move_line(**inp, switches=CE.ALL) or ""
    on = move_line(**inp) or ""
    return key, text, off, on, inp["phase"]


def cmd_equiv(workers: int = 5) -> int:
    t0 = time.time()
    from tools.effects2 import effects as EF
    d2b = EF.load2b()
    keys = [tuple(k) for k, h, e in zip(d2b["keys"], d2b["half"], d2b["effects"]) if h == 1 and e]
    with Pool(workers, initializer=_init) as pool:
        res = pool.map(_one, keys, chunksize=64)
    c_off, c_on = Counter(), Counter()
    ex_off, ex_on = [], []
    for key, text, off, on, ph in res:
        c_off[off == text] += 1
        if off != text:
            ex_off.append((key, text, off))
        if on != text:
            if on == text.replace("saves your", "defends your"):
                kind = "saves -> defends"
            elif "saves your" in text and "saves your" in on:
                kind = "saves narrowed"            # the moved unit's "saves" kept, a covered unit dropped (B's checker, round 1)
            elif "saves your" in text and "defends your" in on:
                kind = "saves -> defends, narrowed"   # "defends" of fewer units (B's checker, round 2)
            elif "saves your" in text:
                kind = "saves not said"
            else:
                kind = "other"
            c_on[kind] += 1
            ex_on.append((key, kind, text, on))
        else:
            c_on["same"] += 1
    lines = [f"# EFFECTS-3 B ({time.strftime('%Y-%m-%d')}): the core's line against the tools' kept selector (EFFECTS-2B's stored effects), "
             f"every half-B move with an effect: {len(res)} moves; {workers} workers, {time.time() - t0:.0f}s, load {E.load_avg()}",
             f"R15 off (the studies' switches): identical {c_off[True]}, different {c_off[False]}",
             "R15 on (the app's): " + ", ".join(f"{k} {v}" for k, v in sorted(c_on.items())),
             "", "# R15 off, every difference: platform game id, ply, form, tools, core"]
    lines += [f"{k[0]}\t{k[1]}\t{k[2]}\t{t}\t{o}" for k, t, o in ex_off]
    lines += ["", "# R15 on, every difference: platform game id, ply, form, kind, tools, core"]
    lines += [f"{k[0]}\t{k[1]}\t{k[2]}\t{kd}\t{t}\t{o}" for k, kd, t, o in ex_on]
    SCRATCH.mkdir(parents=True, exist_ok=True)
    (SCRATCH / "equiv.out").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:3]))
    return 0


def cmd_cost(n: int = 400) -> int:
    """The cost of the core's line, one process: n half-B moves in the order of sha1("effects3-cost:" + key), each from its board,
    move and stored line (everything the app computes at request time), timed per move; the load beside it."""
    from zugzwang.core.move_effects.line import move_line
    from tools.effects2 import effects as EF
    st = Store()
    d2b = EF.load2b()
    keys = sorted((E.sha(f"effects3-cost:{k[0]}:{k[1]}:{k[2]}"), tuple(k)) for k, h in zip(d2b["keys"], d2b["half"]) if h == 1)
    keys = [k for _, k in keys[:n]]
    inputs = []
    for k in keys:
        inp = st.inputs(k)
        inp.pop("san")
        inputs.append(inp)
    move_line(**inputs[0])                                  # imports and the evaluator built: not timed
    load0 = E.load_avg()
    t0 = time.perf_counter()
    said = 0
    for inp in inputs:
        said += move_line(**inp) is not None
    per = (time.perf_counter() - t0) / len(inputs)
    msg = (f"# EFFECTS-3 B ({time.strftime('%Y-%m-%d')}): the core's line, one process, {len(inputs)} half-B moves: {per * 1000:.1f} ms a move, "
           f"{per * 80:.2f} s an 80-ply game; a line on {said}; load before {load0}, after {E.load_avg()}")
    SCRATCH.mkdir(parents=True, exist_ok=True)
    (SCRATCH / "cost.out").write_text(msg + "\n")
    print(msg)
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit({"fixture": cmd_fixture, "equiv": lambda: cmd_equiv(int(a[1]) if len(a) > 1 else 5),
              "cost": lambda: cmd_cost(int(a[1]) if len(a) > 1 else 400)}[a[0]]())
