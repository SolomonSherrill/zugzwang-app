"""Print one game's tactical event record (TIMELINE-1; TIMELINE.md): its ideas and events with their evidence.

    ZUGZWANG_DB=<a copy of a backup> python tools/timeline_dump.py <platform game id> [--ply A-B] [--window N]

Reads the game's standard run (the one Review shows) and computes the record from the stored analysis as the app does
(zugzwang/core/timeline.py; no engine). With --stored it prints the rows stored in the timeline tables instead.
Never point ZUGZWANG_DB at the live database: use a copy of a backup.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chess  # noqa: E402

from zugzwang.core import coach as CO  # noqa: E402
from zugzwang.core import timeline as TL  # noqa: E402
from zugzwang.core.database import Database, standard_run_sql  # noqa: E402


def find_run(db: Database, key: str) -> tuple[int, int, str, int] | None:
    """(game id, run id, player colour, depth) of the game's standard run, by platform id (or local-<id>)."""
    con = db._conn
    if key.startswith("local-"):
        rows = con.execute("SELECT id, player_color FROM games WHERE id = ?", (int(key[6:]),)).fetchall()
    elif key.startswith("friends:"):
        rows = con.execute("SELECT id, player_color FROM games WHERE external_id = ?", (key[8:],)).fetchall()
    else:
        rows = con.execute("SELECT id, player_color FROM games WHERE external_id = ? OR external_id LIKE ?",
                           (key, f"%/{key}")).fetchall()
    for gid, colour in rows:
        r = con.execute(f"""SELECT id, depth FROM analysis_runs r WHERE game_id = ? AND completed_at IS NOT NULL
                            AND {standard_run_sql('r')} ORDER BY id DESC LIMIT 1""", (gid,)).fetchone()
        if r:
            return gid, r[0], colour, r[1]
    return None


def load(db: Database, run_id: int):
    con = db._conn
    final = con.execute("SELECT final_lines_json FROM analysis_runs WHERE id = ?", (run_id,)).fetchone()[0]
    plies = db.load_move_analyses(run_id)
    cm = con.execute("SELECT * FROM coach_moments WHERE run_id = ?", (run_id,)).fetchone()
    moments = CO.moments_from_json(cm["moments_json"]) if cm else []
    nulls = None
    if cm is not None and "null_json" in cm.keys() and cm["null_json"]:
        nulls = json.loads(cm["null_json"])
    return plies, json.loads(final) if final else [], moments, nulls


def label(fen: str, uci: str) -> str:
    try:
        return CO.move_label(fen, uci)
    except (ValueError, AssertionError):
        return uci


def line_san(fen: str, ucis) -> str:
    b = chess.Board(fen)
    out = []
    for u in ucis:
        try:
            mv = chess.Move.from_uci(u)
            if mv not in b.legal_moves:
                out.append(u + "?")
                break
            out.append(b.san(mv))
            b.push(mv)
        except ValueError:
            break
    return " ".join(out)


def render(tl: TL.Timeline, plies, lo: int = 0, hi: int = 10 ** 6) -> str:
    fens = {m.ply: m.fen_before for m in plies}
    out = []
    shown = {e.idea for e in tl.events if lo <= e.ply <= hi}
    for idea in tl.ideas:
        if idea.key not in shown:
            continue
        val = "mate" if idea.mate else f"{idea.value:g} pawns"
        out.append(f"IDEA {idea.key}  {idea.side}  themes={','.join(idea.themes) or '-'}  value={val}")
        out.append(f"  executing: {idea.executing['piece']} on {idea.executing['square']};  targets: "
                   + (", ".join(f"{t['piece']} {t['square']}" for t in idea.targets) or "-"))
        out.append(f"  line ({idea.source['source']}, ply {idea.source['ply']}, rank {idea.source['rank']}): "
                   f"{line_san(idea.fen, idea.line)}")
        out.append(f"  board: {idea.fen}")
        for e in tl.events:
            if e.idea != idea.key:
                continue
            mv = label(fens[e.ply], plies[e.ply].played_uci) if e.ply in fens and e.ply < len(plies) else "(end)"
            head = f"  - ply {e.ply} {e.kind} ({e.side}, {mv}) certainty={e.certainty}"
            if e.kind == "SET_UP":
                head += f" actor={e.actor}{' COMPLETES' if e.completes else ''}"
            out.append(head)
            for p in e.preconditions:
                out.append(f"      {p['type']}: {p['fact']}")
            for k, ev in enumerate(e.evidence):
                d = ev.to_dict()
                t = d.pop("type")
                if t == "ENGINE":
                    fen = fens.get(d["ply"]) if d.get("source") != "null" else CO.null_fen(fens[d["ply"]])
                    d["line"] = line_san(fen, d["line"]) if fen else " ".join(d["line"])
                if t == "GAME":
                    d["moves"] = [label(fens[p], u) for p, u in zip(d["plies"], d["moves"])]
                out.append(f"      [{k}] {t}: {json.dumps(d, ensure_ascii=False)}")
        out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("game")
    ap.add_argument("--ply", default="")
    ap.add_argument("--window", type=int, default=TL.SETUP_WINDOW)
    ap.add_argument("--stored", action="store_true")
    a = ap.parse_args()
    path = os.environ.get("ZUGZWANG_DB")
    if not path:
        sys.exit("set ZUGZWANG_DB to a copy of a backup")
    if Path(path).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    db = Database(Path(path), read_only=True)
    found = find_run(db, a.game)
    if found is None:
        sys.exit(f"no complete standard run for {a.game}")
    gid, run_id, colour, depth = found
    plies, final, moments, nulls = load(db, run_id)
    lo, hi = 0, 10 ** 6
    if a.ply:
        x, _, y = a.ply.partition("-")
        lo, hi = int(x), int(y or x)
    if a.stored:
        stored = db.timeline_for_run(run_id)
        if stored is None:
            sys.exit("no stored record for this run")
        tl = TL.timeline_from_json(run_id, *stored)
    else:
        tl = TL.compute_run(plies, final, run=run_id, depth=depth, moments=moments, null_results=nulls,
                            window=a.window)
    print(f"game {a.game} (games.id {gid}), run {run_id}, depth {depth}, user {colour}; "
          f"TIMELINE_VERSION {TL.TIMELINE_VERSION}; {len(tl.ideas)} ideas, {len(tl.events)} events"
          + (f"; plies {lo}-{hi}" if a.ply else ""))
    print(render(tl, plies, lo, hi))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
