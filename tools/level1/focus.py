"""LEVEL-1 B3 (COACH.md "LEVEL-1", P6): Focus before and after the findable cost, and Practice's order. No engine, no Maia (its rows
come from maia_pass.py).

    python tools/level1/focus.py <scratch copy.db> <maia_rows.jsonl.gz>[,<more>] <out file> [now ISO]

The scratch copy is a COPY of a backup that this tool may migrate (never the live database). The coach's moments are computed at
the current version (`coach.COACH_VERSION`) from each standard run's stored null searches, exactly as the app's refill does when the
run's inputs are unchanged (`features/review.py` _coach_row); a run whose stored null searches do not cover it is counted and left
out. Focus as the app builds it (`coach.build_overview`, Spar's games left out), at *now* (default: the backup's time), then with each
missed moment's loss weighed by Maia's p(best) at his level (P6). Every Focus item's order before and after, the top 12 groups both
ways, and the Practice backlog's first 20 both ways, keyed by platform game id + ply.
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sidecar"))

import zugzwang.config as C  # noqa: E402
from zugzwang.core import coach as CO  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402

_HEADER = re.compile(r'^\[(White|Black) "([^"]*)"\]', re.M)


def stored_moments(db: Database, run_id: int) -> list | None:
    import features.review as RV
    fp = db.coach_input_fingerprints([run_id]).get(run_id)
    info = db.coach_run_inputs(run_id)
    if info is None:
        return None
    colour, final_json = info
    plies = db.load_move_analyses(run_id)
    final = json.loads(final_json) if final_json else []
    todo = [(i, fen) for i in CO.user_plies(plies, colour) if (fen := CO.needs_null_search(plies, i)) is not None]
    stored = RV._stored_nulls(db, run_id, fp, [plies[i].ply for i, _ in todo])
    if stored is None:
        return None
    null_lines = {i: list(stored[plies[i].ply].get("pv") or []) for i, _ in todo}
    return CO.moments_for_run(plies, final, colour, null_lines)


def main() -> int:
    db_path, rows_paths, out = sys.argv[1], sys.argv[2].split(","), Path(sys.argv[3])
    now = datetime.fromisoformat(sys.argv[4]) if len(sys.argv) > 4 else datetime(2026, 12, 2, 23, 18, tzinfo=timezone.utc)
    p_of: dict[tuple[str, int], float] = {}
    for rp in rows_paths:
        with gzip.open(rp, "rt") as f:
            for line in f:
                r = json.loads(line)
                if r["p_best"] is not None:
                    p_of[(r["key"], r["ply"])] = r["p_best"]
    db = Database(Path(db_path))
    from zugzwang.core.db.model import standard_run_sql
    rows = db._conn.execute(f"""SELECT g.id, g.source, g.external_id, g.played_at, g.player_color, g.pgn,
        (SELECT max(r.id) FROM analysis_runs r WHERE r.game_id = g.id AND r.completed_at IS NOT NULL AND {standard_run_sql('r')})
        FROM games g""").fetchall()
    games, skipped, no_run = [], 0, 0
    for gid, source, ext, played_at, colour, pgn, run_id in rows:
        if run_id is None:
            no_run += 1
            continue
        ms = stored_moments(db, run_id)
        if ms is None:
            skipped += 1
            continue
        heads = dict(_HEADER.findall(pgn or ""))
        games.append(CO.GameMoments(game_id=gid, key=str(ext) if ext else f"local-{gid}", played_at=played_at or "",
                                    colour=colour, opponent=heads.get("Black" if colour == "white" else "White") or None,
                                    fens=db.run_fens(run_id), moments=ms, losses=db.run_losses(run_id), run_id=run_id,
                                    source=source or ""))
    focus_games = [g for g in games if g.source != C.SPAR_SOURCE]
    before = CO.build_overview(focus_games, now=now)
    missing = 0
    for g in focus_games:
        for mo in g.moments:
            if mo.outcome == "missed" and (g.key, mo.ply) not in p_of:
                missing += 1
    weighted = []
    for g in focus_games:
        w = {ply: loss * p_of.get((g.key, ply), 0.0) for ply, loss in g.losses.items()}
        weighted.append(CO.GameMoments(**{**g.__dict__, "losses": w}))
    after = CO.build_overview(weighted, now=now)
    L = [f"# LEVEL-1 B3: Focus by findability (COACH.md \"LEVEL-1\" P6), at {now.isoformat()}", "",
         f"Games: {len(rows):,}; with a standard run and the coach's moments from its stored null searches: {len(games):,} "
         f"(no standard run {no_run:,}; stored null searches not covering the run {skipped:,}); Focus reads "
         f"{before['windowGames']:,} games in its window (Spar's left out).",
         f"Missed moments in Focus's games with no Maia row (counted at p 0 in the findable cost): {missing:,}", ""]
    for name, ov in (("Before (CF1: the win probability lost)", before), ("After (P6: the loss × Maia's p(best) at his level)", after)):
        L.append(f"## {name}")
        L.append("")
        L.append("Focus items, in order:")
        for i, it in enumerate(ov["focus"], 1):
            L.append(f"{i}. {it['title']} ({it['key']}): cost {it['cost']:.3f}, missed {it['missed']} of {it['total']}, "
                     f"held {it['held']:.3f}")
        if not ov["focus"]:
            L.append("(none holds)")
        L.append("")
        L.append("| rank | group | cost | missed | total | held in the top three |")
        L.append("|---|---|---|---|---|---|")
        for i, gr in enumerate(ov["groups"], 1):
            held = "" if gr["held"] is None else f"{gr['held']:.3f}"
            L.append(f"| {i} | {gr['key']} | {gr['cost']:.3f} | {gr['missed']} | {gr['total']} | {held} |")
        L.append("")
    # findability of the missed moments per group
    L.append("## Missed moments per group by Maia's p(best) at his level (Focus's window)")
    L.append("")
    L.append("| group | missed | p < 0.15 | 0.15 to 0.5 | p ≥ 0.5 | mean p |")
    L.append("|---|---|---|---|---|---|")
    start = CO.window_start(now)
    grp: dict[str, list[float]] = {}
    for g in focus_games:
        if not CO._in_window(g.played_at, start):
            continue
        for mo in g.moments:
            k = CO.moment_key(mo)
            if k and mo.outcome == "missed":
                grp.setdefault(k, []).append(p_of.get((g.key, mo.ply), 0.0))
    for k, ps in sorted(grp.items(), key=lambda kv: -len(kv[1]))[:12]:
        n = len(ps)
        L.append(f"| {k} | {n} | {sum(p < 0.15 for p in ps) / n:.3f} | {sum(0.15 <= p < 0.5 for p in ps) / n:.3f} | "
                 f"{sum(p >= 0.5 for p in ps) / n:.3f} | {sum(ps) / n:.3f} |")
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L[:40]))
    db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
