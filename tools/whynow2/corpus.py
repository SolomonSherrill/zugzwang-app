"""WHY-NOW-2 C (EXPLANATIONS.md "WHY-NOW-2", Y5): every sentence against the stored analysis (the explanation layer's rule). No engine.

    python tools/whynow2/corpus.py --d-fixes off                     # review/scratch/whynow2/c_corpus.out (C's, before D's fix)
    python tools/whynow2/corpus.py --out review/scratch/whynow2/d_corpus.out --title "D, the corpus check re-run with D's fix"

The sentences are the core's (`sentence.say`), replayed on each item's stored fresh searches (`test.py`'s items.jsonl). Each claim is
checked against the copy's stored rows (ply N-1, N, N+1 of the item's run), by code apart from the sentence's own:
  moves   their move is ply N-1's stored move; his is ply N's played move (G) or stored best move (C).
  mate    the stored score is a mate for him of the length said: G, ply N's score after his move, which counts the moves after it
          (n - 1; a mate in 1 leaves the board checkmated, with no score); C, ply N's score before the move (n).
  gain    the stored line, re-read from the rows (G: his move then ply N+1's stored line, the run's final lines on the game's last
          ply; C: ply N's stored line), read two ways. Y5's: `tactic.gain` on it reaches what the clause says, and his moves on it take a
          piece of the type named as won. And as the layer's AUDIT-1 reads a won-material claim (`explain_text._walk`, `_horizon_gains`: the settled balance, his view, at 2, 4 and 6
          half-moves and at the line's end, less the balance at its start): the claim stands where that gain reaches what the clause
          says at some horizon, or the line mates for him ("wins the X": X's value; a fork, pin, skewer or discovered attack: 2; a plain
          gain: its net; "takes … and hits …": 1).
  board   the change and the tactic's facts re-derived from the boards with python-chess alone: the guard, "unguarded" (no guard of
          theirs after their move), "unprotected", the line opened (the slider there, the square between, nothing else between), the same
          line held, the piece put, the targets attacked after his move, the pin, the skewer (the front piece attacked, the back one behind
          it), the discovered attack (a slider of his, not the moved piece, attacks the piece named through the square his move left) and
          check, the piece taken and the piece hit, the piece on the square "wins the X on s" names.
  pattern "on the back rank" and "smothered": the stored line ends in such a mate.
The gain's amount and pieces come from the sentence's words (`claim_gain`), not from the core's record.
Counts per claim kind: said, contradicted; each contradicted item by platform game id and ply.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402

from tools.whynow2 import common as C  # noqa: E402
from zugzwang.core.why_now.run import MADE as RUN_MADE  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NAMES = {"pawn": chess.PAWN, "knight": chess.KNIGHT, "bishop": chess.BISHOP, "rook": chess.ROOK, "queen": chess.QUEEN,
         "king": chess.KING}
NUM = {"a": 1, "the": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def stored_rows(copy: Path, keys: set[tuple[str, int]]) -> dict:
    """{(key, ply): {ply-1, ply, ply+1 rows}} from each game's run as `why0.common.owner_runs` picks it (no app code)."""
    from tools.why0 import common as W
    C.refuse_live(copy)
    runs = {}
    for run in W.owner_runs(copy):
        run_id, ext, source = run[0], run[2], run[3]
        runs[f"friends:{ext}" if source == "friends" else str(ext)] = run_id
    con = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    out = {}
    for key, ply in keys:
        rid = runs.get(key)
        if rid is None:
            continue
        rows = {r["ply"]: dict(r) for r in con.execute(
            "SELECT ply, played_uci, best_uci, pv_uci, score_before_cp, score_before_mate, score_after_cp, score_after_mate "
            "FROM move_analyses WHERE run_id = ? AND ply BETWEEN ? AND ?", (rid, ply - 1, ply + 1))}
        fl = con.execute("SELECT final_lines_json FROM analysis_runs WHERE id = ?", (rid,)).fetchone()[0]
        rows["final"] = json.loads(fl) if fl else []
        out[(key, ply)] = rows
    return out


