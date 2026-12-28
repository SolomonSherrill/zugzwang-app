"""EXPLAIN-MAP B1: what a release build says on every move of a game, by family (EXPLANATIONS.md "EXPLAIN-MAP", E2-E8). No engine.

    python tools/xmap/say.py [--limit N] [--workers 5]      # .work/xmap/said.jsonl, review/scratch/xmap/b_say.out

His games from the shared copy (read only), WHY-0's Lichess sample from its analysed file. One JSON row a move. "Why it works now" is
left as the item and the sentence it would say if its searches pass (E5); tools/xmap/whynow.py decides it.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

MATE_NEAR = 3          # E8 (iii)
SWING = 2.0            # E8 (ii)
HORIZONS = (2, 4, 6)
_DB = None


def _init():
    global _DB
    C.as_packaged()
    from zugzwang.core.database import Database
    _DB = Database(C.COPY, read_only=True)


# ── the packaged build's card, as rpc_explain_move and MoveCard.svelte make it ──────────────────────────────────────────


def explain(by_ply: dict, rows: dict, ply: int, voice: str | None, record, final_lines, depth: int) -> dict:
    """rpc_explain_move's parts that MoveCard shows (E2)."""
    from zugzwang.core.brilliant_backfill import only_move_sentence
    from zugzwang.core.card import build_card
    from zugzwang.core.compose import explain_ply_full
    from zugzwang.core.explain_ideas import parry_silenced
    from zugzwang.core.move_effects.line import game_line
    full = explain_ply_full(rows, ply, voice, final_lines=final_lines)
    from zugzwang.core import explain_brilliant
    card = build_card(rows, ply, voice, full, depth=depth, final_lines=final_lines, extra=only_move_sentence(by_ply[ply]), record=record,
                      brilliant=explain_brilliant.of(by_ply, ply, final_lines, voice))
    try:
        eff = game_line(by_ply, ply, final_lines, card, voice, silenced=bool(full.notes.get("silenced"))
                        or (card is None and parry_silenced(rows, ply, record, final_lines)))
    except Exception:  # noqa: BLE001  (as the sidecar: the answer goes without it)
        eff = None
    return {"card": card, "effects": eff, "descriptions": [[k, str(t)] for k, t in full.descriptions], "full": full}


def rule_of(rows, ply, voice, final_lines, sentence):
    from zugzwang.core.compose import run_plies
    from zugzwang.core.explain_text import next_ply_contradicts, rendered_pairs_stored_ply
    run = run_plies(rows, ply, final_lines)
    f = next((f for f, s in rendered_pairs_stored_ply(rows[ply], voice, run=run) if s == sentence), None)
    return (None, None) if f is None else (getattr(f.kind, "value", f.kind), next_ply_contradicts(f, run))


def reply_in(line: dict | None, played: str) -> str | None:
    """E11: the opponent's first reply in a shown line that starts with the played move."""
    if not line or not line.get("ucis"):
        return None
    u = line["ucis"]
    if line["root"] == "after":
        return u[0]
    return u[1] if u[0] == played and len(u) > 1 else None


# ── "why it works now" without its searches (E5) ────────────────────────────────────────────────────────────────────────


def why_now(by_ply: dict, ply: int, final_lines, side: str) -> dict | None:
    """The app's item, and the sentence it says if their move made it work; {"decided": True} where no search is needed."""
    import chess

    from zugzwang import config
    from zugzwang.core.why_now import item as IT
    from zugzwang.core.why_now import run as RUN
    from zugzwang.core.why_now import verdict as V
    it = IT.read_item(by_ply, ply, final_lines, side, config.WHY_NOW_SETS)
    if it is None:
        return None
    pb = V.null_board(it["prev_fen"])
    if pb is None:
        return {"said": None, "decided": True, "why": "untestable"}
    # judged with the test's answer given as "illegal" (MADE): everything after the verdict is the app's own code
    real = V.test
    V.test = lambda *a, **k: {"verdict": "illegal", "now": {"best": {}, "m": {"mate": None}}}
    try:
        out = RUN.judge(it, None)
    finally:
        V.test = real
    if not out.get("sentence"):
        return {"said": None, "decided": True, "why": out.get("silent") or out.get("verdict")}
    legal = chess.Move.from_uci(it["uci"]) in pb.legal_moves
    return {"said": out["sentence"], "decided": not legal, "kind": it["kind"], "item": it if legal else None, "line": it["line"]}


