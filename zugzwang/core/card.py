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

import re
from collections import Counter
from typing import Mapping

import chess

from .compose import run_plies
from .explain_text import PIECE_NAMES, PATTERN_DISCOVERED_CHECK, piece_list, rendered_pairs_stored_ply

ERROR_LABELS = frozenset({"inaccuracy", "mistake", "blunder", "miss"})
# POS-2 C (POSITIONAL.md "POS-2", C; FIXPLAN POS-2-RUN): the engine's plan line, off until the owner's read. EXPLAIN-3 D
# (owner, 2026-12-01): it is no longer on the card; it sits in Review's engine panel beside the engine's top line (the sidecar's
# explain_move "plan", positional/plans.py plan_panel). Off, nothing reads the study's package.
POS_PLANS = False
# EXPLAIN-2 C (EXPLANATIONS.md "EXPLAIN-2", C; FIXPLAN EXPLAIN-2-RUN): good moves explained by their ideas (core/explain_ideas.py),
# off until the owner's read (review/reads/EXPLAIN-2-good-moves.md, 18 of 20). Off, the card is built exactly as before.
EXPLAIN_IDEAS = True
# EXPLAIN-3 E (EXPLANATIONS.md "EXPLAIN-3 E as built"): on since 2026-12-01 for the mate sentence only: the owner's read of
# EXPLAIN-2's good moves, 20 of 20 ("This forces mate in N."), and a fresh marker round on games no EXPLAIN-2 round or read drew,
# 30 of 30 (review/scratch/explain3/ideas_marks_round1.tsv on explain/e3-ideas). Which sentences show is explain_ideas.ENABLED_RULES:
# good_mates, and since EXPLAIN-4 C good_wins and good_parries (good_setup cannot fire: the record holds no "set up by").
# EXPLAIN-2 B: the "set up by" sentences (core/explain_setup.py), off until the owner's read (review/reads/EXPLAIN-2-setup.md,
# 18 of 20). They show only through EXPLAIN_IDEAS' good-move card (explain_ideas._good_setup). EXPLAIN-3 C: the record keeps
# only "allowed by" (only real tactics, named); with the switch on, an error move with no other card says what it allowed
# (_allowed_card), off until the owner's read (review/reads/EXPLAIN-3-setup.md, 18 of 20).
# EXPLAIN-4 C (EXPLANATIONS.md "EXPLAIN-4 C as built"): ON, for "allowed by" only: his read 19 of 20 (R7 fixed by EXPLAIN-4 B,
# TIMELINE_VERSION 4: the gain holds against every reply), and a fresh marker round 29/30 (review/scratch/explain4/
# c_marks_round1.tsv). "Set up by" is not in the record (timeline.ENABLED_ACTORS), so good_setup cannot fire; the forced
# move's credit stays out (timeline.FORCED_PASS).
EXPLAIN_SETUP = True
#: EXPLAIN-FIX-2: how many half-moves of the stored line a plain loss's card plays (a mate's whole line is cut here too)
LOSS_LINE = 12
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


def _attack(frm: str, to: str, field: str, position: str, step: int, *, king: bool = False, xray: bool = False,
            stood: str | None = None) -> dict:
    """EXPLAIN-4 D (owner, 2026-12-01: "an arrow from each piece a sentence names to what it attacks"): an arrow from a piece to
    what it attacks, not a move: red (the threat), or dashed yellow when it attacks the king (a check, the existing style).
    `xray` through one piece of the other side's (a skewer's or pin's piece behind); `stood` "before": a stopped threat, drawn
    on the move's own board as it stood before the move (checked true there, the board it is about)."""
    m = {"kind": "arrow", "from": frm, "to": to, "color": "yellow" if king else "red", "dashed": king, "field": field,
         "position": position, "step": step, "attack": True}
    if xray:
        m["xray"] = True
    if stood:
        m["stood"] = stood
    return m