def line_net(fen: str, ucis: list[str]) -> tuple[int | None, list[tuple[int, int, bool]]]:
    """The net for the side to move over the whole line, every capture counted (None where a promotion is on the line: its value is not
    read here), and the captures to the first illegal move: (square, type, by the side to move), a capture that promotes included."""
    b = chess.Board(fen)
    x = b.turn
    net = 0
    promoted = False
    caps = []
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        promoted = promoted or bool(m.promotion)
        if b.is_capture(m):
            if b.is_en_passant(m):
                s, pt = m.to_square + (-8 if b.turn == chess.WHITE else 8), chess.PAWN
            else:
                s, pt = m.to_square, b.piece_type_at(m.to_square)
            caps.append((s, pt, b.turn == x))
            net += VALUE[pt] if b.turn == x else -VALUE[pt]
        b.push(m)
    return (None if promoted else net), caps


def holds(fen: str, line: list[str], amount: int) -> bool:
    """AUDIT-1's reading (`explain_text`): the settled gain reaches *amount* at 2, 4 or 6 half-moves or the line's end, or it mates."""
    from zugzwang.core.explain_text import _horizon_gains, _walk
    mover = chess.Board(fen).turn
    w = _walk(fen, line, mover)
    return w.winner == mover or max(_horizon_gains(w, 0)) >= amount


def y5_holds(it: dict, line: list[str], amount: int, types: list[int], every: bool) -> bool:
    """Y5's reading: `tactic.gain` (the window cut two of his moves past the tactic, settled, held by the stored score) on the stored line
    re-read from the rows reaches the amount the words claim, and his moves on the line take the pieces the words name (a plain gain:
    every one, counted; a tactic: one of its targets)."""
    from zugzwang.core.cost import events1 as EV1
    from zugzwang.core.why_now import tactic as TC
    b = chess.Board(it["fen"])
    g = TC.gain(EV1.make_line(it["fen"], line, b.turn), it["tactic"], it.get("sc"))
    if g is None or int(g["net"]) < amount:
        return False
    taken = Counter(c[1] for c in line_net(it["fen"], line)[1] if c[2])
    if every:
        return not (Counter(types) - taken)
    return not types or any(taken[p] for p in types)

def pieces_value(words: str) -> int:
    """"a rook and two pawns" -> 7."""
    total = 0
    for n, p in re.findall(r"\b(a|the|two|three|four|five)\s+(pawn|knight|bishop|rook|queen)s?\b", words):
        total += NUM[n] * VALUE[NAMES[p]]
    return total


BOARD_RX = {"unguarded": r"left (?:the \w+ on )?[a-h][1-8] unguarded", "guard": r"took away a guard of",
            "unprotected": r"left the \w+ on [a-h][1-8] unprotected", "line": r"opened (?:the [a-h]-file|the \w+ rank|the diagonal) for",
            "same line": r"on the same (?:diagonal|file|rank) as your", "put": r"put the \w+ (?:on [a-h][1-8]|where)",
            "cleared": r"moved the \w+ off", "king": r"put the king on", "fork": r"(?:now forks|would have forked)",
            "hits": r"(?:now takes|would have taken) the \w+ on [a-h][1-8] and", "pin": r"(?:now pins|would have pinned)",
            "skewer": r"(?:now skewers|would have skewered)", "discovered": r"uncover|discovered check",
            "wins the piece on its square": r"(?:now wins|would have won) the \w+ on [a-h][1-8]\.$"}


def mate_pattern(fen: str, line: list[str], pattern: str) -> bool:
    """The stored line ends in mate, and the mate is the pattern said: "on the back rank", their king on its own first rank and the
    mating piece on that rank; "smothered", a knight gives the mate and every square beside their king holds their own piece."""
    b = chess.Board(fen)
    for u in line:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        b.push(mv)
    if not b.is_checkmate():
        return False
    k = b.king(b.turn)
    checkers = list(b.checkers())
    if pattern == "smothered":
        return all(b.piece_type_at(c) == chess.KNIGHT for c in checkers) and all(
            b.piece_at(s) is not None and b.piece_at(s).color == b.turn for s in chess.SquareSet(chess.BB_KING_ATTACKS[k]))
    home = 0 if b.turn == chess.WHITE else 7
    return chess.square_rank(k) == home and any(chess.square_rank(c) == home for c in checkers)


