"""POS-1 D: L5, three keyed examples per feature that reached L4 (POSITIONAL.md "L5"). No engine.

    python tools/pos1/l5_examples.py <copy.db> <l4_stored_B.set.txt.gz> <out.md> [features] [--per 10]

For each feature (default: those that pass L1-L4: passed, weak_square, rook_on_seventh, king_attackers), <per> seeded items
(10 by default; seed 20261130, one per game; the first three are the report's examples) from QUIET positions (no TIMELINE-1
AVAILABLE event of either side within the K = 10 plies), where the stored line (half B) goes after the feature's target: the board evidence
(the feature on the board), the engine evidence (run depth, line rank 1, the score, the line in SAN up to the move that
goes after the target), and one sentence worded as what the line does. Keyed by platform game id + ply.
"""
from __future__ import annotations

import gzip
import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core.database import standard_run_sql  # noqa: E402
from zugzwang.positional import exploit as X  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402

K = 10
SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}


def san_upto(b: chess.Board, line: list[str], stop: int) -> str:
    bb = b.copy(stack=False)
    out = []
    for i, u in enumerate(line[:stop + 1]):
        m = chess.Move.from_uci(u)
        n = bb.fullmove_number
        if bb.turn == chess.WHITE:
            out.append(f"{n}.{bb.san(m)}")
        else:
            out.append((f"{n}..." if i == 0 else "") + bb.san(m))
        bb.push(m)
    return " ".join(out)


def first_hit(rule: str, b: chess.Board, line: list[str], ben: bool, sq: int) -> int:
    for k in range(1, min(K, len(line)) + 1):
        if X.hit(rule, b, line, ben, sq, k):
            return k - 1
    return -1


def sentence(rule: str, b: chess.Board, ben: bool, sq: int, line: list[str], at: int) -> tuple[str, str]:
    opp = not ben
    bb = b.copy(stack=False)
    for u in line[:at]:
        bb.push(chess.Move.from_uci(u))
    m = chess.Move.from_uci(line[at])
    piece = chess.piece_name(bb.piece_type_at(m.from_square))
    san = bb.san(m)
    if rule == "weak_square":
        att = [chess.square_name(a) for a in b.attackers(ben, sq)]
        board = (f"{chess.square_name(sq)} is a weak square of {SIDE[opp]}'s: no {SIDE[opp]} pawn can ever cover it, and "
                 f"{SIDE[ben]} attacks it ({', '.join(att)}).")
        text = f"The engine's line puts {SIDE[ben]}'s {piece} on the weak square {chess.square_name(sq)} ({san})."
    elif rule in ("passed", "protected_passed"):
        board = f"{SIDE[ben]}'s pawn on {chess.square_name(sq)} is passed: no {SIDE[opp]} pawn stands ahead of it on its file or the files beside it."
        text = f"The engine's line pushes the passed {chess.FILE_NAMES[chess.square_file(sq)]}-pawn ({san})."
    elif rule == "rook_on_seventh":
        what = "gives check" if bb.gives_check(m) else f"takes the {chess.piece_name(bb.piece_type_at(m.to_square))} on {chess.square_name(m.to_square)}"
        board = f"{SIDE[ben]}'s rook on {chess.square_name(sq)} stands on the seventh rank (the {SIDE[opp]} king or pawns on its back two ranks)."
        text = f"The engine's line uses the rook on the seventh: it {what} ({san})."
    else:
        atk = Fe.king_attackers(b, opp)
        names = ", ".join(f"{chess.piece_name(b.piece_type_at(a))} on {chess.square_name(a)}" for a in atk)
        board = (f"{len(atk)} of {SIDE[ben]}'s pieces ({names}) attack the zone of {SIDE[opp]}'s king on "
                 f"{chess.square_name(sq)} (the squares next to the king and the three squares two ranks in front of it).")
        if bb.gives_check(m):
            what = "gives check"
        elif chess.BB_SQUARES[m.to_square] & chess.BB_KING_ATTACKS[bb.king(opp)]:
            what = f"takes on {chess.square_name(m.to_square)}, next to the king"
        else:
            what = f"takes on {chess.square_name(m.to_square)}, two ranks in front of the king"
        text = f"The engine's line goes at the king: {san} {what}."
    return board, text


