#!/usr/bin/env python3
"""OPEN-3 C, OPEN-5 E: apply the owner's review (the JSON a review page's "Copy results" gives) to the descriptions' bundle.

    .venv/bin/python tools/open3/apply_review.py <results.json | -> [--bundle PATH] [--date YYYY-MM-DD] [--dry-run]

Per family in the results:
- "approve": the entry ships as fetched: approved, its text the trimmed original, credited "From Wikipedia";
- "edit" with a text: approved, its text the owner's, adapted (credited "Adapted from Wikipedia") unless the text is the
  original word for word;
- "reject": not approved (shows nothing).
Each records {"verdict", "date"} under "review". Families the results do not name are left as they are.

OPEN-5's page (kind "open5-review") names a part per family: "paragraph" (the entry's lead paragraph, `entry["paragraph"]`:
approve, edit or reject it the same way; an approved paragraph shows in place of the short text) or "entry" (the entry itself:
a borrowed text for a family without an article of its own, or a short text).
Everything is checked before anything is written: an unknown family, a revision that is not the bundle's (the results were
made from another fetch), an unknown verdict or an empty edit stops it with nothing written (exit 1).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "zugzwang/assets/openings/descriptions.json"
VERDICTS = ("approve", "edit", "reject")
KINDS = ("open3-review", "open5-review")
PARTS = ("entry", "paragraph")


class ReviewError(ValueError):
    pass


def apply(bundle: dict, results: dict, date: str) -> tuple[dict, dict[str, int]]:
    """The bundle with the review applied (a new dict) and the counts per verdict. Raises ReviewError on any problem."""
    kind = results.get("kind")
    if kind not in KINDS:
        raise ReviewError(f"not a descriptions review (kind is not one of {', '.join(KINDS)})")
    items = results.get("results")
    if not isinstance(items, dict):
        raise ReviewError("no 'results' object")
    entries = bundle["entries"]
    problems = []
    for fam, r in items.items():
        e = entries.get(fam)
        if e is None:
            problems.append(f"{fam}: no such family in the bundle" + (" (it has no description)" if fam in bundle.get("none", {}) else ""))
            continue
        part = r.get("part", "entry") if kind == "open5-review" else "entry"
        if part not in PARTS:
            problems.append(f"{fam}: unknown part {part!r}")
            continue
        if part == "paragraph" and not e.get("paragraph"):
            problems.append(f"{fam}: no paragraph in the bundle")
            continue
        target = e["paragraph"] if part == "paragraph" else e
        if r.get("verdict") not in VERDICTS:
            problems.append(f"{fam}: unknown verdict {r.get('verdict')!r}")
        if r.get("revision") != target["revision"]:
            problems.append(f"{fam}: reviewed revision {r.get('revision')} is not the bundle's {target['revision']}")
        if r.get("verdict") == "edit" and not str(r.get("text") or "").strip():
            problems.append(f"{fam}: an edit with no text")
    if problems:
        raise ReviewError("; ".join(problems))
    out = json.loads(json.dumps(bundle))
    counts = {v: 0 for v in VERDICTS}
    for fam, r in items.items():
        e = out["entries"][fam]
        if kind == "open5-review" and r.get("part", "entry") == "paragraph":
            e = e["paragraph"]
        v = r["verdict"]
        counts[v] += 1
        if v == "approve":
            e.update(approved=True, text=e["original"], adapted=False)
        elif v == "edit":
            text = " ".join(str(r["text"]).split())
            e.update(approved=True, text=text, adapted=(text != e["original"]))
        else:
            e.update(approved=False, text=e["original"], adapted=False)
        e["review"] = {"verdict": v, "date": date}
    return out, counts


def summary(bundle: dict) -> tuple[int, int, int]:
    """What the app then shows, as the loader decides it (zugzwang/core/opening_descriptions.py): an entry shows its approved
    paragraph, else its approved text. Returns (entries shown, of them adapted, of them as their paragraph)."""
    shown = adapted = paras = 0
    for e in bundle["entries"].values():
        p = e.get("paragraph") or {}
        if p.get("approved") is True:
            shown, paras, adapted = shown + 1, paras + 1, adapted + bool(p.get("adapted"))
        elif e.get("approved") is True:
            shown, adapted = shown + 1, adapted + bool(e.get("adapted"))
    return shown, adapted, paras


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="the review page's JSON, or - for stdin")
    ap.add_argument("--bundle", default=str(BUNDLE))
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    raw = sys.stdin.read() if a.results == "-" else Path(a.results).read_text(encoding="utf-8")
    path = Path(a.bundle)
    bundle = json.loads(path.read_text(encoding="utf-8"))
    try:
        out, counts = apply(bundle, json.loads(raw), a.date)
    except (ReviewError, ValueError) as exc:
        print(f"error: {exc}; nothing written", file=sys.stderr)
        return 1
    shown, adapted, paras = summary(out)
    print(f"approve {counts['approve']}, edit {counts['edit']}, reject {counts['reject']}; "
          f"{shown} of {len(out['entries'])} entries now shown ({adapted} adapted; {paras} as their lead paragraph)"
          + (" (dry run)" if a.dry_run else ""))
    if not a.dry_run:
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