def rules_hits_won() -> bool:
    from zugzwang.core.why_now import rules
    return getattr(rules, "HITS_WON", False)


def _can_win(board: chess.Board, s: int, side: chess.Color) -> bool:
    """SHIP-1 Z1, apart from the core's `sentence.exchange`: *side* takes on *s* and the captures go on, least valuable first (x-rays
    as pieces go, a king only onto a square nothing attacks), each side free to stop: the best *side* can force is above 0."""
    val = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}

    def nxt(b: chess.Board, color: chess.Color):
        cands = [q for q in b.attackers(color, s) if b.piece_type_at(q) != chess.KING or not b.attackers(not color, s)]
        return min(cands, key=lambda q: val[b.piece_type_at(q)]) if cands else None

    def go(b: chess.Board, color: chess.Color) -> int:          # what *color* gains from here, free to not capture
        q = nxt(b, color)
        if q is None:
            return 0
        gain = val[b.piece_type_at(s)]
        bb = b.copy(stack=False)
        p = bb.piece_at(q)
        bb.remove_piece_at(q)
        bb.set_piece_at(s, p)
        return max(0, gain - go(bb, not color))

    q = nxt(board, side)
    if q is None:
        return False
    b2 = board.copy(stack=False)
    p = b2.piece_at(q)
    first = val[b2.piece_type_at(s)]
    b2.remove_piece_at(q)
    b2.set_piece_at(s, p)
    return first - go(b2, not side) > 0


