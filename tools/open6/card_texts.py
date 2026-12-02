#!/usr/bin/env python3
"""OPEN-6 C: which approved descriptions skip their first sentence on an Explore card (opening_descriptions.card_text), and
what each card then shows first.

    .venv/bin/python tools/open6/card_texts.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang.core import opening_descriptions as od  # noqa: E402


def main() -> int:
    got = od.approved()
    skip = {f: s for f, s in got.items() if s["card"] != s["text"]}
    print(f"{len(got)} descriptions shown; {len(skip)} skip their first sentence on the card, {len(got) - len(skip)} keep it; "
          f"{sum(1 for s in skip.values() if not s['card'])} have nothing left")
    for f in sorted(got):
        s = got[f]
        end = od.first_sentence_end(s["text"])
        first = s["text"][:end] if end else s["text"]
        tag = "SKIP" if f in skip else "keep"
        print(f"\n{tag} {f}\n  first: {first[:200]}\n  card:  {s['card'][:140] or '(nothing)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