# ── the strata ──────────────────────────────────────────────────────────────────────────────────────────────────────────


def loss(m) -> float | None:
    from zugzwang.core.classification import win_prob
    if (m.score_before_cp is None and m.score_before_mate is None) or (m.score_after_cp is None and m.score_after_mate is None):
        return None
    return max(0.0, win_prob(m.score_before_cp, m.score_before_mate) - win_prob(m.score_after_cp, m.score_after_mate))


def tactical(fen: str, want: bool, pv: list[str], played_line: list[str], mates: list[int | None]) -> list[str]:
    """E8: why the move is tactical ([] = quiet)."""
    from zugzwang.core import coach as CO
    from zugzwang.core.explain_text import _walk
    from zugzwang.core.pv_reading import read_line
    why = []
    for name, line, first in (("best", pv, 0), ("played", played_line, 1)):
        if not line:
            continue
        if CO.proven(read_line(fen, line, want, first)):
            why.append(f"{name}: a proven win")
        w = _walk(fen, line, want)
        if any(abs(w.settled[h] - w.raw[0]) >= SWING for h in HORIZONS if h <= w.length):
            why.append(f"{name}: material")
    if any(x is not None and abs(x) <= MATE_NEAR for x in mates):
        why.append("mate")
    return why


# ── one game ────────────────────────────────────────────────────────────────────────────────────────────────────────────


def cost_text(by_ply, ply, final_lines, side, card, stored) -> dict | None:
    """E4: the cost texts a dev build adds: at once (the website too), from COST-4's stored reads, or "not known"."""
    from zugzwang.core.cost import item as IT
    it = IT.read_item(by_ply, ply, final_lines, side, card["sentence"] if card else None)
    if it is None:
        return None
    how = "at once"
    if IT.pending(it):
        how = "stored reads"
        for role, lj in it["lines"].items():
            old = ((stored or {}).get("lines") or {}).get(role)
            if old and old.get("ucis") == lj["ucis"] and old.get("root") == lj["root"]:
                lj.update(sc=old.get("sc"), sc_how=old.get("sc_how"), stable=old.get("stable"))
        if IT.pending(it):
            return {"how": "not known"}
    t = IT.say(it)
    return {"how": how, "sentence": t["sentence"], "line": t["line"]} if t["sentence"] or t["line"] else None


def plan_text(rows, ply, depth, final_lines, record) -> str | None:
    if record is None or ply + 1 not in rows:
        return None
    from zugzwang.positional.plans import plan_panel
    p = plan_panel(rows, ply + 1, depth=depth, final_lines=final_lines, record=record)
    return p.get("sentence") or p.get("text") or "said" if p else None


