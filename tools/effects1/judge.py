"""EFFECTS-1 D: the judging round on half B (EVAL.md "EFFECTS-1", "D: the judging round"). No engine.

    python tools/effects1/judge.py build    # 60 lines per family and 60 trade-off lines apart: .work/effects1/judge.key.jsonl, judge.set.txt
    python tools/effects1/judge.py tally    # the markers' answers (review/scratch/effects1/judge/) -> judge.out

Every half-B move through the fixes F1-F22 (B's and C's) and C's rule (worth_rule.json, worth_effects.pkl); the line's family is its first-named effect's. In the order of
sha1("effects1-marks:" + key + ":" + ply + ":" + form), one item per game across the round: 60 per family, then 60 trade-off lines
("... but ...") drawn apart from the rest. Three markers per item; true / worth saying when 2 of 3 say yes. The bar per family: 0.90 on
true on the point estimate (54 of 60), the Wilson 95 % lower bound beside it.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.effects1 import common as E  # noqa: E402
from tools.effects1 import fixes as X  # noqa: E402
from tools.effects1 import marks as MK  # noqa: E402
from tools.effects1 import worth as W  # noqa: E402

PER_FAMILY = 60
TRADE_OFFS = 60
BAR = 0.90


def half_b_lines():
    d = pickle.load(open(E.DATA / "worth_effects.pkl", "rb"))
    rule = tuple(json.load(open(E.DATA / "worth_rule.json"))["rule"])
    ef = X.Effects()
    out = []
    for n, i in enumerate(d["i"]):
        if d["half"][n] != 1:
            continue
        named = W.line(d["effects"][n], rule, d["move"][n], d["card"][n])
        if not named:
            continue
        it = ef.items[i]
        out.append({"key": it["key"], "ply": it["ply"], "form": it["form"], "source": it["source"], "fen": it["fen"], "uci": it["uci"],
                    "san": it["san"], "sentence": W.say(it["san"], named), "family": named[0]["family"],
                    "trade_off": len(named) == 2, "named": [[e["concept"], e["own"], e["up"], round(e["ds"], 4), e["phrase"]] for e in named],
                    "label": it.get("label"), "stored_after": it["stored_after"]})
    return out, rule


def cmd_build():
    lines, rule = half_b_lines()
    lines.sort(key=lambda s: E.sha(f"effects1-marks:{s['key']}:{s['ply']}:{s['form']}"))
    used, per, chosen = set(), defaultdict(list), []
    for s in lines:
        if s["key"] in used or len(per[s["family"]]) >= PER_FAMILY:
            continue
        per[s["family"]].append(s)
        used.add(s["key"])
    for f in X.SIX:
        for s in per[f]:
            chosen.append({**s, "set": f})
    trade = []
    for s in lines:
        if len(trade) >= TRADE_OFFS:
            break
        if s["trade_off"] and s["key"] not in used:
            trade.append({**s, "set": "trade-off"})
            used.add(s["key"])
    chosen += trade
    chosen.sort(key=lambda s: E.sha(f"effects1-marks-part:{s['key']}:{s['ply']}:{s['form']}"))   # parts mix the sets
    for m, s in enumerate(chosen, 1):
        s["id"] = f"J{m:03d}"
    with open(E.DATA / "judge.key.jsonl", "w") as f:
        for s in chosen:
            f.write(json.dumps(s) + "\n")
    E.SCRATCH.mkdir(parents=True, exist_ok=True)
    (E.SCRATCH / "judge.set.txt").write_text("# id\tset\tplatform game id\tply\tform\tmove\n" + "".join(
        f"{s['id']}\t{s['set']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\n" for s in chosen))
    print(f"the rule {rule}; half-B lines {len(lines)}; drawn: " + ", ".join(f"{X.FAMILY_NAMES[f]} {len(per[f])}" for f in X.SIX)
          + f", trade-off lines apart {len(trade)}; items {len(chosen)}")


def cmd_tally():
    key = [json.loads(l) for l in open(E.DATA / "judge.key.jsonl")]
    marks = MK.read_marks("judge")
    rows = [(s, MK.verdicts(marks[s["id"]])) for s in key if len(marks.get(s["id"], {})) >= 3]
    print(f"# EFFECTS-1 D (2026-12-03): the judging round on half B, three markers per item; marked {len(rows)} of {len(key)}; true / "
          f"worth saying when 2 of 3 say yes; Wilson 95 %; the bar 0.90 on true (point estimate), the lower bound beside it")
    sets = [(X.FAMILY_NAMES[f], f) for f in X.SIX] + [("trade-off lines (apart)", "trade-off")]
    for name, tag in sets:
        sub = [(s, v) for s, v in rows if s["set"] == tag]
        n = len(sub)
        if not n:
            continue
        t = sum(v["true"] for _, v in sub)
        w = sum(v["worth"] for _, v in sub)
        wp = sum(v["worth_yp"] for _, v in sub)
        lt, ht = MK.wilson(t, n)
        lw, hw = MK.wilson(w, n)
        lp, hp = MK.wilson(wp, n)
        ut = sum(v["unanimous_true"] for _, v in sub)
        pm = [sum(v["per_marker_true"].get(m, False) for _, v in sub) for m in ("m1", "m2", "m3")]
        to = sum(s["trade_off"] for s, _ in sub)
        print(f"{name:28s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{lt:.3f}, {ht:.3f}] ({'PASSES' if t / n >= BAR else 'under'} the bar; "
              f"lower bound {'>=' if lt >= BAR else '<'} 0.90)  worth saying {w}/{n} = {w / n:.3f} [{lw:.3f}, {hw:.3f}], yes or partly "
              f"{wp}/{n} = {wp / n:.3f} [{lp:.3f}, {hp:.3f}]  unanimous true {ut}  per marker true {pm}  trade-offs among them {to}")
    n = len(rows)
    t = sum(v["true"] for _, v in rows)
    lt, ht = MK.wilson(t, n)
    aw, ay = sum(v['worth'] for _, v in rows), sum(v['worth_yp'] for _, v in rows)
    print(f"{'all':28s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{lt:.3f}, {ht:.3f}]  worth saying {aw}/{n} = {aw / n:.3f} "
          f"[{MK.wilson(aw, n)[0]:.3f}, {MK.wilson(aw, n)[1]:.3f}], yes or partly {ay}/{n} = {ay / n:.3f} [{MK.wilson(ay, n)[0]:.3f}, {MK.wilson(ay, n)[1]:.3f}]")
    # within the family sets: by form
    fam = [(s, v) for s, v in rows if s["set"] != "trade-off"]
    for form in (False, True):
        sub = [(s, v) for s, v in fam if s["trade_off"] == form]
        if sub:
            t = sum(v["true"] for _, v in sub)
            print(f"family items, {'trade-off' if form else 'one effect'}: true {t}/{len(sub)} = {t / len(sub):.3f}")
    print("\nthe false items (2 of 3 said no), by set, with the phrase(s) and the markers' notes:")
    for name, tag in sets:
        for s, v in rows:
            if s["set"] == tag and not v["true"]:
                notes = " | ".join(f"{m}: {x[2][:170]}" for m, x in sorted(marks[s["id"]].items()) if x[0] == "no")
                print(f"  [{name}] {s['id']} {s['sentence']}\n      {notes}")
    print("\nfalse items by effect named (concept, side, direction: false / named), over every set:")
    cnt, bad = Counter(), Counter()
    for s, v in rows:
        for c, own, up, *_ in s["named"]:
            k = f"{c} {'own' if own else 'their'} {'up' if up else 'down'}"
            cnt[k] += 1
            bad[k] += not v["true"]
    for k, nn in sorted(cnt.items(), key=lambda kv: (-bad[kv[0]], -kv[1])):
        if bad[k]:
            print(f"  {bad[k]}/{nn}  {k}")


if __name__ == "__main__":
    {"build": cmd_build, "tally": cmd_tally}[sys.argv[1]]()
