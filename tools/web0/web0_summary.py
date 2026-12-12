"""WEB-0: the browser measurements summarised (C2, C4, C5, C7, C8 and W9's three-game label check), as WEB.md W6, W8, W12, W13 read them.

    python tools/web0/web0_summary.py

Reads review/scratch/web0/c2/{chromium,webkit,firefox,chromium_throttle4,label_check3}.json, c2/windows.md's figures are quoted by
hand in the report (the run's JSON was lost), c4/{A,B}_{browser}.json, and labels/lichess_lite_d14.jsonl (Node's lite labels).
Writes review/scratch/web0/summary.json and summary.md; prints the storage decision.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
S = ROOT / "review" / "scratch" / "web0"
BROWSERS = ["chromium", "webkit", "firefox"]


def load(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def c2() -> dict:
    out = {}
    for name in BROWSERS + ["chromium_throttle4"]:
        d = load(S / "c2" / f"{name}.json")
        if d is None:
            continue
        games = {}
        for g in d["games"]:
            games.setdefault(g["key"], {})[str(g["depth"])] = {"seconds": round(g["seconds"], 1), "plies": g["plies"],
                                                              "clickWait": g.get("clickWait")}
        out[name] = {"version": d.get("version"), "when": d.get("when"), "cpu": d.get("cpu"), "throttle": d.get("throttle"),
                     "bench": d.get("bench"), "loads": d.get("loads"), "memory": d.get("memory"), "timing": d.get("timing"),
                     "games": games}
    return out


def label_check() -> dict | None:
    d = load(S / "c2" / "label_check3.json")
    node = {}
    p = S / "labels" / "lichess_lite_d14.jsonl"
    if p.exists():
        for line in p.read_text().splitlines():
            if line.strip():
                g = json.loads(line)
                node[g["key"]] = [x["classification"] for x in sorted(g["plies"], key=lambda x: x["ply"])]
    if d is None:
        return None
    res = []
    for g in d["games"]:
        lab = g["labels"]
        ref = node.get(g["key"])
        if ref is None:
            res.append({"key": g["key"], "node": None})
            continue
        diff = [i for i, (a, b) in enumerate(zip(lab, ref)) if a != b]
        # the browser page has no opening book installed; Node's runs read the book in use (labels_run.py): its book plies differ
        book = [i for i, b in enumerate(ref) if b == "book"]
        res.append({"key": g["key"], "plies_browser": len(lab), "plies_node": len(ref), "differing_plies": diff,
                    "node_book_plies": len(book), "differ_only_where_node_had_book": set(diff) <= set(book),
                    "equal_outside_book": len(lab) == len(ref) and set(diff) <= set(book)})
    return {"games": res, "all_equal_outside_book": all(r.get("equal_outside_book") for r in res),
            "note": "the browser page had no book installed; Node's runs read the book in use, so Node's book plies differ by design"}


def c4() -> dict:
    out = {}
    for be in ("A", "B"):
        for b in BROWSERS:
            d = load(S / "c4" / f"{be}_{b}.json")
            if d is None:
                continue
            wc = [x["ms"] for x in d.get("write_cost_at_500") or []]
            out[f"{be}_{b}"] = {
                "survived": d.get("survived"),
                "before": {k: (d.get("before_restart") or {}).get(k) for k in ("games", "runs", "plies", "integrity")},
                "after": {k: (d.get("after_restart") or {}).get(k) for k in ("games", "runs", "plies", "integrity", "openSeconds")},
                "write_ms_per_game_at_500": wc, "write_ms_median": statistics.median(wc) if wc else None,
                "bytes_per_game_lines": (d.get("copies_with_lines") or {}).get("bytesPerGame"),
                "bytes_per_game_no_lines": (d.get("copies_without_lines") or {}).get("bytesPerGame"),
                "review": d.get("review"), "review_at_500": d.get("review_at_500"),
                "persist": d.get("persist"), "estimate_500": d.get("estimate_500"), "when": d.get("when"),
            }
    return out


def decide(c4r: dict) -> dict:
    """W6: a backend that loses any of the 500 games after a restart in any browser is out; of those left, the lower median write
    cost per reviewed game in the worst browser wins; A wins a difference under 20 %."""
    status = {}
    for be in ("A", "B"):
        rows = [c4r.get(f"{be}_{b}") for b in BROWSERS]
        if any(r is None for r in rows):
            status[be] = {"complete": False}
            continue
        kept = all(r["survived"] and (r["after"]["games"] or 0) >= 500 and r["after"]["integrity"] == "ok" for r in rows)
        worst = max((r["write_ms_median"], b) for r, b in zip(rows, BROWSERS))
        status[be] = {"complete": True, "kept_500_everywhere": kept, "worst_browser": worst[1], "worst_median_ms": worst[0]}
    if not all(s.get("complete") for s in status.values()):
        return {"status": status, "choice": None, "why": "incomplete"}
    alive = [be for be in ("A", "B") if status[be]["kept_500_everywhere"]]
    if not alive:
        return {"status": status, "choice": None, "why": "both lost games"}
    if len(alive) == 1:
        return {"status": status, "choice": alive[0], "why": "the other lost games"}
    a, b = status["A"]["worst_median_ms"], status["B"]["worst_median_ms"]
    if b < a and (a - b) / a >= 0.20:
        return {"status": status, "choice": "B", "why": f"B's worst-browser median {b} ms is {round(100 * (a - b) / a)} % below A's {a} ms"}
    return {"status": status, "choice": "A", "why": f"A's {a} ms against B's {b} ms: B not 20 % lower"}


def main() -> None:
    s = {"c2": c2(), "label_check": label_check(), "c4": c4()}
    s["storage_decision"] = decide(s["c4"])
    (S / "summary.json").write_text(json.dumps(s, indent=1))
    L = ["# WEB-0 browser measurements (review/scratch/web0/summary.json; tools/web0/web0_summary.py)", ""]
    L += ["## C2 speed (seconds per review), C5 loading, C7 click wait, C8 memory", "",
          "| run | browser | depth | typical (54 plies) | longest (162 plies) | bench d16 ms (nodes) |", "|---|---|---|---|---|---|"]
    for name, r in s["c2"].items():
        keys = list(r["games"])
        bench = "; ".join(f"{x['ms']} ({x['nodes']})" for x in (r["bench"] or []))
        for dep in ("14", "16", "18"):
            cells = [str(r["games"][k].get(dep, {}).get("seconds", "-")) for k in keys]
            L.append(f"| {name} | {r['version']} | {dep} | {cells[0] if cells else '-'} | {cells[1] if len(cells) > 1 else '-'} | {bench if dep == '14' else ''} |")
    L += ["", "| run | first load s / bytes / requests | cached load s / bytes | click wait d14 typical median / p95 / max ms | longest | memory: max sum of the browser's processes / largest process (MiB) |", "|---|---|---|---|---|---|"]
    for name, r in s["c2"].items():
        ld = {x["label"]: x for x in (r["loads"] or [])}
        f, c = ld.get("first", {}), ld.get("cached", {})
        cw = [r["games"][k].get("14", {}).get("clickWait") or {} for k in r["games"]]
        cws = [f"{round(x.get('medianMs', 0))} / {round(x.get('p95Ms', 0))} / {round(x.get('maxMs', 0))}" if x else "-" for x in cw]
        m = r["memory"] or {}
        L.append(f"| {name} | {f.get('seconds')} / {f.get('bytes')} / {f.get('requests')} | {c.get('seconds')} / {c.get('bytes')} | "
                 f"{cws[0] if cws else '-'} | {cws[1] if len(cws) > 1 else '-'} | "
                 f"{round((m.get('maxSumKiB') or 0) / 1024)} / {round((m.get('maxProcKiB') or 0) / 1024)} |")
    lc = s["label_check"]
    L += ["", "## W9: the browser's lite labels against Node's (depth 14, three games)", "", json.dumps(lc), ""]
    L += ["## C4 storage", "", "| backend, browser | 500 kept after restart (games before → after, integrity) | write ms per game at 500 (median) | bytes per game with lines / without | persist() | estimate at 500 |", "|---|---|---|---|---|---|"]
    for k, r in s["c4"].items():
        p = r["persist"] or {}
        L.append(f"| {k} | {r['survived']} ({r['before']['games']} → {r['after']['games']}, {r['after']['integrity']}) | "
                 f"{r['write_ms_per_game_at_500']} ({r['write_ms_median']}) | {r['bytes_per_game_lines']} / {r['bytes_per_game_no_lines']} | "
                 f"{p.get('persist')} | {(r['estimate_500'] or {}).get('usage')} |")
    L += ["", f"Decision (W6): {json.dumps(s['storage_decision'])}", ""]
    (S / "summary.md").write_text("\n".join(L) + "\n")
    print(json.dumps(s["storage_decision"], indent=1))
    print(json.dumps(lc))


if __name__ == "__main__":
    main()