def _attacks(board: chess.Board, fr: int, to: int, xray: bool) -> bool:
    """The piece on *fr* attacks *to* on *board*; with *xray*, through exactly one piece of the other side's."""
    if to in board.attacks(fr):
        return True
    if not xray:
        return False
    between = [s for s in chess.SquareSet.between(fr, to) if board.piece_at(s) is not None]
    pc = board.piece_at(fr)
    if len(between) != 1 or pc is None or board.piece_at(between[0]).color == pc.color:
        return False
    b = board.copy(stack=False)
    b.remove_piece_at(between[0])
    return to in b.attacks(fr)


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
    if mark.get("attack") and not mark.get("dashed"):
        # EXPLAIN-4 D: an attack arrow is true where its piece (the side its colour belongs to) attacks the square, which
        # holds a piece of the other side's or nothing (a stopped mate's square)
        owner = {"red": not mover, "green": mover}.get(mark["color"])
        tgt = board.piece_at(to)
        if owner is None or pc.color != owner or (tgt is not None and tgt.color == pc.color):
            return False
        return _attacks(board, fr, to, bool(mark.get("xray")))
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
               final_lines=None, extra: str | None = None, record=None, brilliant=None) -> dict | None:
    """The card for one ply, or None where the ply shows no claim. `full` is `compose.explain_ply_full`'s result;
    `extra` the brilliant's "The only move that avoids mate." (BRIL-3 M1), the card's sentence where nothing else is.
    `record` the run's event record (core/timeline.py), read only with EXPLAIN_IDEAS on."""
    if brilliant is not None:                                        # SHIP-2 F: why the move is brilliant; X only where nothing else speaks
        card = None if brilliant.kind == "M" else build_card(rows, ply, player_color, full, depth=depth, final_lines=final_lines, extra=extra, record=record)
        return card or _brilliant_card(rows[ply], brilliant, depth)
    if full.shown_claims:
        source, sentence = full.shown_claims[0]
    elif full.notes.get("silenced"):
        return None          # EXPLAIN-FIX F10: the sentence was not true on its line, and nothing else takes its place
    elif extra:
        source, sentence = "avoids_mate", extra
    elif EXPLAIN_SETUP and rows[ply].get("classification") in ERROR_LABELS:
        return _allowed_card(rows, ply, depth=depth, record=record)
    elif EXPLAIN_IDEAS:
        return _idea_card(rows, ply, depth=depth, final_lines=final_lines, record=record)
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
    f = None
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
    elif source == "loss" and full.notes.get("loss") is not None:
        # EXPLAIN-FIX-2 X1: the reply that takes the piece and the piece it takes, on the move's own board; the line after the move
        lost = full.notes["loss"]
        after = chess.Board(fen)
        after.push_uci(played)
        root, start = (BEFORE, fen) if lost.form == "missed" else (AFTER, after.fen())
        if lost.form == "missed" and lost.line:
            marks.append(_arrow(lost.line[0], "green", "loss.best", BEFORE, 0))
        if lost.reply and after.san(chess.Move.from_uci(lost.reply)) in sentence:
            marks.append(_arrow(lost.reply, "red", "loss.reply", AFTER, 0))
        if lost.square and lost.piece and PIECE_NAMES[lost.piece] in sentence:
            marks.append(_square(lost.square, "loss.piece", AFTER, 0, lost.piece, not after.turn))
        for sq, letter in lost.also:                  # SHIP-2 S2: what the winning move hits and takes next, on the board after it
            pos, at = (BEFORE, 1) if lost.form == "missed" else (AFTER, 0)
            if sq != lost.square:
                marks.append(_square(sq, "loss.also", pos, at, letter, not after.turn if lost.form != "missed" else after.turn))
        line = list(lost.line[:LOSS_LINE]) if len(lost.line) >= 2 else None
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
    # EXPLAIN-2 D: what the sentence rests on, grouped by source type ("Why?"): only what it already used
    out["why"] = why_of(source, row, sentence, card_line, marks, depth, f=f if source == "rules" else None,
                        proven=full.proven if source == "engine_line" else None, notes=full.notes, grey=grey,
                        nxt=rows.get(ply + 1))
    return out


