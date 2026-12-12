"""WEB-0 C3 (WEB.md W9, W10, W11): the lite engine's labels against the desktop's, per label.

    python tools/web0/c3_analysis.py [his.db copy]

Reads review/scratch/web0/labels/<sample>_<engine>_d<depth>.jsonl (labels_run.py). The reference is the desktop's (full Stockfish 18,
depth 14, classifier version 15, run fresh); each lite depth is compared ply by ply (platform game id + ply). Per label: recall (of
the desktop's plies with that label, the share the lite run gives it) and precision (of the lite run's plies with it, the share the
desktop gives it).

W10's bars: mistake and blunder recall and precision >= 0.95 on his sample (Lichess reported beside it); the other labels 0.90 on both
(decided for the owner).

W11's lite profile: the classifier's four ladder thresholds (WPL 0.02 / 0.05 / 0.10 / 0.20) refitted for the lite engine on half A of
the games (each sample split separately: its keys sorted, shuffled by random.Random(20261211), the first half A), by coordinate search
on a 0.005 grid, maximising the lowest recall or precision over the four boundary labels (good, inaccuracy, mistake, blunder: the
label each threshold opens); tested once on half B. Only plies whose label came from the ladder are relabelled
(their loss read from the stored row: the before-score and the depth-14 after-score the label used; a ply counts as the ladder's
when the default thresholds give its label from that loss, so a blunder by rule keeps its label), so every other rule is the
classifier's own. Check: with the default thresholds the relabel reproduces the lite labels (summary.json "relabel_identity").

With a database copy: the fresh desktop run against the stored version-15 labels of the same games (how far the desktop agrees
with itself across runs).

Writes review/scratch/web0/c3/summary.json and c3.md (no game ids).
"""
from __future__ import annotations

import json
import random
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang.core.classification import WPL_EXCELLENT, WPL_GOOD, WPL_INACCURACY, WPL_MISTAKE, wpl  # noqa: E402

LAB = ROOT / "review" / "scratch" / "web0" / "labels"
OUT = ROOT / "review" / "scratch" / "web0" / "c3"
LABELS = ["book", "brilliant", "great", "best", "excellent", "good", "inaccuracy", "mistake", "miss", "blunder"]
LADDER = ["excellent", "good", "inaccuracy", "mistake", "blunder"]
DEFAULT = (WPL_EXCELLENT, WPL_GOOD, WPL_INACCURACY, WPL_MISTAKE)
BAR = {lab: (0.95 if lab in ("mistake", "blunder") else 0.90) for lab in LABELS}
SAMPLES = ["his", "lichess"]
DEPTHS = [14, 16, 18]


def load(name: str) -> dict:
    p = LAB / f"{name}.jsonl"
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text().splitlines():
        if line.strip():
            g = json.loads(line)
            out[g["key"]] = g
    return out


def ladder(loss: float, t: tuple) -> str:
    if loss <= t[0]:
        return "excellent"
    if loss <= t[1]:
        return "good"
    if loss <= t[2]:
        return "inaccuracy"
    if loss <= t[3]:
        return "mistake"
    return "blunder"


def pairs(ref: dict, lite: dict) -> list[tuple]:
    """(key, ply, desktop label, lite label, lite loss or None when the lite label is not the ladder's)"""
    rows = []
    for key, g in ref.items():
        h = lite.get(key)
        if h is None:
            continue
        lp = {p["ply"]: p for p in h["plies"]}
        for p in g["plies"]:
            q = lp.get(p["ply"])
            if q is None:
                continue
            loss = None
            if q["classification"] in LADDER:
                v = wpl(q["score_before_cp"], q["score_before_mate"], q["score_after_cp"], q["score_after_mate"])
                # only a label the ladder gave: a blunder by rule (walking into a longer mate, cost > 0.05) keeps its label
                if ladder(v, DEFAULT) == q["classification"]:
                    loss = v
            rows.append((key, p["ply"], p["classification"], q["classification"], loss))
    return rows


def relabel(rows: list[tuple], t: tuple) -> list[tuple]:
    return [(k, ply, d, (ladder(loss, t) if loss is not None else lab), loss) for (k, ply, d, lab, loss) in rows]


def metrics(rows: list[tuple]) -> dict:
    ref, got, both = Counter(), Counter(), Counter()
    for _k, _p, d, lab, _l in rows:
        ref[d] += 1
        got[lab] += 1
        if d == lab:
            both[d] += 1
    out = {}
    for lab in LABELS:
        out[lab] = {"desktop": ref[lab], "lite": got[lab], "both": both[lab],
                    "recall": round(both[lab] / ref[lab], 4) if ref[lab] else None,
                    "precision": round(both[lab] / got[lab], 4) if got[lab] else None}
    out["_all"] = {"plies": len(rows), "agree": sum(both.values()),
                   "agreement": round(sum(both.values()) / len(rows), 4) if rows else None}
    return out


BOUNDARY = ["good", "inaccuracy", "mistake", "blunder"]