def main() -> int:
    args = sys.argv[1:]
    per = 10
    if "--per" in args:
        i = args.index("--per")
        per = int(args[i + 1])
        del args[i:i + 2]
    db, setp, out = args[:3]
    rules = args[3].split(",") if len(args) > 3 else ["passed", "weak_square", "rook_on_seventh", "king_attackers"]
    if Path(db).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    rng = random.Random(20261130)
    cand = {r: [] for r in rules}
    with gzip.open(setp, "rt") as f:
        f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            key, ply, rule, kind, target, h, off = p[0], p[1], p[2], p[3], p[4], p[5], int(p[-1])
            if rule in cand and kind == "t" and h == "1" and not 0 <= off < K:
                cand[rule].append((key, int(ply), target))
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    lines = ["# POS-1 L5 — the examples (2026-11-30)", "",
             f"{per} seeded examples (seed 20261130, half B, quiet positions: no TIMELINE-1 idea within the 10 plies; one per "
             "game) for each feature that passed L1-L4 on the stored lines; the first three of each are the report's. Each rests on BOARD evidence (the feature on the board before the move) and ENGINE evidence (the "
             "stored depth-14 best line of the side that benefits, line rank 1, with its score); the sentence says only what "
             "the line does. Keys: Chess.com game id + ply (ply 0 = White's first move; the position before that ply).", ""]
    rows = []
    for rule in rules:
        pool = sorted(set(cand[rule]))
        rng.shuffle(pool)
        seen = set()
        got = 0
        for key, ply, target in pool:
            if got >= per:
                break
            if key in seen:
                continue
            r = con.execute(f"""SELECT r.id, r.depth, m.fen_before, m.pv_uci, m.score_before_cp, m.score_before_mate
                FROM games g JOIN analysis_runs r ON r.game_id = g.id JOIN move_analyses m ON m.run_id = r.id
                WHERE g.source = 'chesscom' AND g.external_id = ? AND m.ply = ? AND r.completed_at IS NOT NULL
                  AND {standard_run_sql('r')} ORDER BY r.id DESC LIMIT 1""", (key, ply)).fetchone()
            if not r:
                continue
            _run, depth, fen, pv, cp, mate = r
            b = chess.Board(fen)
            ben = b.turn
            sq = chess.parse_square(target)
            ln = pv.split()
            at = first_hit(rule, b, ln, ben, sq)
            if at < 0:
                continue
            board, text = sentence(rule, b, ben, sq, ln, at)
            score = f"mate {mate}" if mate is not None else f"{cp:+d} cp"
            seen.add(key)
            got += 1
            rows.append((rule, key, ply, fen, board, depth, score, san_upto(b, ln, at), text))
    for i, (rule, key, ply, fen, board, depth, score, san, text) in enumerate(rows, 1):
        lines += [f"## E{i} — {rule}: {key} ply {ply} ([game](https://www.chess.com/game/live/{key}))", "",
                  f"- BOARD: `{fen}` — {board}",
                  f"- ENGINE: stored best line, depth {depth}, rank 1, score {score} for the side to move: {san}",
                  f"- Sentence: **{text}**", ""]
    open(out, "w").write("\n".join(lines))
    with open(out.replace(".md", ".tsv"), "w") as ft:
        ft.write("item\tfeature\tkey\tply\tfen\tboard\tengine\tsentence\n")
        for i, (rule, key, ply, fen, board, depth, score, san, text) in enumerate(rows, 1):
            ft.write(f"E{i}\t{rule}\t{key}\t{ply}\t{fen}\t{board}\tdepth {depth}, rank 1, {score}: {san}\t{text}\n")
    print(f"{len(rows)} examples -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