def one(base: dict, plies: list, final_lines: list, records: dict, depth: int, side_of, stored_cost: dict) -> list[dict]:
    """Every move of one game. *side_of*(colour) = the user's side the move is read for; *records*: that side -> the event record."""
    import chess

    from zugzwang.core.explain import stored_ply_row
    from zugzwang.core.move_effects.line import stored_after
    from zugzwang.core.review_extras import phase_of_plies
    from zugzwang.positional.plans import reply_contradicted
    by_ply = {m.ply: m for m in plies}
    rows = {p: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": m.hard_only_move} for p, m in by_ply.items()}
    phases = dict(zip(sorted(by_ply), phase_of_plies([by_ply[p].fen_before for p in sorted(by_ply)])))
    out = []
    for ply in sorted(by_ply):
        m = by_ply[ply]
        b = chess.Board(m.fen_before)
        colour = "white" if b.turn else "black"
        side = side_of(colour)
        rec = records.get(side)
        ex = explain(by_ply, rows, ply, side, rec, final_lines, depth)
        card = ex["card"]
        fams, texts, rule, contra = [], [], None, "not checkable"
        if card:
            src = card["source"]
            fams.append(src)
            texts.append(card["sentence"])
            if card.get("grey"):
                texts.append(card["grey"])
            if src == "rules":
                rule, c = rule_of(rows, ply, side, final_lines, card["sentence"])
                contra = c or "holds"
            else:
                rep = reply_in(card.get("line"), m.played_uci)
                if rep:
                    contra = reply_contradicted(rows, ply, rep, final_lines) or "holds"
        shown = {"card": fams[0] if fams else None, "card_text": texts[0] if texts else None, "grey": card.get("grey") if card else None,
                 "effects": ex["effects"], "compared": ex["descriptions"] if not card else []}
        after = stored_after(by_ply, ply, final_lines)
        pv = (m.pv_uci or "").split()
        wn = why_now(by_ply, ply, final_lines, side)
        L = loss(m)
        out.append({**base, "ply": ply, "half": C.half(base["key"]), "label": m.classification, "book": bool(m.is_book), "phase": phases[ply],
                    "colour": colour, "whose": base["whose"](colour), "loss": None if L is None else round(L, 6),
                    "tac": tactical(m.fen_before, b.turn, pv, [m.played_uci, *after] if after else [], [m.score_before_mate, m.score_after_mate]),
                    **shown, "rule": rule, "adjacent": contra if card else None, "why_now": wn,
                    "cost": cost_text(by_ply, ply, final_lines, side, card, stored_cost.get(str(ply))),
                    "plan": plan_text(rows, ply, depth, final_lines, rec),
                    "fen": m.fen_before, "played": m.played_uci, "best": m.best_uci, "pv": pv[:10], "after": after[:10],
                    "sb": [m.score_before_cp, m.score_before_mate], "sa": [m.score_after_cp, m.score_after_mate],
                    **({"band": C.band(base["ratings"][colour])} if base.get("ratings") else {})})
        out[-1].pop("ratings", None)
    return out


def his(job) -> dict:
    row, stored = job
    try:
        return _his(row, stored)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        return {"key": row[2], "error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-1500:]}


def _his(row, stored) -> dict:
    import chess.pgn

    from zugzwang.core.timeline import timeline_from_json
    run_id, gid, key, colour, mine, speed, pgn, version = row
    if colour not in ("white", "black"):
        return {"key": key, "drop": "no side"}
    if not mine:
        return {"key": key, "drop": "marked not his"}
    pg = chess.pgn.read_game(io.StringIO(pgn or ""))
    if pg is None:
        return {"key": key, "drop": "no PGN"}
    if pg.headers.get("SetUp") == "1" or pg.headers.get("Variant", "Standard") not in ("Standard", "Chess"):
        return {"key": key, "drop": "not a standard start"}
    plies = _DB.load_move_analyses(run_id)
    if [n.move.uci() for n in pg.mainline()] != [m.played_uci for m in plies]:
        return {"key": key, "drop": "the run is not the PGN's moves"}
    run = _DB.load_review_run(gid, run_id)
    got = _DB.timeline_for_run(run_id)
    rec = timeline_from_json(run_id, *got) if got is not None else None
    base = {"corpus": "his", "key": key, "tc": speed or C.speed_of(pg.headers.get("TimeControl")), "version": version, "side": colour,
            "record": rec is not None, "whose": lambda c: "his" if c == colour else "opponent"}
    out = one(base, plies, run.final_lines or [], {colour: rec}, run.depth, lambda c: colour, stored)
    return {"key": key, "rows": out}


def lichess(line: str) -> dict:
    try:
        return _lichess(line)
    except Exception as e:  # noqa: BLE001
        import traceback
        return {"key": "?", "error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-1500:]}


def _lichess(line: str) -> dict:
    from zugzwang.core import coach as CO
    from zugzwang.core import timeline as TL
    from zugzwang.core.database import MoveAnalysis
    d = json.loads(line)
    if "error" in d:
        return {"key": d["id"], "drop": "analysis error"}
    names = set(MoveAnalysis.__dataclass_fields__)
    plies = [MoveAnalysis(**{k: v for k, v in p.items() if k in names}) for p in d["plies"]]
    recs = {}
    for colour in ("white", "black"):
        nul = d["coach"][colour]["null"]
        recs[colour] = TL.compute_run(plies, d["final_lines"], run=0, depth=d["depth"],
                                      moments=CO.moments_from_json(d["coach"][colour]["moments"]),
                                      null_results=json.loads(nul) if isinstance(nul, str) else nul)
    base = {"corpus": "lichess", "key": d["id"], "tc": C.speed_of(d["tc"]), "version": "why0", "side": None, "record": True,
            "ratings": {"white": d["we"], "black": d["be"]}, "whose": lambda c: "mover"}
    return {"key": d["id"], "rows": one(base, plies, d["final_lines"], recs, d["depth"], lambda c: c, {})}


def his_runs() -> list[tuple]:
    """E1: per game the latest complete standard run (POINTS-0's N2)."""
    from zugzwang.core.database import standard_run_sql
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro&immutable=1", uri=True)
    rows = con.execute(f"""SELECT r.id, g.id, CASE WHEN g.source = 'friends' THEN 'friends:' || g.external_id
              ELSE COALESCE(g.external_id, 'local-' || g.id) END, g.player_color, g.mine, g.speed, g.pgn, r.classifier_version
        FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')}) ORDER BY r.id""").fetchall()
    con.close()
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=5)
    a = ap.parse_args()
    C.DATA.mkdir(parents=True, exist_ok=True)
    switches = C.as_packaged()
    t0 = time.time()
    runs = his_runs()
    li = C.LICHESS.read_text().splitlines()
    if a.limit:
        runs, li = runs[:: max(1, len(runs) // a.limit)][:a.limit], li[: max(1, a.limit // 10)]
    stored: dict = {}
    for it in C.rows(C.STORED_COST):
        stored.setdefault(it["key"], {})[str(it["ply"])] = {"lines": {k: {f: v.get(f) for f in ("root", "ucis", "sc", "sc_how", "stable")}
                                                                      for k, v in it["lines"].items()}}
    n, errs = Counter(), []
    path = C.SAID.with_suffix(".limit.jsonl") if a.limit else C.SAID
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex, open(path, "w") as f:
        for corpus, it in (("his", ex.map(his, ((r, stored.get(r[2], {})) for r in runs), chunksize=4)), ("lichess", ex.map(lichess, li, chunksize=2))):
            for g in it:
                if "error" in g:
                    n[f"{corpus}: error"] += 1
                    errs.append(f"{g['key']}: {g['error']}\n{g['tb']}")
                elif "drop" in g:
                    n[f"{corpus}: left out, {g['drop']}"] += 1
                else:
                    n[f"{corpus}: games"] += 1
                    n[f"{corpus}: moves"] += len(g["rows"])
                    if not g["rows"] or not g["rows"][0]["record"]:
                        n[f"{corpus}: games with no stored event record"] += 1
                    for r in g["rows"]:
                        f.write(json.dumps(r) + "\n")
    import subprocess
    head = subprocess.run(["git", "-C", str(C.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    lines = [f"== EXPLAIN-MAP B1: what a packaged build says, before why-now's searches ({time.strftime('%Y-%m-%d %H:%M')}, commit {head[:12]})",
             f"copy: {json.loads(C.COPY_JSON.read_text())['sha256']}", "switches, read as a packaged build reads them: " + json.dumps(switches),
             *[f"  {k}: {v}" for k, v in sorted(n.items())], f"wall {time.time() - t0:.0f} s, {a.workers} processes, load {C.load_avg()}; no engine", *errs[:10]]
    print("\n".join(lines))
    if not a.limit:
        C.SCRATCH.mkdir(parents=True, exist_ok=True)
        (C.SCRATCH / "b_say.out").write_text("\n".join(lines) + "\n")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