def _brilliant_card(row: Mapping, w, depth: int | None) -> dict:
    """SHIP-2 F: a brilliant by M or X (`explain_brilliant.Why`): the piece left hanging (or given up) and the mating move, on the move's own board."""
    fen, played = row["fen_before"], row["played_uci"]
    after = chess.Board(fen)
    after.push_uci(played)
    marks = [_square(w.square, "brilliant.hanging", AFTER, 0, w.piece, not after.turn)]
    marks.append(_arrow(w.mate, "green", "brilliant.mate", AFTER, 0) if w.mate else _arrow(w.capture, "red", "brilliant.capture", AFTER, 0))
    marks = _keep_true(marks, fen, played, AFTER, None)
    line = list(w.line)
    card_line = {"root": AFTER, "startFen": after.fen(), "ucis": line, "sans": _sans(after.fen(), line), "depth": depth, "label": "Show the line"} if line else None
    name = PIECE_NAMES[w.piece]
    items = [("board", {"text": f"The {name} on {w.square}, which {after.san(chess.Move.from_uci(w.capture))} can take", "squares": [w.square]}),
             ("game", {"text": f"Played: {chess.Board(fen).san(chess.Move.from_uci(played))}"}),
             ("inference", {"text": "Rule: a brilliant move leaves a piece to be taken, and taking it fails"})]
    if card_line:
        items.insert(1, ("engine", _line_item(card_line, depth)))
    return {"source": "brilliant", "sentence": w.text, "grey": None, "marks": marks, "line": card_line, "fen": fen,
            "why": {"certainty": CERTAINTY["engine"], "groups": _groups(items)}}


def _allowed_card(rows: Mapping[int, Mapping], ply: int, *, depth: int | None, record) -> dict | None:
    """EXPLAIN-3 C, behind EXPLAIN_SETUP: an error move with no other card that completed a real tactic for the other side
    (the record's "allowed by", which names the tactic): "This allowed White's fork Nc7+, which wins the rook." Its line is the
    tactic's, from the position after the move when it starts there; its one mark the tactic's first move (red: the threat)."""
    from zugzwang.core import explain_setup as W
    if record is None:
        return None
    ideas = {i.key: i for i in getattr(record, "ideas", [])}
    row = rows[ply]
    fen, played = row["fen_before"], row["played_uci"]
    after = chess.Board(fen)
    after.push_uci(played)
    for e in getattr(record, "events", []):
        if e.kind != "SET_UP" or e.ply != ply or e.actor != "allowed_by" or not e.completes:
            continue
        idea = ideas.get(e.idea)
        if idea is None or not (idea.source or {}).get("tactic"):
            continue
        sentence = W.setup_sentence(e, idea)
        line, line_fen = list(idea.line), idea.fen
        start = (idea.source or {}).get("start") or {}
        if start.get("kind") == "line" and start.get("line"):
            line, line_fen = list(start["line"]), start.get("fen") or idea.fen
        same = chess.Board(line_fen).board_fen() == after.board_fen()
        marks = [_arrow(line[0], "red", "tactic.key", AFTER, 0)] if same and line else []
        if same and line:
            m = re.search(r"which wins the (\w+)\.$", sentence)
            # the line the sentence reads the won piece from (explain_setup._gain_words: the start's line, or the idea's line
            # and its follow-up)
            full = list(start["line"]) if start.get("kind") == "line" and start.get("line") else \
                list(idea.line) + list(getattr(idea, "follow_up", None) or [])
            marks += _tactic_hits(after, line[0], (idea.source or {}).get("tactic") or {}, m.group(1) if m else None, full)
        marks = _keep_true(marks, fen, played, AFTER, line if same else None)
        card_line = ({"root": AFTER, "startFen": after.fen(), "ucis": line, "sans": _sans(after.fen(), line), "depth": depth,
                      "label": "Show the tactic"} if same and line else None)
        items = [("board", {"text": W.what_changed(e, idea).capitalize()}),
                 ("engine", {"text": f"The tactic's line{f' at depth {depth}' if depth else ''}: "
                                     f"{' '.join(_sans(after.fen() if same else line_fen, line))}",
                             **({"line": True} if card_line else {})}),
                 ("game", {"text": f"Played: {chess.Board(fen).san(chess.Move.from_uci(played))}"}),
                 ("inference", {"text": "The event record's set-up: this move completed it, and the tactic was not there "
                                        "before it (a fork, pin, skewer, discovered attack or mate, as the board shows it)"})]
        return {"source": "allowed_by", "sentence": sentence, "grey": None, "marks": marks, "line": card_line, "fen": fen,
                "certainty": "board+game+engine", "why": {"certainty": CERTAINTY["board+game+engine"], "groups": _groups(items)}}
    return None


