"""EXPLAIN-1 (owner, 2026-11-29; EXPLANATIONS.md "EXPLAIN-1"): the explanation card Review's Moves tab shows, and what
the board draws for it, built over today's proofs. No new firing: a card exists only where the ply already shows a claim
(a rule sentence, an engine-line claim, the only-move line), and its sentence is the first shown claim's text.

**Draw only what the shown text names** (ruling 2): every mark carries `field`, the finding's (or the proven claim's)
field it comes from; no field, no mark. Colours (DESIGN.md Round 8, 2026-11-29): green the move that works, red the
threat, dashed yellow a check; red squares are "attacked squares" (what a move attacks, a threatened piece, what a line
wins).

BOARD-2 (owner, 2026-11-29 after testing EXPLAIN-1; EXPLANATIONS.md "BOARD-2: the cards"): the move's own board is the
position AFTER the move, and **no mark of the played move exists**. Every mark carries the board it is true on:
`position` ("after": the played move's consequences, a reply or refutation, the pieces it leaves attacked; "before": a
better move and its tactic) and `step`, the number of the card line's moves played from that root (0 the root itself).
The move's own board draws the "after" marks of step 0; the line played as a variation draws, on its k-th move, the marks
of its root and step k. A mark not true on its board (an arrow not legal there for the side it belongs to, a check not
given, a square not holding the piece named) is dropped (`true_on`).

The card's line is the proof's own: an engine-line claim's proven line (rooted after the move for the opponent's line,
before it for the better move's), or for a rule tactic the stored best line up to the capture of the piece the sentence
names (where the proof stops), rooted before the move. A better move named with no line is a one-move line, "Show <SAN>".
The grey line (ruling 6) says what the played move got, from its own stored line, on an error whose sentence is about
the move that works.
"""
from __future__ import annotations

from collections import Counter
from typing import Mapping

import chess

from .compose import run_plies
from .explain_text import PIECE_NAMES, PATTERN_DISCOVERED_CHECK, piece_list, rendered_pairs_stored_ply

ERROR_LABELS = frozenset({"inaccuracy", "mistake", "blunder", "miss"})
# POS-2 C (POSITIONAL.md "POS-2", C; FIXPLAN POS-2-RUN): the engine's plan line beside the card's sentence, off until the
# owner's read (review/reads/POS-2-plans.md). Off, the card is built exactly as before and the study's package is not imported.
POS_PLANS = False
TACTIC_KINDS = frozenset({"fork", "skewer", "discovered_attack", "trapped_piece", "pin"})


BEFORE, AFTER = "before", "after"


def _arrow(uci: str, color: str, field: str, position: str, step: int, dashed: bool = False) -> dict:
    return {"kind": "arrow", "from": uci[:2], "to": uci[2:4], "color": color, "dashed": dashed, "field": field,
            "position": position, "step": step}


def _square(sq: str, field: str, position: str, step: int, piece: str, colour: bool) -> dict:
    """A red square; `piece` the letter the sentence names ("R") and `pieceColor` its side, so the board it is drawn on
    can be checked to hold it."""
    return {"kind": "square", "sq": sq, "color": "red", "field": field, "position": position, "step": step,
            "piece": piece, "pieceColor": "white" if colour else "black"}


def true_on(mark: Mapping, board: chess.Board, mover: bool) -> bool:
    """Is `mark` true on `board`? A red square holds the piece it names; a dashed check is a piece of one side attacking
    the other side's king; any other arrow is a legal move there for the side it belongs to (green the mover's, red the
    opponent's), as if that side were to move. `mover` is the side that played the card's move."""
    if mark["kind"] == "square":
        pc = board.piece_at(chess.parse_square(mark["sq"]))
        return (pc is not None and pc.symbol().upper() == mark.get("piece")
                and ("white" if pc.color else "black") == mark.get("pieceColor"))
    fr, to = chess.parse_square(mark["from"]), chess.parse_square(mark["to"])
    pc = board.piece_at(fr)
    if pc is None:
        return False
    if mark.get("dashed"):
        k = board.piece_at(to)
        return k is not None and k.piece_type == chess.KING and k.color != pc.color and bool(board.attacks_mask(fr) & chess.BB_SQUARES[to])
    owner = {"green": mover, "red": not mover}.get(mark["color"])
    if owner is None or pc.color != owner:
        return False
    b = board.copy(stack=False)
    if b.turn != owner:
        b.turn = owner
        b.ep_square = None
    return any(m.from_square == fr and m.to_square == to for m in b.legal_moves)