def score(rows: list[tuple]) -> float:
    m = metrics(rows)
    vals = []
    for lab in BOUNDARY:
        for k in ("recall", "precision"):
            v = m[lab][k]
            vals.append(0.0 if v is None else v)
    return min(vals)


def score_mb(rows: list[tuple]) -> float:
    m = metrics(rows)
    return min((m[lab][k] or 0.0) for lab in ("mistake", "blunder") for k in ("recall", "precision"))


def fit(rows: list[tuple], objective=score, free=(0, 1, 2, 3)) -> tuple:
    t = list(DEFAULT)
    best = objective(relabel(rows, tuple(t)))
    grid = [round(0.005 * i, 3) for i in range(1, 101)]          # 0.005 .. 0.5
    for _round in range(6):
        improved = False
        for i in free:
            lo = t[i - 1] if i else 0.0
            hi = t[i + 1] if i < 3 else 1.0
            for v in grid:
                if not lo < v < hi:
                    continue
                cand = t[:i] + [v] + t[i + 1:]
                s = objective(relabel(rows, tuple(cand)))
                if s > best + 1e-9:
                    best, t, improved = s, cand, True
        if not improved:
            break
    return tuple(t), best


def halves(keys) -> dict:
    ks = sorted(keys)
    random.Random(20261211).shuffle(ks)
    return {k: ("A" if i < len(ks) // 2 else "B") for i, k in enumerate(ks)}


def passes(m: dict, lab: str) -> bool | None:
    r, p = m[lab]["recall"], m[lab]["precision"]
    if r is None and p is None:
        return None
    return (r or 0) >= BAR[lab] and (p or 0) >= BAR[lab]


def times(runs: dict) -> dict:
    out = {}
    for name, games in runs.items():
        if not games:
            continue
        secs = sorted(g["seconds"] for g in games.values())
        deep = [g.get("deep_seconds") or 0 for g in games.values()]
        out[name] = {"games": len(games), "median_s": secs[len(secs) // 2], "max_s": secs[-1],
                     "deep_searches": sum(g.get("deep_searches") or 0 for g in games.values()),
                     "deep_s_total": round(sum(deep), 1), "deep_s_max_game": round(max(deep), 1)}
    return out


def stored_v15(db: str, ref: dict) -> dict:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = []
    for key, g in ref.items():
        src, ext = key.split(":", 1)
        r = con.execute("SELECT r.id FROM games g JOIN analysis_runs r ON r.game_id=g.id WHERE g.source=? AND g.external_id=? "
                        "AND r.engine_name='Stockfish' AND r.depth=14 AND r.completed_at IS NOT NULL AND r.classifier_version=15 "
                        "ORDER BY r.id DESC LIMIT 1", ("chesscom" if src == "chesscom" else src, ext)).fetchone()
        if r is None:
            continue
        st = dict(con.execute("SELECT ply, classification FROM move_analyses WHERE run_id=?", (r[0],)).fetchall())
        for p in g["plies"]:
            if p["ply"] in st:
                rows.append((key, p["ply"], st[p["ply"]], p["classification"], None))
    return {"games": len({r[0] for r in rows}), **metrics(rows)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    runs = {f"{s}_{e}_d{d}": load(f"{s}_{e}_d{d}") for s in SAMPLES for e, ds in (("full", [14]), ("lite", DEPTHS)) for d in ds}
    summary = {"bars": BAR, "default_thresholds": DEFAULT, "times": times(runs), "by_depth": {}}
    for d in DEPTHS:
        per = {}
        rows_all = {}
        for s in SAMPLES:
            ref, lite = runs[f"{s}_full_d14"], runs[f"{s}_lite_d{d}"]
            if not ref or not lite:
                continue
            rows = pairs(ref, lite)
            rows_all[s] = rows
            per[s] = {"games": len({r[0] for r in rows}), **metrics(rows)}
        if len(rows_all) < len(SAMPLES):
            summary["by_depth"][d] = {"incomplete": sorted(rows_all)}
            continue
        hv = {s: halves({r[0] for r in rows_all[s]}) for s in SAMPLES}
        a = [r for s in SAMPLES for r in rows_all[s] if hv[s][r[0]] == "A"]
        t, s_a = fit(a)
        ident = all(r == x for r, x in zip(relabel(a, DEFAULT), a))
        prof = {"relabel_identity": ident, "thresholds": t, "fit_score_A": round(s_a, 4), "default_score_A": round(score(relabel(a, DEFAULT)), 4)}
        # not W11's: the mistake and blunder thresholds alone, for the two bars that decide (information for WEB-1)
        t_mb, s_mb = fit(a, score_mb, (2, 3))
        prof["mistake_blunder_only"] = {"thresholds": t_mb, "fit_score_A": round(s_mb, 4),
                                        "default_score_A": round(score_mb(relabel(a, DEFAULT)), 4)}
        for s in SAMPLES:
            b = [r for r in rows_all[s] if hv[s][r[0]] == "B"]
            prof[f"{s}_B_default"] = metrics(b)
            prof[f"{s}_B_profile"] = metrics(relabel(b, t))
            mb = metrics(relabel(b, t_mb))
            prof["mistake_blunder_only"][f"{s}_B"] = {lab: {k: mb[lab][k] for k in ("recall", "precision")} for lab in ("mistake", "blunder")}
        rec = {}
        for lab in LABELS:
            on = ["his"] if lab in ("mistake", "blunder") else SAMPLES      # W10: the 0.95 bars are his sample's
            plain = [passes(per[s], lab) for s in on]
            withp = [passes(prof[f"{s}_B_profile"], lab) for s in on] if lab in LADDER else [False]
            if all(x for x in plain):
                rec[lab] = "shown"
            elif lab in LADDER and all(x for x in withp):
                rec[lab] = "shown with the lite profile"
            else:
                rec[lab] = "left to the app"
        # not a bar (information for WEB-1): the confusion of the desktop's labels with the lite's, and "a mistake or worse" as one group
        info = {}
        for s in SAMPLES:
            conf = Counter((dl, ll) for _k, _p, dl, ll, _x in rows_all[s])
            grp = {"mistake", "miss", "blunder"}
            g_ref = sum(n for (dl, _ll), n in conf.items() if dl in grp)
            g_got = sum(n for (_dl, ll), n in conf.items() if ll in grp)
            g_both = sum(n for (dl, ll), n in conf.items() if dl in grp and ll in grp)
            info[s] = {"confusion": {dl: {ll: conf[(dl, ll)] for ll in LABELS if conf[(dl, ll)]} for dl in LABELS},
                       "mistake_or_worse": {"desktop": g_ref, "lite": g_got, "both": g_both,
                                            "recall": round(g_both / g_ref, 4), "precision": round(g_both / g_got, 4)}}
        summary["by_depth"][d] = {"samples": per, "profile": prof, "recommendation": rec, "information": info}
    if len(sys.argv) > 1:
        summary["desktop_fresh_vs_stored_v15"] = stored_v15(sys.argv[1], runs["his_full_d14"])
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    # the table
    lines = ["# WEB-0 C3: lite labels against the desktop's (review/scratch/web0/c3/summary.json)", ""]
    for d, v in summary["by_depth"].items():
        if "samples" not in v:
            lines.append(f"Depth {d}: incomplete ({v})")
            continue
        lines += [f"## Lite at depth {d}", "", "| label | his: recall / precision (desktop plies) | Lichess: recall / precision (desktop plies) | bar | "
                  "recommendation |", "|---|---|---|---|---|"]
        for lab in LABELS:
            cells = []
            for s in SAMPLES:
                m = v["samples"][s][lab]
                cells.append(f"{m['recall'] if m['recall'] is not None else '-'} / {m['precision'] if m['precision'] is not None else '-'} "
                             f"({m['desktop']})")
            lines.append(f"| {lab} | {cells[0]} | {cells[1]} | {BAR[lab]} | {v['recommendation'][lab]} |")
        p = v["profile"]
        lines += ["", f"Agreement over all plies: his {v['samples']['his']['_all']['agreement']}, Lichess "
                  f"{v['samples']['lichess']['_all']['agreement']}. Lite profile (fitted on half A): thresholds {p['thresholds']} "
                  f"(default {list(DEFAULT)}); lowest recall/precision over the ladder on A {p['fit_score_A']} (default "
                  f"{p['default_score_A']}).", "", "Half B, ladder labels, recall / precision: default → profile", ""]
        for s in SAMPLES:
            cells = [f"{lab} {p[f'{s}_B_default'][lab]['recall']}/{p[f'{s}_B_default'][lab]['precision']} → "
                     f"{p[f'{s}_B_profile'][lab]['recall']}/{p[f'{s}_B_profile'][lab]['precision']}" for lab in LADDER]
            lines.append(f"- {s}: " + "; ".join(cells))
        inf = v["information"]
        lines.append(f"- not a bar: \"a mistake or worse\" (mistake, miss, blunder as one group), recall / precision: his "
                     f"{inf['his']['mistake_or_worse']['recall']} / {inf['his']['mistake_or_worse']['precision']}, Lichess "
                     f"{inf['lichess']['mistake_or_worse']['recall']} / {inf['lichess']['mistake_or_worse']['precision']}; the desktop's "
                     f"blunders as the lite labels them (his): {inf['his']['confusion']['blunder']}; its mistakes: {inf['his']['confusion']['mistake']}")
        mbp = p["mistake_blunder_only"]
        lines.append(f"- not W11's: the mistake and blunder thresholds alone fitted on A: {mbp['thresholds']}; on B, his "
                     f"{mbp['his_B']}, Lichess {mbp['lichess_B']}")
        lines.append("")
    (OUT / "c3.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({d: (v.get("recommendation") or v) for d, v in summary["by_depth"].items()}, indent=1))


if __name__ == "__main__":
    main()