def _tactic_hits(board: chess.Board, key: str, tac: Mapping, wins: str | None = None,
                 line: list[str] | None = None) -> list[dict]:
    """EXPLAIN-4 D (his R5: "show what it's threatening"; R11: "arrows for the rook and knight"): after the tactic's first move
    (the card line's step 1), an arrow from the tactic's piece to each piece the record names it hitting (tactic["targets"]):
    the piece that moved where it hits the target, else the piece whose line the move opened (a discovered attack), else
    another of the side's pieces that hits it (a pin's pinner); through the front piece only for a skewer's or a pin's piece
    behind (`xray`). Checker D (round 1): also the moving piece's own check on the king, and an arrow to the piece the sentence
    says is won (`wins`, "rook") from the tactic's piece that hits it, where no target is a piece of that kind (a discovered
    check whose moving piece takes the rook); round 2: only to the piece of that kind the card's `line` then takes (followed
    through the other side's moves), never to another of its kind."""
    b1 = board.copy(stack=False)
    k = chess.Move.from_uci(key)
    if k not in b1.legal_moves:
        return []
    side = b1.turn
    b1.push(k)
    xray_ok = tac.get("kind") in ("skewer", "pin")
    out: list[dict] = []
    done: set[int] = set()

    def first_hit(ts: int, cands: list[int]) -> tuple[int, bool] | None:
        for s in cands:
            if _attacks(b1, s, ts, False):
                return s, True
            if xray_ok and b1.piece_type_at(s) in (chess.BISHOP, chess.ROOK, chess.QUEEN) and _attacks(b1, s, ts, True):
                return s, False
        return None

    def ordered(ts: int) -> list[int]:
        own = [s for s in chess.SQUARES if b1.piece_at(s) is not None and b1.piece_at(s).color == side]
        opened = [s for s in own if s != k.to_square and k.from_square in chess.SquareSet.between(s, ts)]
        return [k.to_square] + opened + [s for s in own if s != k.to_square and s not in opened]

    for i, t in enumerate(tac.get("targets") or []):
        ts = chess.parse_square(t)
        tp = b1.piece_at(ts)
        if tp is None or tp.color == side:
            continue
        hit = first_hit(ts, ordered(ts))
        if hit is not None:
            s, direct = hit
            out.append(_attack(chess.square_name(s), t, f"tactic.targets[{i}]", AFTER, 1,
                               king=tp.piece_type == chess.KING and direct, xray=not direct))
            done.add(ts)
    # the moving piece's own check
    king = b1.king(not side)
    if king is not None and king not in done and king in b1.attacks(k.to_square):
        out.append(_attack(chess.square_name(k.to_square), chess.square_name(king), "tactic.key (check)", AFTER, 1, king=True))
        done.add(king)
    # the piece the sentence says is won, where no target names it
    names = {"pawn": chess.PAWN, "knight": chess.KNIGHT, "bishop": chess.BISHOP, "rook": chess.ROOK, "queen": chess.QUEEN}
    pt = names.get(wins or "")
    if pt is not None and any(b1.piece_type_at(chess.parse_square(t)) == pt for t in tac.get("targets") or []):
        pt = None                       # a target already is the piece the sentence names
    taken = _taken_square(b1, list(line or [])[1:], pt, side) if pt is not None else None
    if pt is not None and taken is not None:
        for ts in [taken]:
            if ts in done:
                continue
            hit = first_hit(ts, [k.to_square] + [s for s in chess.SQUARES if s != k.to_square and b1.piece_at(s) is not None
                                                and b1.piece_at(s).color == side
                                                and k.from_square in chess.SquareSet.between(s, ts)])
            if hit is not None and hit[1]:
                out.append(_attack(chess.square_name(hit[0]), chess.square_name(ts), "tactic.wins", AFTER, 1))
                done.add(ts)
    return out

