"""WEB-0 C11 (WEB.md W15): is the rating Chess.com lists in a game the player's rating before the game or after it?

    python tools/web0/c11_ratings.py <copy of the database> [out.json]

For each of his rated Chess.com games (his side's rating from the PGN's WhiteElo/BlackElo), the next rated game of his in the same time
class (by played_at): if the listed rating is the one *after* the game, the change to the next game's listed rating has the sign of
the *next* game's result; if *before*, of *this* game's. Pairs where the rating did not move or the game that decides is a draw are
not counted. Only counts are written (no game ids). Opens the copy read-only.
"""
import io
import json
import sys
from collections import defaultdict

import chess.pgn


def main() -> None:
    import sqlite3
    con = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
    rows = con.execute("SELECT played_at, player_color, result, speed, pgn FROM games WHERE source='chesscom' AND rated=1 "
                       "AND player_color IN ('white','black') ORDER BY played_at").fetchall()
    by_speed = defaultdict(list)
    for played_at, color, result, speed, pgn in rows:
        h = chess.pgn.read_headers(io.StringIO(pgn))
        if h is None:
            continue
        elo = h.get("WhiteElo" if color == "white" else "BlackElo")
        if not elo or not elo.isdigit():
            continue
        score = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(result)
        if score is None:
            continue
        mine = score if color == "white" else 1.0 - score
        by_speed[speed or "?"].append((played_at, int(elo), mine))
    tally = {"after": 0, "before": 0, "neither": 0, "pairs": 0, "skipped_flat_or_draw": 0}
    per = {}
    for sp, games in by_speed.items():
        t = {"after": 0, "before": 0, "pairs": 0}
        for (a, b) in zip(games, games[1:]):
            d = b[1] - a[1]
            if d == 0 or a[2] == 0.5 or b[2] == 0.5:
                tally["skipped_flat_or_draw"] += 1
                continue
            sign = 1 if d > 0 else -1
            fits_after = sign == (1 if b[2] == 1.0 else -1)
            fits_before = sign == (1 if a[2] == 1.0 else -1)
            t["pairs"] += 1
            t["after"] += fits_after
            t["before"] += fits_before
            tally["pairs"] += 1
            tally["after"] += fits_after
            tally["before"] += fits_before
            tally["neither"] += (not fits_after and not fits_before)
        per[sp] = t
    out = {"games": sum(len(v) for v in by_speed.values()), **tally,
           "share_after": round(tally["after"] / tally["pairs"], 4) if tally["pairs"] else None,
           "share_before": round(tally["before"] / tally["pairs"], 4) if tally["pairs"] else None, "by_time_class": per}
    print(json.dumps(out, indent=1))
    if len(sys.argv) > 2:
        open(sys.argv[2], "w").write(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
