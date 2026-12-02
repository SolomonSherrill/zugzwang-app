#!/usr/bin/env python3
"""OPEN-6 C: "Not covered yet" and the counts behind it, on a copy of a backup (read only), beside the drawing's figures.

    ZUGZWANG_DB=<copy> .venv/bin/python tools/open6/not_covered.py [--today 2026-12-01] [--saved "Ruy Lopez:white" ...]

Without --saved, the repertoire is what the app's first open makes of the copy: every opening with a scheduled line, in
that line's colour (OPEN-6's auto-join; DESIGN.md "OPEN-6" C). Every row is keyed by its moves (UCI) and its games' count;
the games are the user's, per `zugzwang.core.repertoire.load_games`.
"""
from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang import config as C  # noqa: E402
from zugzwang.core import repertoire as RP  # noqa: E402
from zugzwang.core.openings import family_key  # noqa: E402

DRAWING = {"white": [("1…d5", 207), ("1…c5", 164), ("1…e6", 136), ("1…c6", 136), ("2…Nf6", 112), ("2…d6", 111)],
           "white_more": [("1…d6", 81)],
           "black": [("1.e4", 1109), ("1.d4", 432), ("1.Nf3", 57)]}


def eco_rows() -> list[tuple[str, str, str]]:
    out = []
    for p in sorted(C.OPENINGS_ECO_DIR.glob("*.tsv")):
        with p.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                out.append((r["eco"].strip(), r["name"].strip(), r["pgn"].strip()))
    return out


def saved_from_schedule(db: str) -> list[tuple[str, str]]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT DISTINCT name, color FROM opening_line_schedule").fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        con.close()
    return sorted({(family_key(n, C.TRAINER_FAMILY_ALIASES), c) for n, c in rows})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--saved", nargs="*")
    a = ap.parse_args()
    db = os.environ.get("ZUGZWANG_DB")
    if not db:
        print("set ZUGZWANG_DB to a copy of a backup", file=sys.stderr)
        return 2
    today = date.fromisoformat(a.today)
    rows = eco_rows()
    saved = [tuple(s.rsplit(":", 1)) for s in a.saved] if a.saved else saved_from_schedule(db)
    games = RP.load_games(db, today)
    print(f"today {today}, window {RP.WINDOW_DAYS} days; games: {sum(g.color == 'white' for g in games)} as White, "
          f"{sum(g.color == 'black' for g in games)} as Black (at least {RP.MIN_PLIES} plies)")
    for color in ("white", "black"):
        mine = [RP.defining_moves(f, rows) for f, c in saved if c == color]
        print(f"\nAs {color}: saved {[f for f, c in saved if c == color]}")
        for f, c in saved:
            if c == color:
                d = RP.defining_moves(f, rows)
                print(f"  {f}: defining {RP.san_text(d)}; in {RP.games_in(games, f, color)} of your games")
        gaps = RP.not_covered(games, color, mine)
        for i, g in enumerate(gaps):
            tag = "row " if i < RP.MAX_ROWS else "more"
            h = RP.hint(g) if color == "black" else []
            hs = ", ".join(f"{RP.move_label(g.moves + (u,))} ({n})" for u, n in h)
            print(f"  {tag} {RP.move_label(g.moves):7s} {g.games:5d}  {RP.after_label(g.moves) or ''}  {' '.join(g.moves)}"
                  + (f"  usual: {hs}" if hs else ""))
        under = RP.not_covered(games, color, mine, min_games=1)
        print(f"  (below {RP.MIN_GAMES}: {len(under) - len(gaps)} more moves, top: "
              + ", ".join(f"{RP.move_label(g.moves)} {g.games}" for g in under[len(gaps):len(gaps) + 5]) + ")")
    print("\nthe drawing:", DRAWING)
    # where the figures differ from the drawing's: its games were Chess.com's only; the app counts every game against a
    # person (repertoire.PEOPLE), so the window's Lichess and Friends games are the difference
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(games)")}
        own = "AND COALESCE(not_owner, 0) = 0" if "not_owner" in cols else ""
        since = (today.toordinal() - RP.WINDOW_DAYS)
        by = con.execute(
            f"SELECT source, player_color, COUNT(*) FROM games WHERE source IN ({','.join('?' * len(RP.PEOPLE))}) "
            f"AND played_at >= ? {own} AND player_color IN ('white', 'black') GROUP BY source, player_color ORDER BY source, player_color",
            (*RP.PEOPLE, date.fromordinal(since).isoformat())).fetchall()
    finally:
        con.close()
    print("games in the window by source (before the 2-ply minimum):", ", ".join(f"{s} as {c} {n}" for s, c, n in by))
    print("the drawing counted Chess.com games only: any Lichess or Friends game above is the difference "
          "(1,939 / 1,758 against its 1,937 / 1,757; 1.e4 1,110 and 1…e5 651 against 1,109 and 650)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