def _sans(fen: str, ucis) -> list[str]:
    b = chess.Board(fen)
    out = []
    for u in ucis:
        m = chess.Move.from_uci(u)
        out.append(b.san(m))
        b.push(m)
    return out


def _pv(row: Mapping) -> list[str]:
    pv = row.get("pv_uci") or ""
    return pv.split() if isinstance(pv, str) else list(pv)


def _rule_marks(f, sentence: str, played: str) -> list[dict]:
    """The marks of a rule finding, each on the board it belongs to: a finding about the better move ("before": its
    arrow at the root, what it attacks and the check it uncovers once it is played, step 1); about the played move or
    the opponent's reply ("after", step 0: the reply, the refutation, the pieces left attacked)."""
    marks: list[dict] = []
    about = f.about
    pos = BEFORE if about is not None and about.role.value == "best" and about.uci != played else AFTER
    if about is not None and about.uci and about.san and about.san in sentence and about.uci != played:
        color = {"best": "green", "reply": "red"}.get(about.role.value)
        if color:
            marks.append(_arrow(about.uci, color, f"about ({about.role.value})", BEFORE if color == "green" else AFTER, 0))
    ref = f.moves.get("refutation")
    if ref is not None and ref.san in sentence and not any(m["kind"] == "arrow" and m["from"] + m["to"] == ref.uci[:4] for m in marks):
        marks.append(_arrow(ref.uci, "red", "moves.refutation", AFTER, 0))
    plain = f.kind == "discovered_attack" and f.pattern == PATTERN_DISCOVERED_CHECK and f.check is not None
    step = 1 if pos == BEFORE else 0
    for i, p in enumerate(f.pieces):
        if p.piece == "K":
            continue
        named = f"{PIECE_NAMES[p.piece]} on {p.square}" in sentence or (plain and PIECE_NAMES[p.piece] in sentence)
        if named:
            marks.append(_square(p.square, f"pieces[{i}]", pos, step, p.piece, p.color == "white"))
    if plain and "check" in sentence:
        marks.append({"kind": "arrow", "from": f.check[0], "to": f.check[1], "color": "yellow", "dashed": True,
                      "field": "check", "position": pos, "step": step})
    return marks


def _rule_line(f, row: Mapping) -> list[str] | None:
    """The stored best line up to where the rule's proof stops: the capture of the named piece, or the mate."""
    pv = _pv(row)
    if not pv or f.about is None or f.about.uci != (pv[0] if pv else None):
        return None
    if f.kind == "missed_mate" and f.mate_in:
        n = 2 * f.mate_in - 1
        line = pv[:n]
        b = chess.Board(row["fen_before"])
        for u in line:
            b.push_uci(u)
        return line if b.is_checkmate() else None
    if not f.pieces:
        return None
    target = f.pieces[0].square
    for i, u in enumerate(pv[:12]):
        if u[2:4] == target and i % 2 == 0:
            return pv[: i + 1] if i >= 1 else None
    return None


_VALUE = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9, "k": 0}


