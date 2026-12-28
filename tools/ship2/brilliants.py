"""SHIP-2 F: the text of every brilliant by the rules M and X in his library as version 16 labels it (BRIL-6's relabelled copy) and on BRIL-6's 36
fresh Lichess moves. No engine: the depth-22 answers are the stored ones.

    python tools/ship2/brilliants.py      -> review/scratch/ship2/brilliants.out, .work/xp/SHIP-2/brilliants.jsonl"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools" / "bril6"), str(ROOT)]
import kit  # noqa: E402  (first: it puts tools/bril5 on the path)
from kit import B5, D5, L, WORK  # noqa: E402

import chess  # noqa: E402

from tools.xmap import say  # noqa: E402
from zugzwang.core import card as CARD  # noqa: E402
from zugzwang.core import explain_brilliant as EB  # noqa: E402
from zugzwang.core.database import MoveAnalysis  # noqa: E402
from zugzwang.core.explain import stored_ply_row  # noqa: E402
from zugzwang.core.relabel import _to_ma, columns  # noqa: E402

OUT = ROOT / "review" / "scratch" / "ship2" / "brilliants.out"
RAW = B5.XP / "SHIP-2" / "brilliants.jsonl"


def card_of(by, ply, final, depth, voice):
    rows = {p: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": m.hard_only_move} for p, m in by.items()}
    return say.explain(by, rows, ply, voice, None, final, depth or 14)


def his():
    con = B5.connect(WORK / "relabel.db")
    cols = columns(con)
    q = ("SELECT r.id, g.id, g.external_id, g.source, g.pgn, g.player_color, r.final_lines_json, r.depth FROM analysis_runs r JOIN games g ON g.id = r.game_id "
         "WHERE r.completed_at IS NOT NULL ORDER BY r.completed_at DESC, r.id DESC")
    seen = set()
    for rid, gid, ext, src, pgn, colour, final, depth in con.execute(q).fetchall():
        if gid in seen:
            continue
        seen.add(gid)
        if not con.execute("SELECT 1 FROM move_analyses WHERE run_id=? AND classification='brilliant' LIMIT 1", (rid,)).fetchone():
            continue
        plies = [_to_ma(r) for r in con.execute(f"SELECT {cols} FROM move_analyses WHERE run_id=? ORDER BY ply", (rid,))]
        final = json.loads(final) if final else []
        ratings = L.game_ratings(src, pgn)
        for i, m in enumerate(plies):
            if m.classification != "brilliant":
                continue
            white = " w " in m.fen_before
            after = L.after_score(plies, i, final)[:2]
            path = L.brilliant_path(m, after, rating=ratings[0 if white else 1] if ratings else None, verify=L.stored_verify,
                                    declined=lambda ma, _c: L.stored_declined(ma), deep=lambda f, m=m: L.stored_search(m, f))
            line = L.nearly_best_line(m) or []
            if path == "eval" and L.failure_shape(chess.Board(m.fen_before), chess.Move.from_uci(m.played_uci)) == "exchange":
                path = "exchange"
            yield str(ext) if ext else f"local-{gid}", m.ply, path, {p.ply: p for p in plies}, final, depth, colour, \
                "his" if colour and (colour == "white") == white else "opponent"


def fresh():
    for r in map(json.loads, (WORK / "fresh" / "found.jsonl").read_text().splitlines()):
        if r.get("path") != "threat":
            continue
        b = chess.Board(r["fen"])
        a = b.copy()
        a.push_uci(r["uci"])
        deep = {}
        for h in r["hanging"]:
            if h["score"] is not None:
                t = a.copy()
                t.push_uci(h["capture"])
                deep[t.fen()] = [h["score"][0], h["score"][1], 22]
        ma = MoveAnalysis(ply=r["ply"], fen_before=r["fen"], played_uci=r["uci"], best_uci=r["best"], pv_uci=r["uci"], score_before_cp=r["cp"],
                          score_before_mate=r["mate"], score_after_cp=r["cp"], score_after_mate=r["mate"], second_best_uci=None, second_best_cp=None,
                          second_best_mate=None, classification="brilliant", is_book=False, deep_json=json.dumps(deep))
        yield f"lichess:{r['id']}", r["ply"], "threat", {r["ply"]: ma}, [], 14, "white" if b.turn else "black", "fresh"


def main() -> None:
    out, raw, n = [f"SHIP-2 F: every brilliant by M and X, {kit.now()}", ""], [], Counter()
    for key, ply, path, by, final, depth, voice, who in [*his(), *fresh()]:
        ma = by[ply]
        n[(who, path)] += 1
        EB.WHY = False
        was = card_of(by, ply, final, depth, voice)["card"] if who != "fresh" else None
        EB.WHY = True
        got = EB.of(by, ply, final, voice)
        card = card_of(by, ply, final, depth, voice)["card"] if who != "fresh" else None
        now = card["sentence"] if card else got.text if got and who == "fresh" else None
        before = was["sentence"] if was else None
        n[(who, path, "speaks" if now else "silent", "changed" if now != before else "same")] += 1
        if path in ("threat", "exchange") or now != before:
            out.append(f"{key} ply {ply} [{who}, {path}] {D5.san(ma.fen_before, ma.played_uci)}\n  {ma.fen_before}\n  was: {before}\n  now: {now}"
                       f"\n  line: {D5.line_san(ma.fen_before, (ma.pv_uci or '').split(), 8)}")
            raw.append(dict(key=key, ply=ply, who=who, path=path, fen=ma.fen_before, uci=ma.played_uci, was=before, now=now, voice=voice,
                            line=(ma.pv_uci or "").split(), reply=(by[ply + 1].pv_uci or "").split() if ply + 1 in by else [], deep=ma.deep_json,
                            verify=[ma.verify_cp, ma.verify_mate], cp=ma.score_before_cp, mate=ma.score_before_mate,
                            marks=card["marks"] if card else CARD._brilliant_card({"fen_before": ma.fen_before, "played_uci": ma.played_uci}, got, depth)["marks"] if now else None))
    head = [f"{k}: {v}" for k, v in sorted(n.items(), key=str)]
    OUT.write_text("\n".join([out[0], *head, *out[1:]]) + "\n")
    RAW.write_text("".join(json.dumps(r) + "\n" for r in raw))
    print("\n".join([*head, *out[1:]]))


if __name__ == "__main__":
    main()