def _taken_square(b1: chess.Board, rest: list[str], pt: int, side: bool) -> int | None:
    """Where the piece of kind *pt* that *side* takes first in *rest* (the line after the tactic's first move, from *b1*) stands
    on *b1* (followed back through the other side's moves of it), or None."""
    b = b1.copy(stack=False)
    where = {s: s for s in b.pieces(pt, not side)}          # square now -> square on b1
    for u in rest:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            return None
        if b.turn != side and m.from_square in where:
            where[m.to_square] = where.pop(m.from_square)
        elif b.turn == side and b.is_capture(m) and m.to_square in where:
            return where[m.to_square]
        b.push(m)
    return None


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
        # EXPLAIN-4 D: a stopped threat's arrows are checked on the board before the move, where the threat stood
        b = chess.Board(fen) if m.get("stood") == BEFORE else mark_board(fen, played, root, line, m["position"], m["step"])
        if b is not None and true_on(m, b, mover):
            out.append(m)
    return out


def _idea_card(rows: Mapping[int, Mapping], ply: int, *, depth: int | None, final_lines, record) -> dict | None:
    """EXPLAIN-2 C: a good-or-better move with no card today, explained by its idea (core/explain_ideas.py), behind
    EXPLAIN_IDEAS. Its marks: a trapped piece's square on the move's own board; a piece the line takes, on the board where
    the capture is the next move. Its line: the proof's, played from after the move (it starts with the move played)."""
    from zugzwang.core.explain_ideas import good_move
    g = good_move(rows, ply, depth=depth, final_lines=final_lines, record=record, setup=EXPLAIN_SETUP)
    if g is None:
        return None
    row = rows[ply]
    fen, played = row["fen_before"], row["played_uci"]
    marks: list[dict] = []
    line: list[str] | None = None
    root, start = AFTER, fen
    if g.rule in ("good_mates", "good_wins", "good_traps") and g.line and g.line[0] == played:
        for t in g.took:
            if PIECE_NAMES[t["piece"]] in g.text:
                marks.append(_square(t["square"], f"took[{t['index']}]", BEFORE, t["index"], t["piece"],
                                     t["colour"] == "white"))
        if g.rule == "good_traps" and g.squares:
            t = g.took[0]
            marks.append(_square(g.squares[0], "trapped", AFTER, 0, t["piece"], t["colour"] == "white"))
        marks, line, root, start = _after_played(marks, list(g.line), fen, played)
    if g.rule == "good_parries":
        # EXPLAIN-4 D (his M4: "the bishop and queen both threatening b2"; M10: "bishop threatening knight"): the threat's
        # attackers, each to its target, as the threat stood before the move, in the threat's style
        for i, a in enumerate(g.attackers):
            marks.append(_attack(a["from"], a["to"], f"attackers[{i}]", AFTER, 0, stood=BEFORE))
    marks = _keep_true(marks, fen, played, root, line)
    card_line = None
    if line:
        label = "Show the tactic" if g.rule == "good_traps" or any(w in g.text for w in (" fork ", " pin ", " skewer ",
                                                                                           " discovered attack "))\
            else "Show the line"
        card_line = {"root": root, "startFen": start, "ucis": line, "sans": _sans(start, line), "depth": depth,
                     "label": label}
    return {"source": g.rule, "sentence": g.text, "grey": None, "marks": marks, "line": card_line, "fen": fen,
            "certainty": g.certainty, "evidence": g.evidence,
            "why": why_of_idea(g, row, card_line, depth)}