def check_board(it: dict) -> list[str]:
    """The board claims, re-derived. Returns the claim kinds contradicted."""
    bad = []
    b0 = chess.Board(it["prev_fen"])
    u = chess.Move.from_uci(it["prev_uci"])
    b1 = b0.copy(stack=False)
    b1.push(u)
    their = b0.turn
    m = chess.Move.from_uci(it["uci"])
    p_now = b1
    after = b1.copy(stack=False)
    after.push(m)
    s = it["sentence"]
    pu = b0.piece_at(u.from_square)
    mm = re.search(r"left (?:the (\w+) on )?([a-h][1-8]) unguarded", s)
    if mm:
        sq = chess.parse_square(mm.group(2))
        if b1.attackers(their, sq) or sq not in b0.attacks(u.from_square):
            bad.append("board: unguarded")
        if mm.group(1) and (b1.piece_at(sq) is None or b1.piece_at(sq).piece_type != NAMES[mm.group(1)] or b1.piece_at(sq).color != their):
            bad.append("board: unguarded")
    mm = re.search(r"took away a guard of (?:the (\w+) on )?([a-h][1-8])", s)
    if mm:
        sq = chess.parse_square(mm.group(2))
        if sq not in b0.attacks(u.from_square) or sq in b1.attacks(u.to_square):
            bad.append("board: guard")
    mm = re.search(r"left the (\w+) on ([a-h][1-8]) unprotected", s)
    if mm:
        sq = chess.parse_square(mm.group(2))
        p = b1.piece_at(sq)
        if p is None or p.color != their or p.piece_type != NAMES[mm.group(1)] or b1.attackers(their, sq) \
                or sq not in b0.attacks(u.from_square):
            bad.append("board: unprotected")
    mm = re.search(r"opened (?:the ([a-h])-file|the (\w+) rank|the diagonal) for your (\w+) on ([a-h][1-8])", s)
    if mm:
        q = chess.parse_square(mm.group(4))
        p = b1.piece_at(q)
        if p is None or p.color == their or p.piece_type != NAMES[mm.group(3)]:
            bad.append("board: line")
        elif not any(u.from_square in chess.SquareSet(chess.between(q, t)) and not (chess.SquareSet(chess.between(q, t)) & b1.occupied)
                     for t in chess.SQUARES if chess.BB_RAYS[q][t]):
            bad.append("board: line")
    mm = re.search(r"put the (\w+) on the same (diagonal|file|rank) as your (\w+) on ([a-h][1-8])", s)
    if mm:
        q = chess.parse_square(mm.group(4))
        bsq = u.to_square
        p = b1.piece_at(q)
        line_ok = bool(chess.BB_RAYS[q][bsq]) and not (chess.SquareSet(chess.between(q, bsq)) & b1.occupied)
        kind = "file" if chess.square_file(q) == chess.square_file(bsq) else (
            "rank" if chess.square_rank(q) == chess.square_rank(bsq) else "diagonal")
        if p is None or p.color == their or p.piece_type != NAMES[mm.group(3)] or not line_ok or kind != mm.group(2) \
                or b1.piece_type_at(bsq) != NAMES[mm.group(1)]:
            bad.append("board: same line")
    mm = re.search(r"put the (\w+) on ([a-h][1-8])", s)
    if mm and "same" not in s:
        sq = chess.parse_square(mm.group(2))
        if u.to_square != sq or b1.piece_type_at(sq) != NAMES[mm.group(1)]:
            bad.append("board: put")
    mm = re.search(r"put the (\w+) where", s)
    if mm and (b1.piece_type_at(u.to_square) != NAMES[mm.group(1)] or m.to_square != u.to_square):
        bad.append("board: put")
    mm = re.search(r"moved the (\w+) off ([a-h][1-8])", s)
    if mm and (u.from_square != chess.parse_square(mm.group(2)) or pu.piece_type != NAMES[mm.group(1)]):
        bad.append("board: cleared")
    mm = re.search(r"put the king on ([a-h][1-8])", s)
    if mm and (pu.piece_type != chess.KING or u.to_square != chess.parse_square(mm.group(1))):
        bad.append("board: king")
    mm = re.search(r"(?:now forks|would have forked) (.+?)\.$", s)
    if mm:
        for part in re.findall(r"the (\w+)(?: on ([a-h][1-8]))?", mm.group(1)):
            pt = NAMES[part[0]]
            hit = [t for t in after.attacks(m.to_square) if after.piece_at(t) and after.piece_at(t).color == their
                   and after.piece_type_at(t) == pt and (not part[1] or t == chess.parse_square(part[1]))]
            if not hit:
                bad.append("board: fork")
                break
    mm = re.search(r"(?:now takes|would have taken) the (\w+) on ([a-h][1-8]) and (?:hits|hit) the (\w+) on ([a-h][1-8])", s)
    if mm:
        t1, t2 = chess.parse_square(mm.group(2)), chess.parse_square(mm.group(4))
        if m.to_square != t1 or b1.piece_type_at(t1) != NAMES[mm.group(1)] or t2 not in after.attacks(m.to_square) \
                or after.piece_type_at(t2) != NAMES[mm.group(3)] or after.piece_at(t2).color != their:
            bad.append("board: hits")
        elif rules_hits_won() and not _can_win(after, t2, not their):
            bad.append("board: hits, not won by the exchange")       # SHIP-1 Z1 (his #7)
    mm = re.search(r"(?:now skewers|would have skewered) the (\w+) and the (\w+)\.$", s)
    if mm:
        front, back = NAMES[mm.group(1)], NAMES[mm.group(2)]
        ok = False
        for t in after.attacks(m.to_square):
            if after.piece_type_at(t) == front and after.color_at(t) == their and chess.BB_RAYS[m.to_square][t]:
                ray = [q for q in chess.SquareSet(chess.BB_RAYS[m.to_square][t])
                       if chess.square_distance(q, m.to_square) > chess.square_distance(t, m.to_square)
                       and t in chess.SquareSet(chess.between(m.to_square, q))]
                ray.sort(key=lambda q: chess.square_distance(q, t))
                nxt_p = next((q for q in ray if after.piece_at(q) is not None), None)
                if nxt_p is not None and after.piece_type_at(nxt_p) == back and after.color_at(nxt_p) == their:
                    ok = True
        if not ok:
            bad.append("board: skewer")
    mm = re.search(r"(?:now uncovers|would have uncovered) an attack on the (\w+)", s)
    if mm:
        pt = NAMES[mm.group(1)]
        if not any(after.piece_type_at(t) == pt and after.color_at(t) == their and t in after.attacks(q)
                   and m.from_square in chess.SquareSet(chess.between(q, t))
                   for q in after.pieces(chess.BISHOP, not their) | after.pieces(chess.ROOK, not their) | after.pieces(chess.QUEEN, not their)
                   if q != m.to_square for t in chess.SQUARES):
            bad.append("board: discovered")
    if re.search(r"discovered check", s):
        if not after.is_check() or not any(c != m.to_square for c in after.checkers()):
            bad.append("board: discovered")
    mm = re.search(r"(?:now wins|would have won) the (\w+) on ([a-h][1-8])\.$", s)
    if mm:
        sq = chess.parse_square(mm.group(2))
        if p_now.piece_type_at(sq) != NAMES[mm.group(1)] or p_now.color_at(sq) != their:
            bad.append("board: wins the piece on its square")
    mm = re.search(r"(?:now pins|would have pinned) the (\w+) to the king", s)
    if mm and not any(after.is_pinned(their, sq) and after.piece_type_at(sq) == NAMES[mm.group(1)]
                      for sq in chess.SQUARES if after.piece_at(sq) and after.piece_at(sq).color == their):
        bad.append("board: pin")
    return bad


