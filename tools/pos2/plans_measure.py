"""POS-2 C: the engine's plans measured on the copy, with POS_PLANS on there only (POSITIONAL.md "POS-2", C). No engine.

    python tools/pos2/plans_measure.py <copy.db> <out prefix> [--games N] [--seed S]
    python tools/pos2/plans_measure.py --cards <copy.db> <out.jsonl> --games N    # the corpus dump (switch as the code has it)

Every Chess.com game's newest complete standard run (or N of them, seeded), every ply built as rpc_explain_move builds it
(stored rows, compose.explain_ply_full, card.build_card with the brilliant's only-move sentence): with card.POS_PLANS set on
in this process only. Prints the cards, the cards with a plan line by feature, plans per game, the plan candidates on card
plies that the gates silenced, by reason, and the contradictions on the shown plan lines re-checked independently of
plans.py (must be 0). Writes <prefix>.plans.tsv (key, ply, rule, target, the line, depth, the sentence, the card's sentence).
--cards writes every card as JSON, one line a ply (key, ply, card), with the code's own switch, for the corpus comparison
against main (the two files compared with cmp and sha1; review/scratch/pos2/plans_corpus_off.out).
"""
from __future__ import annotations

import json
import os
import random
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def runs(path: str, n: int | None, seed: int):
    if Path(path).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    os.environ["ZUGZWANG_DB"] = str(Path(path).resolve())
    from zugzwang.core.database import Database, standard_run_sql
    db = Database(Path(path))
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rs = con.execute(f"""SELECT g.id, g.external_id, g.player_color, r.id FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE g.source = 'chesscom' AND g.external_id IS NOT NULL AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')}) ORDER BY g.external_id""").fetchall()
    if n is not None:
        rs = random.Random(seed).sample(rs, min(n, len(rs)))
        rs.sort(key=lambda r: str(r[1]))
    for gid, ext, colour, run_id in rs:
        yield db, gid, str(ext), colour, run_id


def cards_of(db, gid, colour, run_id):
    """(ply, row, card) for every ply, as rpc_explain_move builds them (with the run's event record, computed here from the
    stored rows and coach moments: EXPLAIN-2 E's card shows no plan line without one)."""
    from zugzwang.core.brilliant_backfill import only_move_sentence
    from zugzwang.core.card import build_card
    from zugzwang.core.compose import explain_ply_full
    from zugzwang.core.explain import stored_ply_row
    from zugzwang.core.explain_text import UNKNOWN_SIDE
    run = db.load_review_run(gid, run_id)
    by_ply = {ma.ply: ma for ma in db.load_move_analyses(run.id)}
    rows = {p: {**stored_ply_row(ma), "pv_uci": ma.pv_uci, "lines": ma.lines, "hard_only_move": ma.hard_only_move}
            for p, ma in by_ply.items()}
    side = colour or UNKNOWN_SIDE
    # EXPLAIN-2 E: the card shows a plan line only with the run's event record (rpc_explain_move passes the stored one);
    # here it is computed from the run's stored rows and coach moments, as the app's refill computes it
    record = None
    inp = db.timeline_inputs(run.id)
    if inp is not None:
        import json as _json
        from zugzwang.core import coach as CO
        from zugzwang.core import timeline as TL
        depth_, final_json, moments_json, null_json, *_ = inp
        record = TL.compute_run(list(by_ply[p] for p in sorted(by_ply)), _json.loads(final_json) if final_json else [],
                                run=run.id, depth=depth_ or 0, moments=CO.moments_from_json(moments_json),
                                null_results=_json.loads(null_json) if null_json else None)
    for ply, ma in sorted(by_ply.items()):
        full = explain_ply_full(rows, ply, side, final_lines=run.final_lines)
        card = build_card(rows, ply, side, full, depth=run.depth, final_lines=run.final_lines,
                          extra=only_move_sentence(ma), record=record)
        yield ply, rows, card, run


