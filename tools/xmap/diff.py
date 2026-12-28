"""EXPLAIN-MAP E12: a study's output against the baseline, by stratum (EXPLANATIONS.md "EXPLAIN-MAP").

    python tools/xmap/diff.py <study.jsonl> [--by label,phase,tactical] [--half B] [--baseline review/scratch/xmap/baseline.jsonl]

The study: one JSON row per move it would change: corpus, key, ply, families (what would speak; [] = silent) and text (common.text_hash of
the shown texts, or the texts themselves as a list). A move it does not name is unchanged. Beside it <study>.meta.json with the copy_sha256
it was made from: another copy is refused (--any-copy to compare anyway, said in the output). Strata: any of label, phase, tactical, whose,
corpus, tc, band, colour, half. Points: the expected points the mover lost.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

#: the baseline's own .meta.json has to lie beside it (committed; the .jsonl is not)
FIELDS = ("label", "phase", "tactical", "whose", "corpus", "tc", "band", "colour", "half")


def meta_of(p: Path) -> dict:
    m = p.with_suffix(".meta.json")
    return json.loads(m.read_text()) if m.exists() else {}


def compare(base: list[dict], study: list[dict], by: tuple[str, ...]) -> tuple[dict, list]:
    """{stratum: counts} and the study's rows that are not in the baseline."""
    st = {(r["corpus"], r["key"], r["ply"]): r for r in study}
    out: dict = defaultdict(lambda: dict.fromkeys(("moves", "points", "silent_before", "silent_after", "silent_points_before", "silent_points_after",
                                                   "now_speaks", "now_silent", "text_changed"), 0))
    for b in base:
        s = st.pop((b["corpus"], b["key"], b["ply"]), None)
        x = out[tuple(str(b[f]) for f in by)]
        p = b["loss"] or 0.0
        after_silent = b["silent"] if s is None else not s["families"]
        x["moves"] += 1
        x["points"] += p
        x["silent_before"] += b["silent"]
        x["silent_after"] += after_silent
        x["silent_points_before"] += p if b["silent"] else 0
        x["silent_points_after"] += p if after_silent else 0
        x["now_speaks"] += b["silent"] and not after_silent
        x["now_silent"] += after_silent and not b["silent"]
        if s is not None and not after_silent and not b["silent"]:
            t = s.get("text")
            x["text_changed"] += (C.text_hash(t) if isinstance(t, list) else t) != b["text"]
    return dict(out), sorted(st)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("study", type=Path)
    ap.add_argument("--by", default="label,phase,tactical")
    ap.add_argument("--half", choices=("A", "B"))
    ap.add_argument("--corpus", choices=("his", "lichess"), default="his")
    ap.add_argument("--whose", default=None)
    ap.add_argument("--baseline", type=Path, default=C.MAIN / "review" / "scratch" / "xmap" / "baseline.jsonl")
    ap.add_argument("--any-copy", action="store_true")
    a = ap.parse_args(argv)
    by = tuple(a.by.split(","))
    if any(f not in FIELDS for f in by):
        ap.error(f"--by: any of {', '.join(FIELDS)}")
    mb, ms = meta_of(a.baseline), meta_of(a.study)
    same = bool(mb.get("copy_sha256")) and mb.get("copy_sha256") == ms.get("copy_sha256")
    if not mb and not a.any_copy:
        print(f"refused: no {a.baseline.with_suffix('.meta.json').name} beside the baseline (it is committed: review/scratch/xmap/)")
        return 2
    if not same and not a.any_copy:
        print(f"refused: the study's copy ({ms.get('copy_sha256')}) is not the baseline's ({mb.get('copy_sha256')})")
        return 2
    whose = a.whose or ("his" if a.corpus == "his" else "mover")

    def keep(r):
        return r["corpus"] == a.corpus and r["whose"] == whose and (a.half is None or r["half"] == a.half)
    base = [r for r in C.rows(a.baseline) if keep(r)]
    keys = {(r["corpus"], r["key"], r["ply"]) for r in base}
    study = list(C.rows(a.study))
    inside = [r for r in study if (r["corpus"], r["key"], r["ply"]) in keys]
    d, _ = compare(base, inside, by)
    print(f"baseline {mb.get('sha256', '?')[:12]} (code {mb.get('code')}); study {a.study.name}: {len(study)} rows, {len(inside)} in {a.corpus} / {whose}"
          f"{' / half ' + a.half if a.half else ''}{'' if same else '; NOT THE SAME COPY'}")
    print(" / ".join(by) + " | moves | points | silent points before -> after | silent moves before -> after | now speaks | now silent | text changed")
    tot = defaultdict(float)
    for k, x in sorted(d.items(), key=lambda kv: kv[1]["silent_points_after"] - kv[1]["silent_points_before"]):
        for f, v in x.items():
            tot[f] += v
        print(f"{' / '.join(k)} | {x['moves']} | {x['points']:.1f} | {x['silent_points_before']:.1f} -> {x['silent_points_after']:.1f} | "
              f"{x['silent_before']} -> {x['silent_after']} | {x['now_speaks']} | {x['now_silent']} | {x['text_changed']}")
    print(f"all | {tot['moves']:.0f} | {tot['points']:.1f} | {tot['silent_points_before']:.1f} -> {tot['silent_points_after']:.1f} | "
          f"{tot['silent_before']:.0f} -> {tot['silent_after']:.0f} | {tot['now_speaks']:.0f} | {tot['now_silent']:.0f} | {tot['text_changed']:.0f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