def _types(words: str) -> list[int]:
    """"the queen and the rook on c7" -> [QUEEN, ROOK]; "a rook and two pawns" -> [ROOK, PAWN, PAWN]."""
    out = []
    for n, p in re.findall(r"\b(a|an|the|two|three|four|five)\s+(pawn|knight|bishop|rook|queen|king)s?\b", words):
        out += [NAMES[p]] * NUM.get(n, 1)
    return out


def claim_gain(s: str) -> tuple[str, int, list[int], bool] | None:
    """The gain the sentence's own words claim (not the core's record): (kind, the least net, the piece types his moves must take, whether
    all of them (a plain gain) or one of them (a tactic's target)). None for a mate."""
    clause = s.split(", so ")[-1] if ", so " in s else s
    if re.search(r"\bmate\b|\bmates\b|\bmated\b", clause):
        return None
    mm = re.search(r"put the (\w+) where .+ (?:wins it|would have won it)\.$", s)
    if mm:
        return "gain: wins the piece", VALUE[NAMES[mm.group(1)]], [NAMES[mm.group(1)]], False
    mm = re.search(r"left the (\w+) on [a-h][1-8] unprotected, so .+ (?:now wins it|would have won it)\.$", s)
    if mm:
        return "gain: wins the piece", VALUE[NAMES[mm.group(1)]], [NAMES[mm.group(1)]], False
    mm = re.search(r"(?:now takes|would have taken) the (\w+) on [a-h][1-8] and", clause)
    if mm:
        return "gain: takes and hits", 1, [NAMES[mm.group(1)]], False
    mm = re.search(r"(?:now forks|would have forked) (.+)\.$", clause)
    if mm:
        return "gain: fork", 2, [p for p in _types(mm.group(1)) if p != chess.KING], False
    mm = re.search(r"(?:now pins|would have pinned) the (\w+) to the king", clause)
    if mm:
        return "gain: pin", 2, [NAMES[mm.group(1)]], False
    mm = re.search(r"(?:now skewers|would have skewered) (.+)\.$", clause)
    if mm:
        return "gain: skewer", 2, [p for p in _types(mm.group(1)) if p != chess.KING], False
    mm = re.search(r"(?:now uncovers|would have uncovered) an attack on the (\w+)", clause)
    if mm:
        return "gain: discovered", 2, [NAMES[mm.group(1)]], False
    if re.search(r"discovered check", clause):
        return "gain: discovered", 2, [], False
    mm = re.search(r"(?:now wins|would have won) the (\w+)(?: on [a-h][1-8])?\.$", clause)
    if mm:
        return "gain: wins the piece", VALUE[NAMES[mm.group(1)]], [NAMES[mm.group(1)]], False
    mm = re.search(r"(?:now wins|would have won) ((?:a|an|two|three|four|five) .+?)(?: for (.+?))?\.$", clause)
    if mm:
        took = _types(mm.group(1))
        gave = _types(mm.group(2)) if mm.group(2) else []
        return "gain: plain", sum(VALUE[p] for p in took) - sum(VALUE[p] for p in gave), took, True
    return "gain: not read (the clause's words)", 0, [], False