def _played_got(rows: Mapping[int, Mapping], ply: int, best_gain: float | None) -> str | None:
    """"Qxe4+ only won a pawn.": the net material the played move's own stored line wins for the mover (the move and
    ply N+1's whole stored line), only when it wins something, gives nothing back, and is less than the gain the sentence
    says the best move had ("only"). Read to the line's end: a recapture late in it counts (the checker, 2026-11-29)."""
    row, nxt = rows[ply], rows.get(ply + 1)
    if nxt is None:
        # the game's last ply: its reply line is the run's final lines, not read here, so no grey line (round 3)
        return None
    line = [row["played_uci"], *_pv(nxt)]
    b = chess.Board(row["fen_before"])
    mover = b.turn
    took: list[str] = []
    gave: list[str] = []
    for u in line:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        if m.promotion:
            # a pawn becoming a piece is material the capture count does not see: no grey line (the checker, round 2)
            return None
        cap = b.piece_at(m.to_square) if not b.is_en_passant(m) else chess.Piece(chess.PAWN, not b.turn)
        if cap is not None:
            (took if b.turn == mover else gave).append(cap.symbol().lower())
        b.push(m)
    t, g = Counter(took), Counter(gave)
    net_t = list((t - g).elements())
    net_g = list((g - t).elements())
    if not net_t or net_g or best_gain is None:
        return None
    if sum(_VALUE[x] for x in net_t) >= best_gain:
        return None
    san = chess.Board(row["fen_before"]).san(chess.Move.from_uci(row["played_uci"]))
    return f"{san} only won {piece_list(net_t)}."


def _claim_marks(proven, sentence: str) -> list[dict]:
    """An engine-line claim's marks: its first move where the sentence names it (green the better move's, before the
    move; red the opponent's, after it), and the squares its line takes of the pieces the sentence names, each on the
    board where the capture is the next move (step i)."""
    p = proven.proof
    if not p.line:
        return []
    pos = BEFORE if proven.subject == "best" else AFTER
    marks = []
    first_san = chess.Board(p.start_fen).san(chess.Move.from_uci(p.line[0]))
    if first_san in sentence:
        # only a move the sentence names is drawn (ruling 2; the line taken out of the sentence lives in the variation)
        marks.append(_arrow(p.line[0], "green" if proven.subject == "best" else "red", "proof.line[0]", pos, 0))
    b = chess.Board(p.start_fen)
    attacker = b.turn
    want = Counter(proven.took)
    for i, u in enumerate(p.line):
        m = chess.Move.from_uci(u)
        cap = b.piece_at(m.to_square)
        if b.turn == attacker and cap is not None and want[cap.symbol().lower()] > 0 and PIECE_NAMES[cap.symbol().upper()] in sentence:
            want[cap.symbol().lower()] -= 1
            marks.append(_square(chess.square_name(m.to_square), f"proof.line[{i}] (took)", pos, i,
                                 cap.symbol().upper(), cap.color))
        b.push(m)
    return marks


