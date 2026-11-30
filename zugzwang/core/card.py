"""EXPLAIN-1 (owner, 2026-11-29; EXPLANATIONS.md "EXPLAIN-1"): the explanation card Review's Moves tab shows, and what
the board draws for it, built over today's proofs. No new firing: a card exists only where the ply already shows a claim
(a rule sentence, an engine-line claim, the only-move line), and its sentence is the first shown claim's text.

**Draw only what the shown text names** (ruling 2): every mark carries `field`, the finding's (or the proven claim's)
field it comes from; no field, no mark. Colours (DESIGN.md Round 8, 2026-11-29): green the move that works, red the
threat, grey the move played, dashed yellow a check, purple the move in a line (the stepper's); red squares are
"attacked squares" (what a move attacks, a threatened piece, what a line wins).

The stepper's line (ruling 3) is the proof's own: an engine-line claim's proven line, or for a rule tactic the stored best
line up to the capture of the piece the sentence names (where the proof stops). The grey line (ruling 6) says what the
played move got, from its own stored line, on an error whose sentence is about the move that works.
"""
from __future__ import annotations

from collections import Counter
from typing import Mapping

import chess

from .compose import run_plies
from .explain_text import PIECE_NAMES, PATTERN_DISCOVERED_CHECK, piece_list, rendered_pairs_stored_ply

ERROR_LABELS = frozenset({"inaccuracy", "mistake", "blunder", "miss"})
TACTIC_KINDS = frozenset({"fork", "skewer", "discovered_attack", "trapped_piece", "pin"})


def _arrow(uci: str, color: str, field: str, dashed: bool = False) -> dict:
    return {"kind": "arrow", "from": uci[:2], "to": uci[2:4], "color": color, "dashed": dashed, "field": field}


def _square(sq: str, field: str) -> dict:
    return {"kind": "square", "sq": sq, "color": "red", "field": field}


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
    marks: list[dict] = []
    about = f.about
    if about is not None and about.uci and about.san and about.san in sentence and about.uci != played:
        color = {"best": "green", "reply": "red"}.get(about.role.value)
        if color:
            marks.append(_arrow(about.uci, color, f"about ({about.role.value})"))
    ref = f.moves.get("refutation")
    if ref is not None and ref.san in sentence and not any(m["kind"] == "arrow" and m["from"] + m["to"] == ref.uci[:4] for m in marks):
        marks.append(_arrow(ref.uci, "red", "moves.refutation"))
    plain = f.kind == "discovered_attack" and f.pattern == PATTERN_DISCOVERED_CHECK and f.check is not None
    for i, p in enumerate(f.pieces):
        if p.piece == "K":
            continue
        named = f"{PIECE_NAMES[p.piece]} on {p.square}" in sentence or (plain and PIECE_NAMES[p.piece] in sentence)
        if named:
            marks.append(_square(p.square, f"pieces[{i}]"))
    if plain and "check" in sentence:
        marks.append({"kind": "arrow", "from": f.check[0], "to": f.check[1], "color": "yellow", "dashed": True,
                      "field": "check"})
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
    p = proven.proof
    if not p.line:
        return []
    marks = []
    first_san = chess.Board(p.start_fen).san(chess.Move.from_uci(p.line[0]))
    if first_san in sentence:
        # only a move the sentence names is drawn (ruling 2; the line taken out of the sentence lives in the stepper)
        marks.append(_arrow(p.line[0], "green" if proven.subject == "best" else "red", "proof.line[0]"))
    b = chess.Board(p.start_fen)
    attacker = b.turn
    want = Counter(proven.took)
    for i, u in enumerate(p.line):
        m = chess.Move.from_uci(u)
        cap = b.piece_at(m.to_square)
        if b.turn == attacker and cap is not None and want[cap.symbol().lower()] > 0 and PIECE_NAMES[cap.symbol().upper()] in sentence:
            want[cap.symbol().lower()] -= 1
            marks.append(_square(chess.square_name(m.to_square), f"proof.line[{i}] (took)"))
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
    marks: list[dict] = [_arrow(played, "grey", "played")]
    line: list[str] | None = None
    start = fen
    tactic = False
    about_best = False
    best_gain: float | None = None
    if source == "rules":
        pairs = rendered_pairs_stored_ply(row, player_color, run=run_plies(rows, ply, final_lines))
        f = next((f for f, s in pairs if s == sentence), None)
        if f is not None:
            marks += _rule_marks(f, sentence, played)
            line = _rule_line(f, row)
            tactic = f.kind in TACTIC_KINDS
            about_best = f.about is not None and f.about.role.value == "best"
            best_gain = f.material
    elif source == "engine_line" and full.proven is not None:
        pr = full.proven
        marks += _claim_marks(pr, sentence)
        line = list(pr.proof.line) if len(pr.proof.line) >= 2 else None
        start = pr.proof.start_fen
        tactic = "mechanism" in full.notes
        about_best = pr.subject == "best"
        best_gain = pr.material
    grey = _played_got(rows, ply, best_gain) if label in ERROR_LABELS and about_best else None
    stepper = None
    if line:
        stepper = {"startFen": start, "ucis": line, "sans": _sans(start, line), "depth": depth,
                   "label": "Show the tactic" if tactic else "Show the line"}
    return {"source": source, "sentence": sentence, "grey": grey, "marks": marks, "line": stepper,
            "fen": fen}