def stored_mate_of(it: dict, rows: dict) -> int | None:
    """The stored mate for him (`run.stored_mate`), from the item's ply N row."""
    from zugzwang.core.why_now.run import stored_mate
    row = rows.get((it["key"], it["ply"]), {}).get(it["ply"])
    if row is None:
        return None
    b = chess.Board(it["fen"])
    b.push(chess.Move.from_uci(it["uci"]))
    return stored_mate(it["kind"], row["score_after_mate"] if it["kind"] == "G" else row["score_before_mate"], b.is_checkmate())


def check(said: list[dict], rows: dict) -> tuple[Counter, dict, Counter]:
    n = Counter()
    by = defaultdict(list)
    lengths = Counter()
    for it in said:
        k, ply, s = it["key"], it["ply"], it["sentence"]
        rr = rows.get((k, ply), {})
        row, prev, nxt = rr.get(ply), rr.get(ply - 1), rr.get(ply + 1)
        kinds = [f"{it['kind']} said"]
        bad = []
        # moves
        if row is None or prev is None or prev["played_uci"] != it["prev_uci"] or \
                (it["kind"] == "G" and row["played_uci"] != it["uci"]) or (it["kind"] == "C" and row["best_uci"] != it["uci"]):
            bad.append("moves")
        kinds.append("moves")
        # mate
        mm = re.search(r"(?:is now mate|would have been mate)|(?:now mates in|would have mated in) (\d+)", s)
        if mm and row is not None:
            kinds.append("mate")
            n_said = int(mm.group(1)) if mm.group(1) else 1
            if it["kind"] == "G":
                b = chess.Board(it["fen"])
                b.push(chess.Move.from_uci(it["uci"]))
                stored = row["score_after_mate"]
                if n_said == 1:
                    ok = b.is_checkmate()
                    lengths["G mate in 1: checkmate on the board" if ok else "G mate in 1: no mate on the board"] += 1
                else:
                    ok = stored is not None and stored > 0 and stored == n_said - 1
                    lengths["G length agrees (stored n - 1)" if ok else f"G stored {stored} for said {n_said}"] += 1
            else:
                stored = row["score_before_mate"]
                ok = stored is not None and stored > 0 and stored == n_said
                lengths["C length agrees" if ok else f"C stored {stored} for said {n_said}"] += 1
            if not ok:
                bad.append("mate" if stored is None or stored <= 0 else "mate: length")
        # gain
        cg = claim_gain(s)
        if row is not None:
            if it["kind"] == "G":
                if nxt is not None:
                    after = (nxt.get("pv_uci") or "").split()
                else:
                    # the game's last ply: the final position's stored lines (`explain_text.after_lines`)
                    fl = next((x for x in rr.get("final", []) if x.get("uci")), None)
                    after = (fl["uci"] if isinstance(fl["uci"], list) else fl["uci"].split()) if fl else []
                    if after:
                        n["(read from the final lines: the game's last ply)"] += 1
                line = [it["uci"], *after]
            else:
                line = (row["pv_uci"] or "").split()
            pat = re.search(r"on the back rank|smothered", s)
            if pat:
                kinds.append("mate: " + pat.group(0))
                if not mate_pattern(it["fen"], line, pat.group(0)):
                    bad.append("mate: " + pat.group(0))
        if cg is not None and row is not None:
            kinds.append(cg[0])
            if cg[0].startswith("gain: not read"):
                bad.append(cg[0])               # words the check cannot parse count against the sentence
            elif len(line) < 2:
                n[cg[0] + " (no stored line after it: not read)"] += 1
            elif not y5_holds(it, line, cg[1], cg[2], cg[3]):
                bad.append(cg[0] + " (Y5: tactic.gain on the stored line)")
            elif not holds(it["fen"], line, cg[1]):
                bad.append(cg[0] + " (AUDIT-1's horizons)")
            else:
                net = line_net(it["fen"], line)[0]
                if net is not None and net < cg[1]:
                    n["(information) " + cg[0] + ": the line's end, every capture counted, below the amount"] += 1
                    by["(information, not a contradiction) " + cg[0] + " at the line's end"].append(f"{k} ply {ply} {it['kind']}: {s}")
        # board
        kinds += [f"board: {nm} (checked)" for nm, rx in BOARD_RX.items() if re.search(rx, s)]
        bad += check_board(it)
        for kd in kinds:
            n[kd] += 1
        for b in dict.fromkeys(bad):  # one count per claim kind per item
            n["CONTRADICTED " + b] += 1
            by[b].append(f"{k} ply {ply} {it['kind']}: {s}")
    return n, by, lengths


