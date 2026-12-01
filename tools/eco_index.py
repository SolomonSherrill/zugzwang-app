#!/usr/bin/env python3
"""tools/eco_index.py [--check] — write zugzwang/assets/openings/eco/index.json (POLISH-1 D).

Each ECO TSV row's final position (its PGN replayed), keyed by the TSVs' sha256, so the sidecar's start reads the ECO
table instead of replaying 3,704 PGNs (`core/openings.py`, `_load_eco`). Run it after changing a TSV; with --check it
writes nothing and exits 1 when the committed index is not what it would write. `tests/test_eco_index.py` runs the check.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import zugzwang.config as C  # noqa: E402
from zugzwang.core.openings import ECO_INDEX_NAME, eco_digest, eco_row_fens  # noqa: E402


def build(eco_dir: Path = C.OPENINGS_ECO_DIR) -> str:
    files = {p.name: eco_row_fens(p) for p in sorted(eco_dir.glob("*.tsv"))}
    return json.dumps({"sha256": eco_digest(eco_dir), "files": files}, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    target = C.OPENINGS_ECO_DIR / ECO_INDEX_NAME
    text = build()
    if "--check" in sys.argv:
        ok = target.is_file() and target.read_text(encoding="utf-8") == text
        print("ECO index up to date" if ok else f"ECO index stale: run python3 tools/eco_index.py and commit {target.relative_to(ROOT)}")
        sys.exit(0 if ok else 1)
    target.write_text(text, encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)} ({len(text)} bytes)")
