"""BRIL-4 B (BRILLIANT.md "BRIL-4", P1): one Chess.com game into the COPY only, as the app's sync and analysis loop do it.

    ZUGZWANG_DB=<copy> ZUGZWANG_DATA_DIR=<tmp> python tools/bril4/import_game.py <chess.com handle> <game id> <book.bin>

The app's own fetch (platform_sync.fetch_chesscom_games: the public archive, newest month first), saved with the fields the sync's
save_game passes, then analysed at the standard depth (14) by analysis.analyze_game_plies with the app's engine settings, the book given
(read only) and the PGN ratings, BR-F's and BR-H's searches and M1's proof inside it, stored by save_analysis_run +
complete_analysis_run as the sync's _save_run does; not its pattern facts or brilliant stamp (`_write_pattern_facts`,
`_stamp_brilliant`), which no BRIL-4 tool reads. The run's provenance records no book ("book": null): the temporary data folder has no
book in use, and the book is passed to the analysis directly. Prints the run id. No game id or handle lives in this file (the public
scan)."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.bril4 import common as CM  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core import labelling, provenance  # noqa: E402
from zugzwang.core.analysis import analyze_game_plies  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402
from zugzwang.core.openings import OpeningsBook  # noqa: E402
from zugzwang.core.platform_sync import fetch_chesscom_games  # noqa: E402


def main(handle: str, ext: str, book_path: str) -> None:
    db = Database(Path(os.environ["ZUGZWANG_DB"]))
    book = OpeningsBook(Path(book_path))
    row = db._conn.execute("SELECT id FROM games WHERE source = 'chesscom' AND external_id = ?", (ext,)).fetchone()
    if row is None:
        games = fetch_chesscom_games(handle, usernames=[handle], openings=book)
        pg = next((g for g in games if g.external_id == ext), None)
        if pg is None:
            raise SystemExit(f"not in the archive's recent games ({len(games)} fetched)")
        gid = db.save_game(played_at=pg.played_at, player_color=pg.player_color, skill_level=0, result=pg.result,
                           termination=pg.termination, move_count=pg.move_count, pgn=pg.pgn, final_fen=pg.final_fen,
                           opening_eco=pg.opening_eco, opening_name=pg.opening_name, source="chesscom",
                           external_id=pg.external_id, not_owner=pg.not_owner)
        print(f"saved game {gid} ({pg.played_at})")
    else:
        gid = row[0]
        print(f"already in the copy: game {gid}")
    rec = db.get_game(gid)
    depth = int(C.ANALYSIS_STANDARD_DEPTH)
    eng = CM.engine()
    t0 = time.monotonic()
    analyses, summary, final = [], None, []
    for ev in analyze_game_plies(eng, rec.pgn, depth, openings=book, ratings=labelling.game_ratings(rec.source, rec.pgn)):
        if ev[0] == "ply":
            if ev[3].ply < len(analyses):
                analyses[ev[3].ply] = ev[3]          # a brilliant ply comes again with M1's proof (BOARD-2 E1)
            else:
                analyses.append(ev[3])
        elif ev[0] == "done":
            summary, final = ev[1], ev[2]
        elif ev[0] in ("error", "engine_died"):
            raise SystemExit(f"analysis failed: {ev}")
    secs = time.monotonic() - t0
    name = eng.id.get("name")
    eng.quit()
    run_id = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=depth,
                                  provenance=provenance.engine_run(engine_name=name, engine_path=Path(CM.STOCKFISH),
                                                                   depth=depth, has_book=book.has_book))
    db.complete_analysis_run(run_id, summary, white_accuracy=(summary.get("white") or {}).get("accuracy"),
                             black_accuracy=(summary.get("black") or {}).get("accuracy"), plies=analyses,
                             final_lines=final)
    print(f"run {run_id}: {len(analyses)} plies at depth {depth}, {secs:.1f} s ({name}; one engine, one thread; load {CM.load()})")


if __name__ == "__main__":
    main(*sys.argv[1:4])
