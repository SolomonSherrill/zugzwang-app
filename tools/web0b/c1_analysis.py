"""WEB-0b C1 (WEB.md X6, X9): the full engine's labels against the desktop's, per layout, per label.

    python tools/web0b/c1_analysis.py

Reads review/scratch/web0b/labels/<sample>_<layout>[_h<hash>]_d14.jsonl (tools/web0b/labels_run.py). The reference is the desktop's
run (layout "desktop": the app's native Stockfish 18, depth 14, classifier version 15, run fresh), checked first against WEB-0's
desktop counts per label (review/scratch/web0/c3/summary.json, by_depth 14): the same samples and the same desktop labels. Each
layout is then compared ply by ply (platform game id + ply): per label recall (of the desktop's plies with that label, the share the
layout gives it) and precision (of the layout's plies with it, the share the desktop gives it), agreement over all plies, and
"a mistake or worse" (mistake, miss, blunder as one group, for information). WEB-0's bars: mistake and blunder recall and precision
at least 0.95 on his games; each other label 0.90 on both samples.

Where a layout differs from the desktop, the cause is read from the rows: whether the ply's own searches (the score before, the best
move, the after-search score) are the desktop's to the centipawn, or differ; for the shared layouts, whether the ply lies in the
first engine's range (searched with the game's hash from the start, as the desktop) or a later one (its hash started empty).

Writes review/scratch/web0b/c1/summary.json and c1.md (no game ids)."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang.web.shared import plan, split  # noqa: E402

LAB = ROOT / "review" / "scratch" / "web0b" / "labels"
OUT = ROOT / "review" / "scratch" / "web0b" / "c1"
WEB0 = ROOT / "review" / "scratch" / "web0" / "c3" / "summary.json"
SAMPLES = ROOT / "review" / "scratch" / "web0" / "samples"
LABELS = ["book", "brilliant", "great", "best", "excellent", "good", "inaccuracy", "mistake", "miss", "blunder"]
BAR = {lab: (0.95 if lab in ("mistake", "blunder") else 0.90) for lab in LABELS}
LAYOUTS = ["a", "shared2", "shared4", "threads2", "threads4", "a_h1", "a_h4", "a_h8"]
SEARCH_KEYS = ("score_before_cp", "score_before_mate", "best_uci", "after_search_cp", "after_search_mate")


DEEP_KEYS = ("verify_depth", "verify_score", "declined_json", "avoids_mate_depth")


def load(name: str) -> dict:
    p = LAB / f"{name}_d14.jsonl"
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text().splitlines():
        if line.strip():
            g = json.loads(line)
            if "error" not in g:
                out[g["key"]] = g
    return out


def compare(ref: dict, other: dict, sample: str, layout: str) -> dict:
    n = None
    if layout.startswith("shared"):
        n = int(layout[len("shared"):].split("_")[0])
        pgns = {json.loads(line)["key"]: json.loads(line)["pgn"] for line in (SAMPLES / f"{sample}.jsonl").read_text().splitlines()}
    cnt = {lab: Counter() for lab in LABELS}
    agree = plies = 0
    games = 0
    why = Counter()
    by_range = Counter()
    mow = Counter()
    group = {"mistake", "miss", "blunder"}
    for key, g in ref.items():
        h = other.get(key)
        if h is None:
            continue
        games += 1
        op = {p["ply"]: p for p in h["plies"]}
        first_range = None
        # the desktop's deep checks (brilliant's verify, declined captures, a mate avoided) run in the middle of its game, between two
        # plies' searches; in the shared layouts they run after the table, so the first range's searches after one can differ
        deep_plies = sorted(p["ply"] for p in g["plies"] if p.get("verify_depth") or p.get("avoids_mate_depth")
                            or (p.get("declined_json") and json.loads(p["declined_json"])))
        rows_ref = {p["ply"]: p for p in g["plies"]}
        if n:
            chunks = split(plan(pgns[key], 14), n)
            first_range = {j.ply for j in chunks[0]}
        for p in g["plies"]:
            q = op.get(p["ply"])
            if q is None:
                continue
            a, b = p["classification"], q["classification"]
            plies += 1
            agree += a == b
            if a in cnt:
                cnt[a]["desktop"] += 1
            if b in cnt:
                cnt[b]["web"] += 1
            if a == b and a in cnt:
                cnt[a]["both"] += 1
            mow["desktop"] += a in group
            mow["web"] += b in group
            mow["both"] += a in group and b in group
            same_search = all(p.get(k) == q.get(k) for k in SEARCH_KEYS)
            if a != b:
                why["label differs, own searches identical" if same_search else "label differs, own searches differ"] += 1
                if same_search:
                    near = [k for k in (p["ply"] - 1, p["ply"] + 1) if k in rows_ref and k in op]
                    if any(any(rows_ref[k].get(s) != op[k].get(s) for s in SEARCH_KEYS) for k in near):
                        why["label differs, own searches identical: a neighbouring ply's searches differ"] += 1
                    elif any(p.get(s) != q.get(s) for s in DEEP_KEYS):
                        why["label differs, own searches identical: its deep check differs"] += 1
                    else:
                        why["label differs, own searches identical: other"] += 1
            if not same_search:
                why["plies whose own searches differ"] += 1
            if n:
                where = "first range" if p["ply"] in first_range else "later ranges"
                by_range[where + ": plies"] += 1
                by_range[where + ": label differs"] += a != b
                by_range[where + ": searches differ"] += not same_search
                if where == "first range" and not same_search:
                    after_deep = any(d < p["ply"] for d in deep_plies)
                    by_range["first range: searches differ, after a desktop deep check" if after_deep
                             else "first range: searches differ, before any deep check"] += 1
    res = {"games": games}
    for lab in LABELS:
        c = cnt[lab]
        res[lab] = {"desktop": c["desktop"], "web": c["web"], "both": c["both"],
                    "recall": round(c["both"] / c["desktop"], 4) if c["desktop"] else None,
                    "precision": round(c["both"] / c["web"], 4) if c["web"] else None}
    res["_all"] = {"plies": plies, "agree": agree, "agreement": round(agree / plies, 4) if plies else None}
    res["_mistake_or_worse"] = {"recall": round(mow["both"] / mow["desktop"], 4) if mow["desktop"] else None,
                                "precision": round(mow["both"] / mow["web"], 4) if mow["web"] else None}
    res["_why"] = dict(why)
    if n:
        res["_by_range"] = dict(by_range)
    return res


def passes(res: dict, sample: str) -> dict:
    out = {}
    for lab in LABELS:
        r, p = res[lab]["recall"], res[lab]["precision"]
        out[lab] = r is not None and p is not None and r >= BAR[lab] and p >= BAR[lab]
    return out


def seconds(d: dict) -> dict:
    s = sorted(g["seconds"] for g in d.values())
    return {"games": len(s), "median_s": s[len(s) // 2] if s else None, "max_s": s[-1] if s else None}


def main() -> None:
    web0 = json.loads(WEB0.read_text())["by_depth"]["14"]["samples"]
    out = {"bars": BAR, "reference_check": {}, "layouts": {}, "times": {}}
    for sample in ("his", "lichess"):
        ref = load(f"{sample}_desktop")
        out["times"][f"{sample}_desktop"] = seconds(ref)
        mine = Counter(p["classification"] for g in ref.values() for p in g["plies"])
        out["reference_check"][sample] = {
            "games": len(ref),
            "plies": sum(mine.values()), "web0_plies": web0[sample]["_all"]["plies"],
            "per_label": {lab: [mine[lab], web0[sample][lab]["desktop"]] for lab in LABELS},
            "same_counts": all(mine[lab] == web0[sample][lab]["desktop"] for lab in LABELS)
                and sum(mine.values()) == web0[sample]["_all"]["plies"]}
        for layout in LAYOUTS:
            other = load(f"{sample}_{layout}")
            if not other:
                continue
            res = compare(ref, other, sample, layout)
            res["passes"] = passes(res, sample)
            out["layouts"].setdefault(layout, {})[sample] = res
            out["times"][f"{sample}_{layout}"] = seconds(other)
    # the go / no-go per layout: mistake and blunder at 0.95 on his games
    out["go"] = {lay: bool(v.get("his")) and all(v["his"]["passes"][lab] for lab in ("mistake", "blunder"))
                 for lay, v in out["layouts"].items()}
    out["labels_shown"] = {lay: [lab for lab in LABELS if all(v[s]["passes"][lab] for s in v if s in ("his", "lichess"))
                                 and len(v) == 2] for lay, v in out["layouts"].items()}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(out, indent=1))
    lines = ["# WEB-0b C1: the full engine's labels against the desktop's (depth 14; recall / precision, desktop as reference)", ""]
    for s, rc in out["reference_check"].items():
        lines.append(f"- Reference check, {s}: {rc['games']} games, {rc['plies']} plies (WEB-0: {rc['web0_plies']}); "
                     f"the same count per label as WEB-0's desktop run: {rc['same_counts']}")
    lines.append("")
    lays = list(out["layouts"])
    lines.append("| label | bar | " + " | ".join(f"{lay} his | {lay} Lichess" for lay in lays) + " |")
    lines.append("|---|---|" + "---|---|" * len(lays))
    for lab in LABELS + ["_all", "_mistake_or_worse"]:
        row = [lab, str(BAR.get(lab, "-"))]
        for lay in lays:
            for s in ("his", "lichess"):
                r = out["layouts"][lay].get(s)
                if r is None:
                    row.append("-")
                elif lab == "_all":
                    row.append(f"{r['_all']['agreement']} ({r['_all']['agree']}/{r['_all']['plies']})")
                elif lab == "_mistake_or_worse":
                    row.append(f"{r[lab]['recall']} / {r[lab]['precision']}")
                else:
                    row.append(f"{r[lab]['recall']} / {r[lab]['precision']} ({r[lab]['desktop']}/{r[lab]['web']})")
        lines.append("| " + " | ".join(row) + " |")
    lines += ["", "Go (mistake and blunder at 0.95 on his games): " + ", ".join(f"{k} {'GO' if v else 'NO-GO'}" for k, v in out["go"].items()),
              "", "Why labels differ (plies): " + "; ".join(f"{lay} {s}: {json.dumps(out['layouts'][lay][s]['_why'])}"
                                                         for lay in lays for s in out["layouts"][lay])]
    for lay in lays:
        for s in out["layouts"][lay]:
            if "_by_range" in out["layouts"][lay][s]:
                lines.append(f"- {lay} {s} by range: {json.dumps(out['layouts'][lay][s]['_by_range'])}")
    lines += ["", "Seconds per game (Node, several games at once, so not the browser's speed): " +
              "; ".join(f"{k} median {v['median_s']}, max {v['max_s']}" for k, v in out["times"].items())]
    (OUT / "c1.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"reference_check": {s: v["same_counts"] for s, v in out["reference_check"].items()}, "go": out["go"],
                      "agreement": {lay: {s: v[s]["_all"]["agreement"] for s in v} for lay, v in out["layouts"].items()}}))


if __name__ == "__main__":
    main()
