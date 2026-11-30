"""POS-2 D: the owner's read of the slide line, review/reads/POS-2-slide.md (POSITIONAL.md "POS-2", D). No engine.

    python tools/pos2/slide_read.py <copy.db> <slide_B.tsv> <out.md>

20 of half B's lines drawn with seed 20261130: the game link, the line, the stretch's moves (every move from the user's first
to the user's last of the stretch, the user's with their stored labels) and the user's standing before and after each of the
user's moves, with an empty verdict column.
"""
from __future__ import annotations

import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core.classification import win_prob  # noqa: E402
from zugzwang.core.database import standard_run_sql  # noqa: E402


def main() -> int:
    db, tsv, out = sys.argv[1:4]
    if Path(db).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    rows = [x.rstrip("\n").split("\t") for x in open(tsv)][1:]
    rng = random.Random(20261130)
    pick = sorted(rng.sample(rows, min(20, len(rows))), key=lambda r: r[0])
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    md = ["# POS-2 — the slide line, for the owner (2026-11-30)", "",
          "**For the owner; the line is behind the switch `REPORT_SLIDE`, off. It ships only after this read.** Twenty of your "
          "games (half B, seed 20261130) where Review's report would add one line: a stretch of your consecutive moves, none "
          "labelled mistake, miss or blunder, over which your standing fell by 20 points or more (at least 3 moves; the "
          "largest such stretch in the game). The figures are the report's own win percentages, read conservatively (your "
          "lowest estimate where the stretch starts, your highest where it ends).", "",
          "**The question:** is the line true and useful as written? Write \"ok\", or what is off, in the last column.", "",
          "| # | game | the line | the stretch: your moves (label, your standing before → after) | your read |",
          "|---|---|---|---|---|"]
    for n, r in enumerate(pick, 1):
        key, side, a, b = r[0], r[1], int(r[2]), int(r[3])
        run = con.execute(f"""SELECT r.id FROM games g JOIN analysis_runs r ON r.game_id = g.id WHERE g.source = 'chesscom'
            AND g.external_id = ? AND r.completed_at IS NOT NULL AND {standard_run_sql('r')} ORDER BY r.id DESC LIMIT 1""",
                          (key,)).fetchone()[0]
        mas = con.execute("""SELECT ply, fen_before, played_uci, score_before_cp, score_before_mate, score_after_cp,
            score_after_mate, classification FROM move_analyses WHERE run_id = ? AND ply BETWEEN ? AND ? ORDER BY ply""",
                          (run, a, b)).fetchall()
        parts = []
        for ply, fen, uci, sbc, sbm, sac, sam, lab in mas:
            bd = chess.Board(fen)
            san = bd.san(chess.Move.from_uci(uci))
            num = f"{bd.fullmove_number}." if bd.turn == chess.WHITE else f"{bd.fullmove_number}…"
            mine = (bd.turn == chess.WHITE) == (side == "white")
            if mine:
                pb = win_prob(sbc, sbm) if (sbc is not None or sbm is not None) else None
                pa = win_prob(sac, sam) if (sac is not None or sam is not None) else None
                fig = f"{round(100 * pb)} → {round(100 * pa)} %" if pb is not None and pa is not None else "unscored"
                parts.append(f"**{num}{san}** ({lab}, {fig})")
            else:
                parts.append(f"{num}{san}")
        md.append(f"| S{n} | [{key}](https://www.chess.com/game/live/{key}) (you: {side}) | {r[9]} | {' '.join(parts)} | |")
    md += ["", "The figures in the stretch column are each of your moves' own stored depth-14 scores (before the move → after "
           "it); the line's ends read every stored estimate of the two end positions, so they can differ by a point or two."]
    open(out, "w").write("\n".join(md) + "\n")
    print(f"{len(pick)} lines -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
