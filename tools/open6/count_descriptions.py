#!/usr/bin/env python3
"""OPEN-6 B: what the descriptions' bundle shows, counted by the app's own loader (zugzwang/core/opening_descriptions.py).

    .venv/bin/python tools/open6/count_descriptions.py [--bundle PATH]

Prints, over the trainer's families (the bundle's "families"): the entries shown as their lead paragraph, shown as their short
text, the borrowed entries shown (a parent's paragraph or a broader article's section), and the families that show nothing
(blank: an entry not approved, or no entry at all).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang.core import opening_descriptions as od  # noqa: E402


def counts(path: Path) -> dict[str, int]:
    bundle = json.loads(path.read_text(encoding="utf-8"))
    shown = od.approved(path)
    fams = int(bundle.get("families") or 0)
    borrowed = sum(1 for s in shown.values() if s["borrowed"])
    para = sum(1 for s in shown.values() if not s["borrowed"] and s["what"] == "paragraph")
    short = sum(1 for s in shown.values() if not s["borrowed"] and s["what"] == "short")
    return {"families": fams, "entries": len(bundle["entries"]), "paragraphs shown": para, "short texts shown": short,
            "borrowed shown": borrowed, "blank": fams - len(shown)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", default=str(ROOT / "zugzwang/assets/openings/descriptions.json"))
    c = counts(Path(ap.parse_args().bundle))
    print(", ".join(f"{k} {v}" for k, v in c.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