# ── EXPLAIN-2 D: the evidence trail ("Why?"; EXPLANATIONS.md "EXPLAIN-2", D) ─────────────────────────────────────────
# Every card sentence opens to what it rests on, grouped by source type: board (squares, drawn on the board), engine (the
# line with its depth, played into the move list as the card's line is), game (the moves played), inference (the rule and
# its checks). Nothing new is claimed: every item is a field the sentence already used. Fixed words only.

#: The certainty word per kind of proof.
CERTAINTY = {
    "board": "Seen on the board: every legal reply was checked.",
    "see": "Counted on the board: the exchanges on that square.",
    "engine": "From the engine's line at this move.",
    "proven": "Proven from the engine's line: every move up to the gain is a check, a capture or a promotion.",
    "lines": "From the engine's lines at this move.",
    "board+engine": "Seen on the board, and the engine's line then takes it.",
    "inference": "From the engine's search as if this side had passed: a threat, not a forced line.",
    "board+game+engine": "Read from the boards before and after the move, and the engine's line.",
}
GROUP_ORDER = ("board", "engine", "game", "inference")
RULE_WORDS = {
    "hangs_piece": "a piece left where it can be taken", "missed_material": "material the best move would have won",
    "missed_mate": "a mate the best move had", "walks_into_mate": "a mate the move allows",
    "best_saves_piece": "the best move saves a piece", "best_defends_piece": "the best move defends a piece",
    "ignored_threat": "a threat left unanswered", "fork": "a fork", "skewer": "a skewer", "pin": "a pin",
    "discovered_attack": "a discovered attack", "trapped_piece": "a trapped piece",
}


def _san_of(fen: str, uci: str) -> str:
    try:
        return chess.Board(fen).san(chess.Move.from_uci(uci))
    except (ValueError, AssertionError):
        return uci


def _line_item(card_line: dict | None, depth: int | None) -> dict | None:
    if not card_line:
        return None
    sans = " ".join(card_line["sans"][:8]) + (" …" if len(card_line["sans"]) > 8 else "")
    if len(card_line["sans"]) == 1:
        return {"text": f"The engine's best move{f' at depth {depth}' if depth else ''}: {sans}", "line": True}
    return {"text": f"The engine's line{f' at depth {depth}' if depth else ''}: {sans}", "line": True}


def _groups(items: list[tuple[str, dict]]) -> list[dict]:
    out: dict[str, list[dict]] = {}
    for kind, it in items:
        if it is not None and it.get("text"):
            out.setdefault(kind, []).append(it)
    return [{"type": k, "items": out[k]} for k in GROUP_ORDER if k in out]


def _on_after(fen: str, played: str, sq: str, letter: str, colour: str | None = None) -> bool:
    """The named piece stands on *sq* on the move's own board (the position after the move), where "Why?" draws it."""
    b = chess.Board(fen)
    b.push_uci(played)
    pc = b.piece_at(chess.parse_square(sq))
    return pc is not None and pc.symbol().upper() == letter and (colour is None or ("white" if pc.color else "black") == colour)


def _score_item(row: Mapping, after: bool, depth: int | None) -> dict | None:
    """The stored score a sentence rests on, with its depth: the search before the move (a better move's mate), or the
    played move's own score (a mate it allows)."""
    cp, mate = (row.get("score_after_cp"), row.get("score_after_mate")) if after else \
        (row.get("score_before_cp"), row.get("score_before_mate"))
    if cp is None and mate is None:
        return None
    mover = chess.Board(row["fen_before"]).turn
    if mate is not None:
        # the stored score is the mover's view: positive, the mover mates; negative, the mover is mated (checker D, round 2)
        who = mover if mate > 0 else not mover
        sc = f"{'White' if who == chess.WHITE else 'Black'} mates in {abs(mate)}"
    else:
        sc = f"{cp / 100:+.2f} for {'White' if mover == chess.WHITE else 'Black'}"
    when = "after the move played" if after else "before the move"
    return {"text": f"The engine's score {when}{f' at depth {depth}' if depth else ''}: {sc}"}


