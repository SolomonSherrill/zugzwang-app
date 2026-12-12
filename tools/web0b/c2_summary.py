"""WEB-0b C2, C4, C5 and X6's browser check (WEB.md X6, X7, X9, X10): the browser runs' JSON (review/scratch/web0b/c2/) summed up
into review/scratch/web0b/c2/c2.md. Reads only those files and the Node label runs (review/scratch/web0b/labels/lichess_a_d14.jsonl).

    .venv/bin/python tools/web0b/c2_summary.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
C2 = ROOT / "review" / "scratch" / "web0b" / "c2"
LABELS = ROOT / "review" / "scratch" / "web0b" / "labels"
MB = 1e6


def load(name: str) -> dict | None:
    p = C2 / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


def short(key: str) -> str:
    return key.split(":")[0] + ":" + key.split(":")[1][:4]


def ms(x) -> str:
    return "-" if x is None else f"{x:.0f}"


def main() -> None:
    out = ["# WEB-0b C2, C4, C5: the browser runs (Mac: tools/web0b/speed_all.sh, alone; Windows: c2/windows.json)", ""]
    runs = [("chromium", "Chromium"), ("webkit", "WebKit"), ("firefox", "Firefox"), ("chromium_x4", "Chromium, 4x throttle")]
    first = load("chromium")
    out.append(f"Mac: {first['cpu']}, {first['cpus']} cores, {first['memBytes']:,} bytes; when: each file's `when`. Games: WEB-0's "
               "c2_games.json (the typical game, 54 plies; the longest, 162), depth 14, the engine already loaded.")
    out.append("")
    out.append("## C2 speed (seconds per review) and a click's wait during the typical game (a request every 250 ms: median / p95 / max ms)")
    out.append("")
    out.append("| browser | layout | typical (54) | longest (162) | click wait, typical | longest step, typical / longest (ms) |")
    out.append("|---|---|---|---|---|---|")
    for name, label in runs:
        d = load(name)
        if not d:
            continue
        for lay in d["layouts"]:
            gs = {g["plies"]: g for g in lay.get("games", [])}
            t, lg = gs.get(54), gs.get(162)
            cw = t and t.get("clickWait")
            out.append(f"| {label} {d.get('version') or ''} | {lay['layout']} | {t['seconds']:.1f} | {lg['seconds']:.1f} | "
                       f"{ms(cw['medianMs'])} / {ms(cw['p95Ms'])} / {ms(cw['maxMs'])} | {ms(t['steps']['maxMs'])} / {ms(lg['steps']['maxMs'])} |"
                       if t and lg else f"| {label} | {lay['layout']} | {lay.get('error', 'no result')} | | | |")
    win = json.loads((C2 / "windows.json").read_text())
    out += ["", "Windows runner (GitHub windows-latest, Chromium; each run's processor in c2/windows.json):", "",
            "| run | processor | layout | typical (54) | longest (162) | click wait, typical (median / p95 / max ms) |", "|---|---|---|---|---|---|"]
    for r in win["runs"]:
        cpu = next((s.split(": ", 1)[1].strip() for s in r["system"] if s.startswith("Name")), "?")
        games = [x["data"] for x in r["lines"] if x["kind"] == "GAME"]
        for layout in ["one", "shared:2", "shared:4", "threads:2", "threads:4"]:
            gs = {g["plies"]: g for g in games if g["layout"] == layout}
            if not gs:
                out.append(f"| {r['run']} | {cpu} | {layout} | not measured | | |")
                continue
            t, lg = gs.get(54), gs.get(162)
            cw = t["clickWait"]
            out.append(f"| {r['run']} | {cpu} | {layout} | {t['seconds']:.1f} | {lg['seconds']:.1f} | {ms(cw['medianMs'])} / {ms(cw['p95Ms'])} / {ms(cw['maxMs'])} |")

    out += ["", "## C4 memory (Chromium on the Mac, unthrottled run)", "",
            "Per engine: its WebAssembly memory as the worker reports it (the core worker's own engine in layout one; each engine worker's in "
            "the others). Tab: the browser's processes' resident size summed, the largest sample during the layout (idle before any page: "
            f"{first['idleSumKiB']:,} KiB).", "",
            "| layout | engine workers | engine memory (MB, each) | Pyodide (MB) | tab, largest (KiB) |", "|---|---|---|---|---|"]
    for name in ["chromium", "chromium_hash1"]:
        d = load(name)
        if not d:
            continue
        for lay in d["layouts"]:
            wm = lay.get("workerMemory") or {}
            each = [wm.get("engineWasm")] if not wm.get("engineWorkers") else (wm.get("engineWorkersWasm") or [])
            tag = lay["layout"] + (" (Hash 1 MB)" if name.endswith("hash1") else "")
            out.append(f"| {tag} | {wm.get('engineWorkers') or 0} | {', '.join(f'{x / MB:.1f}' for x in each if x)} | "
                       f"{(wm.get('pyodideWasm') or 0) / MB:.1f} | {lay['memory']['maxSumKiB']:,} |")
    for name, label in runs[1:3]:
        d = load(name)
        if d:
            out.append("")
            out.append(f"{label}: " + "; ".join(f"{lay['layout']} tab {lay['memory']['maxSumKiB']:,} KiB" for lay in d["layouts"]))

    out += ["", "## C5 the longest steps: three public Lichess games whose review makes deep checks", "",
            "| run | layout | game | seconds | plies | longest step (ms) | what it held | click wait (median / p95 / max ms) |", "|---|---|---|---|---|---|---|---|"]
    for name in ["c5_chromium", "c5_chromium_x4"]:
        d = load(name)
        if not d:
            continue
        for lay in d["layouts"]:
            for g in lay["games"]:
                top = g["steps"]["top"][0]
                cw = g["clickWait"]
                held = f"{top['event']} at ply {top.get('ply')}: {top.get('searches')} searches, {top.get('deep')} deep"
                out.append(f"| {name} | {lay['layout']} | {short(g['key'])} | {g['seconds']:.1f} | {g['plies']} | {ms(top['ms'])} | {held} | "
                           f"{ms(cw['medianMs'])} / {ms(cw['p95Ms'])} / {ms(cw['maxMs'])} |")
    for name in ["c5_chromium"]:
        d = load(name)
        if d:
            deep = [(s["ms"], s.get("deep"), s.get("searches")) for lay in d["layouts"] if lay["layout"] == "one" for g in lay["games"]
                    for s in g["steps"]["all"]]
            with_deep = [x for x in deep if x[1]]
            without = [x for x in deep if not x[1]]
            out.append("")
            out.append(f"Layout one, the three games' {len(deep)} steps: {len(with_deep)} held a deep check, longest {max(x[0] for x in with_deep):.0f} ms, "
                       f"shortest {min(x[0] for x in with_deep):.0f} ms; the longest without one {max(x[0] for x in without):.0f} ms.")

    # X6's browser check: Chromium's layout one labels against Node's (a) on the same games
    node = {}
    for line in (LABELS / "lichess_a_d14.jsonl").read_text().splitlines():
        g = json.loads(line)
        node[g["key"]] = [p["classification"] for p in sorted(g["plies"], key=lambda p: p["ply"])]
    out += ["", "## X6's browser check: the browsers' labels (layout one) against Node's (a)", "",
            "The dev page runs with no opening book installed (its storage is in memory, the book is not downloaded), the Node runs with the "
            "dev run's book: so a ply Node labels \"book\" gets the engine's label in the browser. Each line: the plies whose label is the same, "
            "then the plies that differ, split into Node's book plies and the rest.", ""]
    for name in ["chromium", "c5_chromium", "webkit", "firefox"]:
        d = load(name)
        if not d:
            continue
        for lay in d["layouts"]:
            if lay["layout"] != "one":
                continue
            for g in lay["games"]:
                ref = node.get(g["key"])
                if ref is None:
                    out.append(f"- {name} {short(g['key'])}: not in the Lichess sample")
                    continue
                same = sum(a == b for a, b in zip(ref, g["labels"]))
                book = sum(a != b and a == "book" for a, b in zip(ref, g["labels"]))
                other = sum(a != b and a != "book" for a, b in zip(ref, g["labels"]))
                out.append(f"- {name} {short(g['key'])}: {same} of {len(ref)} plies the same label as Node's (a); differing: {book} where Node "
                           f"says book, {other} other" + ("" if len(ref) == len(g["labels"]) else f" (the browser gave {len(g['labels'])})"))
    (C2 / "c2.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