def build_card(rows: Mapping[int, Mapping], ply: int, player_color: str | None, full, *, depth: int | None,
               final_lines=None, extra: str | None = None) -> dict | None:
    """The card for one ply, or None where the ply shows no claim. `full` is `compose.explain_ply_full`'s result;
    `extra` the brilliant's "The only move that avoids mate." (BRIL-3 M1), the card's sentence where nothing else is."""
    if full.shown_claims:
        source, sentence = full.shown_claims[0]
    elif extra:
        source, sentence = "avoids_mate", extra
    else:
        return None
    row = rows[ply]
    played = row["played_uci"]
    fen = row["fen_before"]
    label = row.get("classification")
    marks: list[dict] = []
    line: list[str] | None = None
    root = BEFORE
    start = fen
    tactic = False
    about_best = False
    best_uci: str | None = None
    best_gain: float | None = None
    if source == "rules":
        pairs = rendered_pairs_stored_ply(row, player_color, run=run_plies(rows, ply, final_lines))
        f = next((f for f, s in pairs if s == sentence), None)
        if f is not None:
            marks += _rule_marks(f, sentence, played)
            line = _rule_line(f, row)
            tactic = f.kind in TACTIC_KINDS
            about_best = f.about is not None and f.about.role.value == "best"
            if about_best and f.about.uci and f.about.san and f.about.san in sentence and f.about.uci != played:
                best_uci = f.about.uci
            best_gain = f.material
    elif source == "engine_line" and full.proven is not None:
        pr = full.proven
        marks += _claim_marks(pr, sentence)
        root = BEFORE if pr.subject == "best" else AFTER
        line = list(pr.proof.line) if len(pr.proof.line) >= 2 else None
        start = pr.proof.start_fen
        tactic = "mechanism" in full.notes
        about_best = pr.subject == "best"
        if about_best and pr.proof.line:
            u0 = pr.proof.line[0]
            if chess.Board(start).san(chess.Move.from_uci(u0)) in sentence and u0 != played:
                best_uci = u0
        best_gain = pr.material
    if root == BEFORE and line and line[0] == played:
        # the better move was the move played (a good move's card): its line continues after the move, and the marks of
        # the move itself are the move's own board's (BOARD-2: no mark of the played move)
        marks, line, root, start = _after_played(marks, line, fen, played)
    elif root == BEFORE:
        # a rule finding about the move played names its consequences on the move's own board
        marks = [m for m in marks if not (m["kind"] == "arrow" and m["position"] == BEFORE and m["step"] == 0
                                          and m["from"] + m["to"] == played[:4])]
    grey = _played_got(rows, ply, best_gain) if label in ERROR_LABELS and about_best else None
    label_text = "Show the tactic" if tactic else "Show the line"
    if not line and best_uci is not None:
        # a better move named with no line: a one-move variation from the position before the move, "Show Rxf6"
        line, root, start = [best_uci], BEFORE, fen
    if line and len(line) == 1 and root == BEFORE:
        # one move is not a line: "Show Qxe1#" (a missed mate in 1 as much as a better move with no line; check-B round 1)
        label_text = f"Show {chess.Board(start).san(chess.Move.from_uci(line[0]))}"
    marks = _keep_true(marks, fen, played, root, line)
    card_line = None
    if line:
        card_line = {"root": root, "startFen": start, "ucis": line, "sans": _sans(start, line), "depth": depth,
                     "label": label_text}
    out = {"source": source, "sentence": sentence, "grey": grey, "marks": marks, "line": card_line, "fen": fen}
    if POS_PLANS:
        from zugzwang.positional.plans import plan_for
        out["plan"] = plan_for(rows, ply, depth=depth, final_lines=final_lines)
    return out


def _after_played(marks: list[dict], line: list[str], fen: str, played: str):
    """A before-line that starts with the move played, re-rooted after it: its marks one step earlier (step 0 the move's own
    board), the played move's own arrow dropped; the rest of the line kept only where it is a line (two moves or more)."""
    out = []
    for m in marks:
        if m["position"] != BEFORE:
            out.append(m)
        elif m["step"] >= 1:
            out.append({**m, "position": AFTER, "step": m["step"] - 1})
    rest = line[1:]
    b = chess.Board(fen)
    b.push_uci(played)
    if len(rest) < 2:
        return [m for m in out if m["position"] == AFTER and m["step"] == 0], None, AFTER, b.fen()
    return out, rest, AFTER, b.fen()


def mark_board(fen: str, played: str, root: str, line: list[str] | None, position: str, step: int) -> chess.Board | None:
    """The board a mark of (`position`, `step`) is drawn on: the position before or after the move, with `step` of the
    card line's moves played when the line is rooted there. None where there is no such board."""
    b = chess.Board(fen)
    if position == AFTER:
        b.push_uci(played)
    seq = line if (line and root == position) else []
    if step > len(seq):
        return None
    for u in seq[:step]:
        b.push_uci(u)
    return b


def _keep_true(marks: list[dict], fen: str, played: str, root: str, line: list[str] | None) -> list[dict]:
    """Every mark checked on the board it is drawn on; one that is not true there is dropped (BOARD-2 rule 4)."""
    mover = chess.Board(fen).turn
    out = []
    for m in marks:
        b = mark_board(fen, played, root, line, m["position"], m["step"])
        if b is not None and true_on(m, b, mover):
            out.append(m)
    return out