def why_of(source: str, row: Mapping, sentence: str, card_line: dict | None, marks: list[dict], depth: int | None, *,
           f=None, proven=None, notes=None, grey: str | None = None, nxt: Mapping | None = None) -> dict:
    """The "Why?" of one card sentence: {certainty, groups: [{type, items: [{text, squares?, line?}]}]}. A board item's
    squares are given only where the named piece stands there on the move's own board, where they are drawn (checker D,
    round 1); otherwise the item is text only."""
    fen, played = row["fen_before"], row["played_uci"]
    items: list[tuple[str, dict]] = []
    certainty = "engine"
    if source == "rules" and f is not None:
        certainty = {"board": "board", "see": "see"}.get(getattr(f, "basis", ""), "engine")
        plain = f.kind == "discovered_attack" and f.pattern == PATTERN_DISCOVERED_CHECK and f.check is not None
        for p in f.pieces:
            if p.piece == "K":
                continue
            # the card's own naming rule (_rule_marks): the piece on its square, or by name in a plain discovered check
            if f"{PIECE_NAMES[p.piece]} on {p.square}" in sentence or (plain and PIECE_NAMES[p.piece] in sentence):
                it = {"text": f"The {PIECE_NAMES[p.piece]} on {p.square}"}
                if _on_after(fen, played, p.square, p.piece, p.color):
                    it["squares"] = [p.square]
                items.append(("board", it))
        a = f.about
        if a is not None and a.uci and a.san and a.san in sentence and a.uci != played:
            # a better move is on the board before the move, not the move's own: text only
            items.append(("board", {"text": f"{a.san}: {a.uci[:2]} to {a.uci[2:4]}, from the position before the move"}))
        ref = f.moves.get("refutation")
        if ref is not None and ref.san in sentence:
            items.append(("engine", {"text": f"The engine's reply at the next move: {ref.san}"}))
        if card_line:
            items.append(("engine", _line_item(card_line, depth)))
        elif getattr(f, "basis", "") == "engine":
            items.append(("engine", _score_item(row, getattr(f, "subject", "") == "played", depth)))
        items.append(("inference", {"text": f"Rule: {RULE_WORDS.get(f.kind, f.kind.replace('_', ' '))}"}))
    elif source == "engine_line" and proven is not None:
        certainty = "proven"
        if card_line:
            items.append(("engine", _line_item(card_line, depth)))
        else:
            pl = list(proven.proof.line)
            sans = _sans(proven.proof.start_fen, pl) if pl else []
            items.append(("engine", {"text": f"The engine's line{f' at depth {depth}' if depth else ''}: "
                                             f"{' '.join(sans) if sans else '(none stored)'}"}))
        for m in marks:
            if m["kind"] == "square" and "took" in m["field"]:
                it = {"text": f"The {PIECE_NAMES[m['piece']]} on {m['sq']}, which the line takes"}
                if _on_after(fen, played, m["sq"], m["piece"], m.get("pieceColor")):
                    it["squares"] = [m["sq"]]
                items.append(("board", it))
        mech = (notes or {}).get("mechanism") if isinstance(notes, Mapping) else None
        items.append(("inference", {"text": "Gate P: the claim stands only where the line forces the gain and the "
                                            "position was not already decided"}))
        if mech:
            items.append(("inference", {"text": f"The tactic named from the line itself: {str(mech).replace('_', ' ')}"}))
    elif source == "loss":
        for m in marks:
            if m["kind"] == "square":
                items.append(("board", {"text": f"The {PIECE_NAMES[m['piece']]} on {m['sq']}, which the reply takes", "squares": [m["sq"]]}))
        lost = (notes or {}).get("loss")
        items.append(("engine", _line_item(card_line, depth) if card_line else
                      {"text": f"The engine's move: {_sans(fen if lost.form == 'missed' else _after_fen(row), lost.line[:1])[0]}" if lost is not None and lost.line else "The stored search after the move"}))
        items.append(("inference", {"text": "Rule: the reply mates by force" if lost is not None and lost.form == "mate" else
                                            "Rule: what the engine's line has won once its captures are over" if lost is not None and lost.form in ("settled", "missed") else
                                            "Rule: the reply takes the piece at once, and the engine's line never wins enough back"}))
    elif source in ("only_move", "avoids_mate"):
        certainty = "lines"
        lines = row.get("lines") or []
        for ln in lines[:2]:
            u = ln.get("uci")
            u0 = (u[0] if isinstance(u, list) else str(u).split()[0]) if u else None
            if u0:
                sc = (f"mate in {abs(ln['mate'])}" if ln.get("mate") is not None
                      else f"{(ln.get('cp') or 0) / 100:+.2f}")
                items.append(("engine", {"text": f"{_san_of(fen, u0)}: {sc}{f' (depth {depth})' if depth else ''}"}))
        items.append(("engine", _line_item(card_line, depth)))
    items.append(("game", {"text": f"Played: {_san_of(fen, played)}"}))
    if grey and nxt is not None:
        items.append(("engine", {"text": f"What the move played got, from the engine's line after it: "
                                         f"{_san_of(fen, played)} {' '.join(_sans_safe(fen, played, nxt))}"}))
    return {"certainty": CERTAINTY[certainty], "groups": _groups(items)}


