"""OPEN-2 B: what migration v29's mapping gives on a database (DESIGN.md "OPEN-2", "Mapping today's records").

    .venv/bin/python tools/open2_mapping_counts.py <a copy of the newest backup>

Run it on a COPY (CLAUDE.md "Never touch the owner's data"): opening the copy migrates it to v29, which maps its trainer
records into the schedule on the day of the run. Prints the progress rows by ruling 18's kind, the schedule rows by state
and due date, and every row (ECO, name, colour, kind, state, due), so the mapping can be checked row by row.
"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zugzwang.core import open_schedule as OS  # noqa: E402
from zugzwang.core.database import Database, trainer_mastered  # noqa: E402


def main(path: str) -> None:
    db = Database(Path(path))
    today = date.today()
    prog = {(r["eco"], r["name"], r["color"]): dict(r) for r in db._conn.execute(
        "SELECT * FROM opening_trainer_progress").fetchall()}
    sched = db.all_line_schedules()
    comps = db._conn.execute("SELECT COUNT(*) FROM opening_trainer_completions").fetchone()[0]

    def kind(r):
        if trainer_mastered(r):
            return "mastered"
        if (r["completions"] or 0) > 0:
            return "finished"
        return "tried" if (r["attempts"] or 0) > 0 else "none"

    version = db._conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
    print(f"day of the mapping: {today.isoformat()}; schema_version {version}")
    print(f"progress rows: {len(prog)}; completions rows: {comps}; schedule rows: {len(sched)}")
    print("progress rows by kind:", dict(sorted(Counter(kind(r) for r in prog.values()).items())))
    print("schedule rows by state today:", dict(sorted(Counter(OS.shown_state(v['schedule'], today)
                                                               for v in sched.values()).items())))
    print("schedule rows by due date:", dict(sorted(Counter(v["schedule"].due_on.isoformat()
                                                            for v in sched.values()).items())))
    missing = [k for k in prog if k not in sched]
    print(f"progress rows with no schedule row: {len(missing)}")
    print("rows (eco, name, colour, kind, stored state, interval, due):")
    for k in sorted(prog):
        s = sched.get(k, {}).get("schedule")
        print("  ", k[0], k[1], k[2], kind(prog[k]), s.state if s else "-", s.interval_days if s else "-",
              s.due_on.isoformat() if s else "-")
    db.close()


if __name__ == "__main__":
    main(sys.argv[1])