def recheck(rows, ply, plan, final_lines) -> bool:
    """True when ply N+1's stored analysis contradicts the shown plan's reply (written apart from plans.py)."""
    import chess
    from zugzwang.core.classification import WPL_GOOD, win_prob
    row = rows[ply]
    pv = (row.get("pv_uci") or "").split()
    if not (pv and pv[0] == row["played_uci"] and plan["at"] >= 2):
        return False
    reply = pv[1]
    nxt = rows.get(ply + 1)
    lines = (nxt.get("lines") if nxt is not None else final_lines) or []
    lines = [ln for ln in lines if ln.get("uci")]
    if nxt is not None and nxt["played_uci"] == reply:
        return nxt["classification"] in ("inaccuracy", "mistake", "miss", "blunder")
    if nxt is not None and nxt.get("best_uci") == reply:
        return False
    if not lines:
        return nxt is not None          # a stored next ply with no lines cannot clear a reply; the last ply stands
    first = lines[0]["uci"]
    first = first[0] if isinstance(first, list) else first.split()[0]
    if first == reply:
        return False
    for ln in lines:
        u = ln["uci"]
        u0 = u[0] if isinstance(u, list) else u.split()[0]
        if u0 == reply:
            return win_prob(lines[0].get("cp"), lines[0].get("mate")) - win_prob(ln.get("cp"), ln.get("mate")) > WPL_GOOD
    return True


def main() -> int:
    args = sys.argv[1:]
    opts = {"--games": None, "--seed": "20261130"}
    for f in list(opts):
        if f in args:
            i = args.index(f)
            opts[f] = args[i + 1]
            del args[i:i + 2]
    n = int(opts["--games"]) if opts["--games"] else None
    seed = int(opts["--seed"])
    if args[0] == "--cards":
        _, path, out = args
        t0 = time.time()
        k = 0
        with open(out, "w") as fo:
            for db, gid, key, colour, run_id in runs(path, n, seed):
                for ply, _rows, card, _run in cards_of(db, gid, colour, run_id):
                    fo.write(json.dumps({"key": key, "ply": ply, "card": card}, sort_keys=True) + "\n")
                    k += 1
        print(f"{k:,} plies' cards -> {out} ({time.time() - t0:.0f} s)")
        return 0
    path, prefix = args
    from zugzwang.core import card as CARD
    from zugzwang.positional import plans as PL
    CARD.POS_PLANS = True               # on in this process only, on the copy
    t0 = time.time()
    games = cards = with_plan = contradictions = 0
    by_feature = Counter()
    per_game = Counter()
    silenced = Counter()
    rows_out = []
    for db, gid, key, colour, run_id in runs(path, n, seed):
        games += 1
        k = 0
        for ply, rows, card, run in cards_of(db, gid, colour, run_id):
            if card is None:
                continue
            cards += 1
            plan = card.get("plan")
            if plan is None:
                cand, why = PL.plan_candidate(rows, ply, depth=run.depth, final_lines=run.final_lines)
                if why and why not in ("no plan in the line", "no stored line"):
                    silenced[why] += 1
                continue
            with_plan += 1
            k += 1
            by_feature[plan["feature"]] += 1
            if recheck(rows, ply, plan, run.final_lines):
                contradictions += 1
            rows_out.append((key, ply, plan["rule"], plan["target"], plan["line"], plan["depth"], plan["text"],
                             card["sentence"], rows[ply]["fen_before"], rows[ply]["played_uci"], card["source"]))
        per_game[k] += 1
    print(f"games {games:,}; cards {cards:,}; cards with a plan line {with_plan:,} ({with_plan / max(1, cards):.3f} of cards)")
    print("  by feature: " + ", ".join(f"{f} {c:,}" for f, c in by_feature.most_common()))
    print(f"  plans per game: mean {with_plan / max(1, games):.2f}; games with 0: {per_game[0]:,}, 1: {per_game[1]:,}, "
          f"2: {per_game[2]:,}, 3+: {sum(c for k2, c in per_game.items() if k2 >= 3):,}")
    print("  candidates on card plies silenced by the gates: " + (", ".join(
        f"{w} {c:,}" for w, c in silenced.most_common()) or "none"))
    print(f"  contradictions on the shown plan lines (ply N+1 re-checked apart from plans.py): {contradictions}")
    print(f"  ({time.time() - t0:.0f} s)")
    with open(prefix + ".plans.tsv", "w") as f:
        f.write("key\tply\trule\ttarget\tline\tdepth\tplan\tcard_sentence\tfen\tplayed\tsource\n")
        for r in rows_out:
            f.write("\t".join(str(x) for x in r) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