def report(f, title: str, n: Counter, by: dict, lengths: Counter) -> None:
    print(f"-- {title}", file=f)
    for kd in sorted(n):
        print(f"  {kd}: {n[kd]}", file=f)
    print(f"  mate lengths: {dict(sorted(lengths.items()))}", file=f)
    for b in sorted(by):
        print(f"  contradicted: {b} ({len(by[b])})", file=f)
        for line in by[b]:
            print("    " + line, file=f)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=str(C.DATA / "items.jsonl"))
    ap.add_argument("--out", default=str(C.SCRATCH / "c_corpus.out"))
    ap.add_argument("--title", default="C, the corpus check")
    ap.add_argument("--d-fixes", choices=("on", "off"), default="on", help="rules.D_FIXES in both passes (C's file: off)")
    a = ap.parse_args()
    from zugzwang.core.why_now import rules as RULES
    RULES.D_FIXES = a.d_fixes == "on"
    from tools.whynow2.replay import replay
    items = [json.loads(x) for x in open(a.items)]
    made = [it for it in items if replay(it) is not None]
    rows = stored_rows(C.COPY, {(it["key"], it["ply"]) for it in made})
    passes = []
    from zugzwang.core.why_now import rules
    for title, given in (("before C's fixes: B's sentences (the mate length from the fresh search; rules.C_FIXES off)", False),
                         ("after C's fixes: the stored mate given (run.mate_length), a discovered attack only on the board", True)):
        rules.C_FIXES = given
        said, silent = [], Counter()
        for it in made:
            x = {**it, "stored_mate": stored_mate_of(it, rows)} if given else it
            r = replay(x)
            if r.get("sentence"):
                said.append({**x, "sentence": r["sentence"], "named": r["named"], "won": r["won"]})
            else:
                silent[r["silent"]] += 1
        passes.append((title, said, silent))
    rules.C_FIXES = True
    with open(a.out, "w") as f:
        print(f"== WHY-NOW-2 {a.title}; rules.D_FIXES {'on' if rules.D_FIXES else 'off'} in both passes ({Path(a.items).name}: {len(items)} items, {len(made)} where their move made his "
              f"work and not a recapture or an exchange; the sentences replayed with the core, each claim checked against the stored "
              f"rows of the copy, {C.COPY.name}; no engine)", file=f)
        cov = Counter((it["kind"], it.get("verdict", "error" if "error" in it else "none")) for it in items)
        print("   the test run's verdicts (Y3's test at depth 14), by kind: " + "; ".join(
            f"{kd} {v} {cov[(kd, v)]}" for kd, v in sorted(cov)), file=f)
        mk = Counter(it["kind"] for it in made)
        print(f"   their move made his work, not a recapture or an exchange: G {mk['G']}, C {mk['C']}; recaptures "
              f"{sum(1 for it in items if it.get('verdict') in RUN_MADE and it.get('recapture'))}, exchanges "
              f"{sum(1 for it in items if it.get('verdict') in RUN_MADE and not it.get('recapture') and it.get('exchange'))}", file=f)
        for title, said, silent in passes:
            n, by, lengths = check(said, rows)
            print(f"   [{title}] said {len(said)}, silent {dict(sorted(silent.items()))}", file=f)
            report(f, title, n, by, lengths)
    print(open(a.out).read()[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
