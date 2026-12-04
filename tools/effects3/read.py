"""EFFECTS-3 C5: his read of 10 later-phase lines (EVAL.md "EFFECTS-3", C5). No engine. The run does not wait for it.

    python tools/effects3/read.py      # after phases.py draw: .work/design/reads/EFFECTS-3-phases.html, review/reads/EFFECTS-3-phases.md

The 10 lines (.work/effects3/read.key.jsonl): 5 middlegame, 5 endgame, his games, no game any earlier round, page or this run's markers
saw, one per game, in the order of sha1("effects3-read:" + key + ":" + ply + ":" + form); the line by the app's core (R15 on). Each card as
EFFECTS-2B's final read (tools/effects2/read2b.py, its page reused): the boards, the engine's line, the line as Review shows it; true
(ok / partly / wrong), worth showing as written (yes / no), a note; kept across a reload; "Copy my answers".
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.effects1 import common as E1  # noqa: E402
from tools.effects1 import marks as MK1  # noqa: E402
from tools.effects1 import read as R1  # noqa: E402
from tools.effects2 import read2b as RB  # noqa: E402

DATA = E1.MAIN / ".work" / "effects3"
QUESTION = ("Each card is a move from one of your games, later in the game than the lines you read before (middlegames and endgames), "
            "with the line the app would show under it in Review. For each line: is it true (ok, partly, wrong), and is it worth showing "
            "as written (yes, no)? Add a note where you like. \"Your\" is the side that moved.")


def main() -> int:
    rs = [json.loads(l) for l in open(DATA / "read.key.jsonl")]
    md = ["# EFFECTS-3: his read of 10 later-phase lines (2026-12-04)", "",
          "**For the owner; the run does not wait for it.** " + QUESTION.replace('\\"', '"') + " The page: "
          "~/zugzwang/.work/design/reads/EFFECTS-3-phases.html (boards, the three answers, kept across a reload, \"Copy my answers\"). "
          "Your games, none a marker, labeller or page saw; 5 middlegame, 5 endgame (Lichess's divider). The markers' round on 60 such "
          "lines decides which phases show the line now; your answers can overturn it.", "",
          "| # | phase | position | the move | the line as in Review | the engine's line | true | worth showing | note |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rs:
        line = MK1.numbered_line(r["fen"], [r["uci"]] + r["stored_after"][:11])
        md.append(f"| {r['id']} | {r['phase']} | [your game, ply {r['ply']}]({R1.link(r['key'])}) | {r['san']} | {r['sentence']} | {line} "
                  f"|  |  |  |")
    (ROOT / "review" / "reads" / "EFFECTS-3-phases.md").write_text("\n".join(md) + "\n")
    page = (RB.PAGE.replace("EFFECTS-2B: the final read", "EFFECTS-3: later-phase lines")
            .replace("The final read (EFFECTS-2B)", "Later-phase lines (EFFECTS-3)")
            .replace("EFFECTS-2B read v1", "EFFECTS-3 phases read v1"))
    import tempfile
    from types import SimpleNamespace
    old = (RB.PAGE, RB.QUESTION, RB.STORE, RB.E1)
    with tempfile.TemporaryDirectory() as tmp:     # read2b writes to its own fixed name: here, under a temporary folder only
        RB.PAGE, RB.QUESTION, RB.STORE = page, QUESTION, "effects3-phases-read-v1"
        RB.E1 = SimpleNamespace(MAIN=Path(tmp), ROOT=E1.ROOT)
        try:
            src = RB.write_page(rs)
        finally:
            RB.PAGE, RB.QUESTION, RB.STORE, RB.E1 = old
        out = E1.MAIN / ".work" / "design" / "reads" / "EFFECTS-3-phases.html"
        out.write_text(src.read_text())
    print(f"# EFFECTS-3 C5 (2026-12-04): his read, {len(rs)} lines; the page {out.relative_to(E1.MAIN)}, review/reads/EFFECTS-3-phases.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