def _sans_safe(fen: str, played: str, nxt: Mapping) -> list[str]:
    b = chess.Board(fen)
    b.push_uci(played)
    out = []
    for u in _pv(nxt)[:5]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(b.san(m))
        b.push(m)
    return out


def why_of_idea(g, row: Mapping, card_line: dict | None, depth: int | None) -> dict:
    """The "Why?" of an EXPLAIN-2 C sentence, from its own evidence items."""
    items: list[tuple[str, dict]] = []
    for e in g.evidence:
        t = e.get("type")
        if t == "BOARD":
            # a trapped piece's square is the move's own board's; its flight squares are text only (checker D, round 1)
            sq = [s for s in e.get("squares", [])[:1] if chess.Board(e["fen"]).piece_at(chess.parse_square(s)) is not None] \
                if e.get("fen") == _after_fen(row) else []
            items.append(("board", {"text": e.get("fact", ""), **({"squares": sq} if sq else {})}))
        elif t == "ENGINE":
            if card_line and e.get("line") and e["line"][:1] == [row["played_uci"]]:
                items.append(("engine", _line_item(card_line, depth)))
            elif e.get("line"):
                start = e.get("fen") or row["fen_before"]
                b = chess.Board(start)
                sans = []
                for u in e["line"][:8]:
                    m = chess.Move.from_uci(u)
                    if m not in b.legal_moves:
                        break
                    sans.append(b.san(m))
                    b.push(m)
                items.append(("engine", {"text": f"{e.get('what', 'The engine line')}"
                                                 f"{f' (depth {e.get("depth")})' if e.get('depth') else ''}: "
                                                 f"{' '.join(sans)}"}))
        elif t == "GAME":
            items.append(("game", {"text": "Played: " + _san_of(row["fen_before"], row["played_uci"])}))
        elif t == "INFERENCE":
            items.append(("inference", {"text": f"Rule: {e.get('rule', '')}"}))
    if not any(k == "game" for k, _ in items):
        items.append(("game", {"text": "Played: " + _san_of(row["fen_before"], row["played_uci"])}))
    return {"certainty": CERTAINTY.get(g.certainty, CERTAINTY["engine"]), "groups": _groups(items)}


def _after_fen(row: Mapping) -> str:
    b = chess.Board(row["fen_before"])
    b.push_uci(row["played_uci"])
    return b.fen()
