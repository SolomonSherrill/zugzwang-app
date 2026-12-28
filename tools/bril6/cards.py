"""BRIL-6 C6: the card the app shows on every move of his two reads that becomes brilliant (tests/fixtures/bril6_cases.json's brilliants): the game
is stored as reviewed in a temporary database, relabelled with the cached depth-22 answers stored, and asked for through the app's own
rpc_explain_move. No engine.

    python tools/bril6/cards.py      -> review/scratch/bril6/cards.out"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from kit import B5, C, D5, L, OLD, OUT, ROOT, cache, now, sample

import chess

from zugzwang.core.database import Database

sys.path.insert(0, str(ROOT / "sidecar"))
import main as sidecar  # noqa: E402


def names() -> list[tuple[str, str, int]]:
    out = []
    for ln in (OUT / "cases.out").read_text().splitlines():
        m = re.match(r"ok\s+(\S+)\s+(\S+) (\d+) .* -> brilliant, path", ln)
        if m:
            out.append((m[1], m[2], int(m[3])))
    return out


def main() -> None:
    deep, want, lines = cache(), names(), [now()]
    keys = {k for _n, k, _p in want}
    runs = {r.key: r for r in sample() if r.key in keys}
    pgns = {g["key"]: (g["pgn"], "lichess") for g in map(json.loads, (OLD / "lichess_samples.jsonl").read_text().splitlines())}
    con = sqlite3.connect(f"file:{B5.COPY}?mode=ro&immutable=1", uri=True)
    for k in keys - set(runs):
        runs[k] = next(D5.his(ext=k))
        pgns[k] = con.execute("SELECT pgn, source FROM games WHERE external_id=?", (k,)).fetchone()
    db = Database(Path(tempfile.mkdtemp()) / "cards.db")
    srv = object.__new__(sidecar.Server)
    srv._db, srv._openings = db, None
    for name, key, ply in want:
        run = runs[key]
        rows = [replace(m) for m in run.plies]
        i = next(j for j, m in enumerate(rows) if m.ply == ply)
        got: dict[str, list] = {}

        def ask(fen):
            r = deep.get(fen)
            return None if r is None else (r["cp"], r["mate"])

        def verify(m):
            if m.ply != ply or L.stored_verify(m) is not None:
                return L.stored_verify(m)
            r = ask(L._fen_after(m.fen_before, m.played_uci))
            if r is not None:
                rows[i].verify_cp, rows[i].verify_mate = L._neg(*r)
                rows[i].verify_depth = C.BRILLIANT_VERIFY_DEPTH
                return L._neg(*r)
            return None

        def search(m, fen):
            r = ask(fen) if m.ply == ply else None
            if r is not None:
                got[fen] = [*r, C.BRILLIANT_VERIFY_DEPTH]
            return r

        L.label_game(rows, run.final, ratings=run.ratings, verify=verify, search=search)
        rows[i].deep_json = json.dumps(got) if got else None
        rows = L.label_game(rows, run.final, ratings=run.ratings)
        assert rows[i].classification == "brilliant", (name, rows[i].classification)
        pgn, source = pgns[key]
        colour = run.colour or ("white" if " w " in rows[i].fen_before else "black")
        gid = db.save_game(played_at="2026-12-26T00:00:00", player_color=colour, skill_level=0, result="*", termination="normal",
                           move_count=len(rows), pgn=pgn, final_fen=chess.STARTING_FEN, source=source, external_id=name)
        rid = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=run.depth or 14)
        db.complete_analysis_run(rid, {}, plies=rows, final_lines=run.final)
        out = srv.rpc_explain_move(gid, ply)
        lines += ["", f"{name} {key} ply {ply}: {D5.san(rows[i].fen_before, rows[i].played_uci)} ({'his' if run.colour and (' w ' in rows[i].fen_before) == (run.colour == 'white') else 'the other side' if run.colour else 'Lichess'})",
                  f"  {rows[i].fen_before}", f"  stored line: {D5.line_san(rows[i].fen_before, (rows[i].pv_uci or '').split(), 12)} ({D5.show(rows[i].score_before_cp, rows[i].score_before_mate)})",
                  f"  after it: {D5.line_san(L._fen_after(rows[i].fen_before, rows[i].played_uci), L.refutation(rows, i, run.final), 10)}",
                  f"  card: {json.dumps(out['card'], ensure_ascii=False)}", f"  effects line: {out['effects_line']}",
                  f"  claims: {[c['text'] for c in out['claims']]}"]
    print("\n".join(lines))
    (OUT / "cards.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
