"""
Labelling a game's plies from their stored rows — classifier version 3 (CLASSIFICATION.md).

`classify()` judges one move from numbers. Since version 3 the numbers it is given are not
all the move's own: the score of the position a move created is the **depth-14** search of
that position, which is stored as ply N+1's before-search (or the run's final lines on the
last ply), not the shallower after-move search the analysis loop runs (owner ruling 1,
2026-11-11, FIXPLAN CLS-V3-1). So a label is a function of a ply *and its neighbours*, and
it lives here, where the game is in view, rather than in the per-ply analysis loop.

Everything here reads stored data only: the rows, the run's final lines and the FEN. No
engine. The same rows always give the same labels, which is what lets the relabel
machinery re-derive the corpus and a recompute pass return 0.

The after-move search is kept, as the row's `after_search_*`: the game report's second,
conservative swing estimate reads it (owner ruling 10), and nothing else does.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import replace
from typing import Callable, Iterator, Sequence

import chess

from .. import config as C
from . import classification as K
from . import pv_reading as P
from .classification import (MISS_DECIDED_MATE_MAX, MISS_MIN_MATERIAL, WPL_EXCELLENT, WPL_GREAT_GAP,
                             PlyScore, WP_CP_CLAMP, _can_be_great, book_holds, classify,
                             game_accuracy, win_prob, wpl)
from .database import MoveAnalysis
from .explain import _VALUE, _holds_after_reply, _immediate_gain, explain_ply, see
from .explain_text import capture_is_an_error
from .findings import ProvenClaim

def _neg(cp: int | None, mate: int | None) -> tuple[int | None, int | None]:
    return (-cp if cp is not None else None, -mate if mate is not None else None)


def _scored(cp: int | None, mate: int | None) -> bool:
    return cp is not None or mate is not None


def search_after(ma: MoveAnalysis) -> tuple[int | None, int | None]:
    """The after-move search as the analysis loop ran it (depth `max(d−4, 10)`, MultiPV 1).

    A row labelled before version 3 has it only in `score_after_*`, which is where every
    version-2 row stored it; from version 3 on it is `after_search_*`."""
    if _scored(ma.after_search_cp, ma.after_search_mate):
        return ma.after_search_cp, ma.after_search_mate
    return ma.score_after_cp, ma.score_after_mate


def after_score(
    plies: Sequence[MoveAnalysis], i: int, final_lines: Sequence[dict] | None,
) -> tuple[int | None, int | None, str]:
    """The score, from the mover's side, of the position ply *i*'s move created, and where
    it came from: `next` (ply i+1's stored before-search, negated), `final` (the run's
    final lines, last ply), `terminal` (the game ended on the board: mate 0 for a
    checkmate, 0 cp for a stalemate or a dead position), or `search` (no deeper search is
    stored — an unscored next ply, or a last ply with no final lines — so the after-move
    search stands in)."""
    ma = plies[i]
    if i + 1 < len(plies):
        nxt = plies[i + 1]
        if _scored(nxt.score_before_cp, nxt.score_before_mate):
            cp, mate = _neg(nxt.score_before_cp, nxt.score_before_mate)
            if mate != 0:   # a mated side has no next ply; guard the impossible
                return cp, mate, "next"
    else:
        lines = [ln for ln in (final_lines or ()) if ln]
        if lines and _scored(lines[0].get("cp"), lines[0].get("mate")):
            cp, mate = _neg(lines[0].get("cp"), lines[0].get("mate"))
            if mate != 0:
                return cp, mate, "final"
        board = chess.Board(ma.fen_before)
        board.push(chess.Move.from_uci(ma.played_uci))
        if board.is_checkmate():
            return None, 0, "terminal"
        if board.is_game_over():
            return 0, None, "terminal"
    cp, mate = search_after(ma)
    return cp, mate, "search"


def refutation(plies: Sequence[MoveAnalysis], i: int,
               final_lines: Sequence[dict] | None) -> list[str]:
    """The engine's line after ply *i*'s move: ply i+1's stored best line, or the final
    position's on the last ply (ARCH-0.1-N1)."""
    if i + 1 < len(plies):
        return (plies[i + 1].pv_uci or "").split()
    lines = [ln for ln in (final_lines or ()) if ln and ln.get("uci")]
    return list(lines[0]["uci"]) if lines else []


def missed_win(ma: MoveAnalysis, refut: Sequence[str], a_cp: int | None,
               a_mate: int | None) -> str | None:
    """Why ply *ma* missed a win, or None — the event a `miss` needs (rulings 4 and 7).

    - "line_mates" / "line_wins_material": gate P, on the depth-14 pair, proves the best
      move mates or wins a piece or more (`MISS_MIN_MATERIAL`) by force against what the
      played move keeps — a `ProvenClaim` about the best move, the claim the callout
      states ("X would have won … by force"). Gate P declines in a decided position.
    - "decided_mate": the position was decided (`PV_DECIDED_MIN`) with a mate in
      `MISS_DECIDED_MATE_MAX` or fewer for the mover, the stored best line plays it out
      by force, and the played move has no forced mate left (AUDIT-4: a slower mate
      misses nothing).

    The other conditions — played ≠ best, the mover at least level afterwards — are
    `classify`'s."""
    if not ma.best_uci or ma.best_uci == ma.played_uci:
        return None
    rd = P.read_ply(ma.fen_before, ma.played_uci, (ma.pv_uci or "").split(), list(refut))
    if rd is None:
        return None
    # F1's measure of what is kept, the one every sentence uses (H3, owner 2026-11-13,
    # fourth round; classifier version 4): labelling no longer keeps the pre-F1 measure.
    g = P.gate_check(ma.fen_before, rd, score_before_cp=ma.score_before_cp,
                     score_before_mate=ma.score_before_mate, score_after_cp=a_cp,
                     score_after_mate=a_mate)
    c = g.result
    if isinstance(c, ProvenClaim) and c.subject == "best" and (
            c.kind == "line_mates" or (c.material or 0.0) >= MISS_MIN_MATERIAL):
        return c.kind
    m = ma.score_before_mate
    if (m is not None and 0 < m <= MISS_DECIDED_MATE_MAX
            and win_prob(ma.score_before_cp, m) >= C.PV_DECIDED_MIN
            and rd.mate_for and P.forcing_to_hold(rd.best)
            and not (a_mate is not None and a_mate > 0)):
        return "decided_mate"
    return None


def captured_on_next_move(fen_before: str, first_uci: str, later_fen: str | None,
                          later_uci: str | None) -> bool:
    """Whether the capture *first_uci* (a best line's first move, from *fen_before*) was made
    on the mover's next move in the game: the move from *later_fen* (two plies on) captures
    the same piece, on the same square. The board test behind AUDIT-Q2 (the card's silence,
    `compose.taken_next_move`) and J1 (the label's)."""
    if not later_fen or not later_uci:
        return False
    board = chess.Board(fen_before)
    first = chess.Move.from_uci(first_uci)
    if first not in board.legal_moves or not board.is_capture(first):
        return False
    target = first.to_square
    victim = board.piece_at(target)
    later = chess.Board(later_fen)
    move = chess.Move.from_uci(later_uci)
    return (victim is not None and later.piece_at(target) == victim
            and move.to_square == target and later.is_capture(move))


def delayed_not_missed(plies: Sequence[MoveAnalysis], i: int,
                       final_lines: Sequence[dict] | None, a_cp: int | None,
                       a_mate: int | None) -> bool:
    """Owner ruling J1 (2026-11-13, fifth round; FIXPLAN CLS-J1): a move is not `miss` when
    the player captured that same piece, on that square, on their next move — AUDIT-Q2's
    shape, "not missed, only delayed". The claim read is the one the card reads (gate P on
    the depth-14 pair, F1's measure): a `ProvenClaim` about the best move whose first move
    is a capture, and ply *i*+2's played move takes the same piece on the same square. The
    ply then falls through to its label by cost.

    It needs ply *i*+2's position and move only, so the analysis loop labels two plies
    behind (`analysis.analyze_game_plies`).

    **K1 (owner, 2026-11-14, sixth round; FIXPLAN CLS-K1): only a material event.** The claim
    must be `line_wins_material`; a best move that mates is never "only delayed" — taking
    the pawn the mate began with is not the mate (the case: CLASSIFICATION.md "sixth round
    — K1"). `label_ply` also keeps a forfeited mate in one and a decided-mate miss out of
    J1."""
    ma = plies[i]
    if i + 2 >= len(plies) or not ma.best_uci or ma.best_uci == ma.played_uci:
        return False
    rd = P.read_ply(ma.fen_before, ma.played_uci, (ma.pv_uci or "").split(),
                    refutation(plies, i, final_lines))
    if rd is None:
        return False
    c = P.gate_check(ma.fen_before, rd, score_before_cp=ma.score_before_cp,
                     score_before_mate=ma.score_before_mate, score_after_cp=a_cp,
                     score_after_mate=a_mate).result
    if not isinstance(c, ProvenClaim) or c.subject != "best" or not c.proof.line:
        return False
    if c.kind != "line_wins_material":
        return False            # K1: a missed mate is not delayed by taking its first capture
    later = plies[i + 2]
    return captured_on_next_move(ma.fen_before, c.proof.line[0], later.fen_before,
                                 later.played_uci)


# ── great: the obvious strata (CLASSIFICATION.md D, owner ruling 8) ──────────

def net_on_landing(board: chess.Board, move: chess.Move) -> float:
    """What *move* takes, less the opponent's best capture back on its landing square
    (`see`, if worth making): BRILLIANT.md's B3 measure. Negative is a sacrifice."""
    gain = _immediate_gain(board, move)
    after = board.copy(stack=False)
    after.push(move)
    back = [see(after, m) for m in after.legal_moves if m.to_square == move.to_square]
    return gain - max(0.0, max(back) if back else 0.0)


def _en_prise(board: chess.Board, side: bool) -> set[int]:
    """`side`'s pieces the side to move in *board* can take for a pawn or more by SEE."""
    out = set()
    for m in board.legal_moves:
        if not board.is_capture(m) or board.is_en_passant(m):
            continue
        p = board.piece_at(m.to_square)
        if p is not None and p.color == side and p.piece_type != chess.KING and see(board, m) >= 1.0:
            out.add(m.to_square)
    return out


def obvious_strata(plies: Sequence[MoveAnalysis], i: int, uci: str | None = None) -> list[str]:
    """The strata in which ply *i*'s move is an obvious find, from the board alone
    (CLASSIFICATION.md D: 90.0 % of version-2 `great` fall in one): it mates, or a mate in
    two or fewer was on the board; it was forced (in check, or three legal moves or
    fewer); it recaptures on the square just captured on; it takes the piece the opponent
    just moved; it is a capture SEE alone shows wins a pawn or more; it saves a piece that
    was en prise; it promotes. D's repertoire stratum is not used: a label depends only on
    its own game (owner ruling R4, 2026-11-11 second round, FIXPLAN CLS-V3-R4).

    *uci* asks about another move from the same position (R2 asks about the best move);
    by default the played one."""
    ma = plies[i]
    board = chess.Board(ma.fen_before)
    move = chess.Move.from_uci(uci or ma.played_uci)
    after = board.copy(stack=False)
    after.push(move)
    out = []
    m = ma.score_before_mate
    if after.is_checkmate() or (m is not None and 0 < m <= 2):
        out.append("mate")
    if board.is_check() or board.legal_moves.count() <= 3:
        out.append("forced")
    capture = board.is_capture(move)
    if capture and i > 0:
        prev = plies[i - 1]
        pm = chess.Move.from_uci(prev.played_uci)
        if pm.to_square == move.to_square:
            if chess.Board(prev.fen_before).is_capture(pm):
                out.append("recapture")
            out.append("takes the piece just moved")
    if capture and see(board, move) >= 1.0:
        out.append("capture SEE wins")
    if not board.is_check():
        null = board.copy(stack=False)
        null.push(chess.Move.null())
        before = _en_prise(null, board.turn)
        now = _en_prise(after, board.turn)
        if any((move.to_square if sq == move.from_square else sq) not in now for sq in before):
            out.append("saves a piece")
    if move.promotion:
        out.append("promotion")
    return out


def only_move_gap(ma: MoveAnalysis) -> bool:
    """The best move is the only one that holds the evaluation: the stored second line is
    `WPL_GREAT_GAP` (0.15) or more worse than the first (the before-search's MultiPV)."""
    if not ma.best_uci or ma.second_best_uci is None:
        return False
    if not _scored(ma.score_before_cp, ma.score_before_mate):
        return False
    return (win_prob(ma.score_before_cp, ma.score_before_mate)
            - win_prob(ma.second_best_cp, ma.second_best_mate)) >= WPL_GREAT_GAP


def hard_only_move(plies: Sequence[MoveAnalysis], i: int) -> bool:
    """Owner ruling T8 (2026-11-12, third round; FIXPLAN CLS-V3-T8): the position's best
    move is a *hard only move* — the only one that holds (`only_move_gap`) and hard to find
    by ruling 8's predicate (`great_hard` asked of the best move: outside every old obvious
    stratum, and a quiet move or a sacrifice). An internal property, not a label (T9: stored
    data cannot measure how hard a move is to find); stored per ply as
    `move_analyses.hard_only_move` so the game report can use it. It drives the
    critical-move miss: owner, "if you find the move, it'd be great, right?" — a missed
    move that would have been ruling 8's `great`."""
    ma = plies[i]
    return only_move_gap(ma) and great_hard(plies, i, ma.best_uci)


def hangs_material(plies: Sequence[MoveAnalysis], i: int, final_lines: Sequence[dict] | None,
                   a_cp: int | None, a_mate: int | None,
                   min_material: float = MISS_MIN_MATERIAL) -> str | None:
    """Whether ply *i*'s played move gives material away — the callout's own loss sentence
    about the played move, decided from stored data without reading any label (owner ruling
    T3, 2026-11-12, third round; FIXPLAN CLS-V3-T3). *min_material* pawns' worth or more
    (`MISS_MIN_MATERIAL`, a piece, is what T3 builds; 1.0 is "any material", measured only).

    - "claim": gate P on the depth-14 pair states a `ProvenClaim` about the *played* move
      that wins material for the opponent ("This allows White to win a knight by force").
    - "hangs_piece": the rule layer's `hangs_piece` finding ("This drops the rook on d4 —
      Rxd4 takes it") for that much, where the capture it names survives the adjacent-ply
      check read from ply N+1's stored lines (the run's final lines on the last ply): it is
      ply N+1's best move, or not an error against its best line. The label-free form of
      `explain_text.next_ply_contradicts`, which reads ply N+1's *label* when the capture
      was played — a label cannot read another label being decided in the same pass."""
    ma = plies[i]
    rd = P.read_ply(ma.fen_before, ma.played_uci, (ma.pv_uci or "").split(),
                    refutation(plies, i, final_lines))
    if rd is not None:
        c = P.gate_check(ma.fen_before, rd, score_before_cp=ma.score_before_cp,
                         score_before_mate=ma.score_before_mate, score_after_cp=a_cp,
                         score_after_mate=a_mate).result   # F1's measure (H3)
        if isinstance(c, ProvenClaim) and c.subject == "played" and \
                c.kind == "line_wins_material" and (c.material or 0.0) >= min_material:
            return "claim"
    # T-HOLD (2026-11-14) changes which piece a sentence may name, not what is lost: T3
    # keeps the set it was ruled on, so no label moves with the wording.
    for f in explain_ply(ma.fen_before, ma.played_uci, best_uci=ma.best_uci,
                         hold_names_piece=False):
        if f.kind != "hangs_piece" or -(f.material or 0.0) < min_material:
            continue
        ref = f.moves.get("refutation")
        if ref is None:
            continue
        if i + 1 < len(plies):
            nxt = plies[i + 1]
            if nxt.best_uci == ref.uci or capture_is_an_error(ref.uci, nxt.lines) is False:
                return "hangs_piece"
        else:
            lines = [ln for ln in (final_lines or ()) if ln and ln.get("uci")]
            if lines and (lines[0]["uci"][0] == ref.uci
                          or capture_is_an_error(ref.uci, lines) is False):
                return "hangs_piece"
    return None


def critical_missed(plies: Sequence[MoveAnalysis], i: int,
                    final_lines: Sequence[dict] | None = None,
                    a_cp: int | None = None, a_mate: int | None = None) -> bool:
    """Owner ruling R2 (2026-11-11, second round; FIXPLAN CLS-V3-R2): the critical move
    missed. Owner: "if it is even, and suddenly you have to spot an extremely ambiguous
    move, i wouldn't say it's a blunder if you don't find it." As narrowed by the third
    round (2026-11-12):

    - T8: the best move is a `hard_only_move` — the only one that holds, outside every old
      obvious stratum, and a quiet move or a sacrifice (R2 as first built asked only the
      strata). So every critical-move miss would have been ruling 8's `great` if played; a
      missed *easy* only move is labelled by cost.
    - T3: the played move does not hang a piece or more (`hangs_material`) — "if you are up
      a knight and blunder your knight, that's a blunder".
    - T2 (the played move costs more than 0.05), the floor (the mover at least
      `MISS_MIN_WP_AFTER` afterwards, R1) and the other miss conditions are `classify`'s.

    An advantage that several moves would have kept (no gap), thrown, is still a blunder by
    cost (ruling 5)."""
    ma = plies[i]
    if not ma.best_uci or ma.best_uci == ma.played_uci:
        return False
    if not hard_only_move(plies, i):
        return False
    return hangs_material(plies, i, final_lines, a_cp, a_mate) is None


def great_candidate(ma: MoveAnalysis, a_cp: int | None, a_mate: int | None) -> bool:
    """Version 2's whole `great` test on the version-3 after-score: the engine's move,
    at least `good` itself, not already lost, and the stored second line `WPL_GREAT_GAP`
    or more worse. Ruling 8 keeps it and adds `great_hard`."""
    if not ma.best_uci or ma.played_uci != ma.best_uci or ma.second_best_uci is None:
        return False
    loss = wpl(ma.score_before_cp, ma.score_before_mate, a_cp, a_mate)
    if not _can_be_great(loss, ma.score_before_cp, ma.score_before_mate):
        return False
    return (win_prob(ma.score_before_cp, ma.score_before_mate)
            - win_prob(ma.second_best_cp, ma.second_best_mate)) >= WPL_GREAT_GAP


def great_hard(plies: Sequence[MoveAnalysis], i: int, uci: str | None = None) -> bool:
    """Ruling 8's H2 test, which no longer makes a label (T7 replaced it): outside every
    obvious stratum, and a quiet move — no capture, no check — or a sacrifice
    (`net_on_landing` < 0). No repertoire stratum (R4). Kept as the "hard" half of
    `hard_only_move` (T8). *uci* asks about another move from the same position; by
    default the played one."""
    if obvious_strata(plies, i, uci):
        return False
    ma = plies[i]
    board = chess.Board(ma.fen_before)
    move = chess.Move.from_uci(uci or ma.played_uci)
    if net_on_landing(board, move) < 0:
        return True
    return not board.is_capture(move) and not board.gives_check(move)


def obvious_recapture(plies: Sequence[MoveAnalysis], i: int) -> bool:
    """Owner ruling T7 (2026-11-12, third round): ply *i*'s move captures on the square the
    opponent just captured on, and no other legal move captured on that square. Where two
    or more pieces could take back, the recapture is a choice and stays eligible for
    `great` — the gap test already says only this one works."""
    if i == 0:
        return False
    ma, prev = plies[i], plies[i - 1]
    board = chess.Board(ma.fen_before)
    move = chess.Move.from_uci(ma.played_uci)
    pm = chess.Move.from_uci(prev.played_uci)
    if not board.is_capture(move) or pm.to_square != move.to_square:
        return False
    if not chess.Board(prev.fen_before).is_capture(pm):
        return False
    takers = [m for m in board.legal_moves
              if m.to_square == move.to_square and board.is_capture(m)]
    # Promotions to different pieces are one recapture, not a choice of capturers.
    return len({m.from_square for m in takers}) <= 1


def great_eligible(plies: Sequence[MoveAnalysis], i: int) -> bool:
    """Owner ruling T7 (2026-11-12, third round; FIXPLAN CLS-V3-T7), replacing ruling 8:
    `great` needs the move not to be an obvious recapture and more than one legal move.
    Owner: "i think the ONLY thing that needed to be removed was obvious recaptures. i
    don't think the move NECESSARILY has to be hard to find" — "two or three legal moves
    where ONLY one is good can be great. saving an attacked piece is good. checks can be
    brought back, but still, if it is the only move." The gap and `_can_be_great` are
    `classify`'s."""
    ma = plies[i]
    if chess.Board(ma.fen_before).legal_moves.count() <= 1:
        return False
    return not obvious_recapture(plies, i)


# ── brilliant: BRILLIANT.md B1–B5 (owner ruling 9) ───────────────────────────

def offers_a_piece(board: chess.Board, move: chess.Move) -> bool:
    """B3, as refined by owner ruling R6 (2026-11-11, second round; FIXPLAN CLS-V3-R6): the
    unit offered on the landing square is a piece, not a pawn. Owner: "it is not really
    'brilliant' to just sacrifice a pawn". A promotion offers the promoted piece."""
    if move.promotion:
        return True
    piece = board.piece_at(move.from_square)
    return piece is not None and piece.piece_type != chess.PAWN


def taking_it_fails_in_line(ma: MoveAnalysis) -> bool:
    """B4b (owner ruling G1, 2026-11-13; BRILLIANT.md "B4b"): B4 read off the stored best line
    (`pv_uci`), for a sacrifice whose refutation is deeper than two plies. Passes when the line
    starts with the move, the opponent's reply in it takes the sacrificed piece on its landing
    square, and from there every one of the mover's moves is a check, capture or promotion
    until the mover's material is back to at least where it stood before the sacrifice (or it
    mates); and from that point the material stays at or above it after each of the mover's
    moves and at the line's settled end (H2)."""
    pv = (ma.pv_uci or "").split()
    if len(pv) < 2 or pv[0] != ma.played_uci:
        return False
    board = chess.Board(ma.fen_before)
    mover = board.turn
    move = chess.Move.from_uci(pv[0])
    line = P.read_line(ma.fen_before, pv, mover, attack_from=0)
    if line.stopped_at is not None and line.stopped_at < 2:
        return False
    reply = line.steps[1]
    if reply.colour == mover or reply.captured is None or \
            reply.to_square != chess.square_name(move.to_square):
        return False
    before = line.balance_start
    back = None
    for s_ in line.steps[2:]:
        if s_.colour == mover:
            if not (s_.captured or s_.check or s_.promotion):
                return False
            if s_.mate:
                return True
            if s_.balance >= before:
                back = s_.index
                break
    if back is None:
        return False
    # H2 (owner, 2026-11-13, fourth round): "stays at or above that" is read after the
    # mover's moves (and at the settled end), as F1 reads claims: a dip by the opponent's
    # capture that the mover's next move wins back is not a failure.
    return (all(s_.balance >= before for s_ in line.steps[back:] if s_.colour == mover)
            and line.settled_end >= before)


def nearly_best_line(ma: MoveAnalysis) -> list[str] | None:
    """W's B1 (owner, 2026-11-19; BRILLIANT.md "W"): the played move's own stored line when it is
    the stored best (`pv_uci`), or the first move of a stored line k >= 2 whose win probability
    is within `BRILLIANT_NEARLY_BEST_WPL` (0.02) of line 1's (that line's moves). None
    otherwise."""
    if not ma.played_uci:
        return None
    if ma.best_uci and ma.played_uci == ma.best_uci:
        return (ma.pv_uci or "").split()
    lines = [ln for ln in ma.lines or () if ln.get("uci")]
    if len(lines) < 2:
        return None
    w0 = win_prob(lines[0].get("cp"), lines[0].get("mate"))
    for ln in lines[1:]:
        if ln["uci"][0] == ma.played_uci:
            if w0 - win_prob(ln.get("cp"), ln.get("mate")) <= C.BRILLIANT_NEARLY_BEST_WPL:
                return list(ln["uci"])
            return None
    return None


def _capture_by_a_pinned_piece(after: chess.Board, capture: chess.Move) -> bool:
    """X1a's test of one capture (BRILLIANT.md "X"): the capturing piece stands alone between
    one of the other side's bishops, rooks or queens (attacking along that line) and its own
    king or a piece of its side worth more than it, and the capture leaves that line. A
    capture by a piece pinned to the king that leaves the line is illegal, so among legal
    captures this is the relative pin; the king is kept for the ruling's wording."""
    frm = capture.from_square
    piece = after.piece_at(frm)
    if piece is None:
        return False
    side, worth = piece.color, _VALUE[piece.piece_type]
    open_ = after.copy(stack=False)
    open_.remove_piece_at(frm)
    for a in after.attackers(not side, frm):
        if after.piece_type_at(a) not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        for x in open_.attacks(a):
            line = chess.between(a, x)
            if not line & chess.BB_SQUARES[frm]:
                continue
            behind = open_.piece_at(x)
            if behind is None or behind.color != side:
                continue
            if behind.piece_type != chess.KING and _VALUE[behind.piece_type] <= worth:
                continue
            if capture.to_square == a or line & chess.BB_SQUARES[capture.to_square]:
                continue        # the capture stays on the line: nothing is unmasked
            return True
    return False


def immune_behind_a_pin(board: chess.Board, move: chess.Move) -> bool:
    """X1a (owner, 2026-11-19, "i approve all"; BRILLIANT.md "X"): after *move*, the other side
    has at least one legal capture on its landing square and every one is made by a pinned
    piece (`_capture_by_a_pinned_piece`) — the piece is immune, not offered. The case is the ruling's 12.Nxb5 (BRILLIANT.md "X"), where axb5 is
    answered by Qxa8."""
    after = board.copy(stack=False)
    after.push(move)
    takes = [m for m in after.legal_moves if m.to_square == move.to_square]
    return bool(takes) and all(_capture_by_a_pinned_piece(after, m) for m in takes)

# ── version 9 (BRIL-1, owner 2026-11-25; BRILLIANT.md "BRIL-1") ──────────────

def _forker_threat(null: chess.Board, square: int) -> float:
    """The loss the piece on *square* threatens that the mover cannot avoid by moving one piece
    away: the second-largest SEE gain among its captures in *null* (the mover's turn passed).
    A piece attacking a single unit threatens nothing unavoidable (the unit can move or be
    defended); a fork's two targets cannot both move."""
    gains = sorted((see(null, m) for m in null.legal_moves
                    if m.from_square == square and null.is_capture(m)), reverse=True)
    return gains[1] if len(gains) >= 2 and gains[1] >= 1.0 else 0.0


def captures_the_forker(board: chess.Board, move: chess.Move) -> bool:
    """D2 (owner, 2026-11-25, BRIL-1; classifier version 9): the move captures the piece that was
    threatening at least what the move gives up (`-net_on_landing`), so the alternatives lose
    at least as much. "Threatening" is read as a threat the mover could not avoid by moving the
    threatened piece away (`_forker_threat`: a fork); BRILLIANT.md "BRIL-1 as built". Not in
    check (a null move is not legal there)."""
    if board.is_check() or not board.is_capture(move) or board.is_en_passant(move):
        return False
    gives_up = -net_on_landing(board, move)
    if gives_up <= 0:
        return False
    null = board.copy(stack=False)
    null.push(chess.Move.null())
    return _forker_threat(null, move.to_square) >= gives_up


def bound_win_prob(cp: int | None, mate: int | None, rating: int | None) -> float:
    """BR-A + BR-C (BRIL-1; switch `BRILLIANT_RATING_BOUNDS`, on since version 10, BRIL-2): the win probability the
    brilliant bounds (0.90, 0.30) are judged on. With the switch on, a centipawn score and a
    rating inside a row of `BRILLIANT_RATING_CURVE` read that row's fitted curve; anything else
    (switch off, no rating, outside the fitted range, a mate) reads `win_prob`, the current
    curve. Never used for a label's cost or for accuracy."""
    if not C.BRILLIANT_RATING_BOUNDS or rating is None or mate is not None or cp is None:
        return win_prob(cp, mate)
    for lo, hi, k in C.BRILLIANT_RATING_CURVE:
        if lo <= rating <= hi:
            x = max(-WP_CP_CLAMP, min(WP_CP_CLAMP, cp))
            return 1.0 / (1.0 + math.exp(-k * x))
    return win_prob(cp, mate)


def ratings_from_pgn(pgn: str | None) -> tuple[int | None, int | None]:
    """(White's, Black's) rating from the PGN's WhiteElo / BlackElo headers; None where absent."""
    out: list[int | None] = []
    for tag in ("WhiteElo", "BlackElo"):
        m = re.search(r'^\[' + tag + r' "(\d+)"\]', pgn or "", re.M)
        out.append(int(m.group(1)) if m else None)
    return out[0], out[1]


#: BRIL-2 B (owner, 2026-11-26): the sources whose PGN WhiteElo / BlackElo are the players' platform
#: ratings, which BR-A/C's curve was fitted on. A game against Stockfish ("local") or with a friend
#: ("friends", unrated) has none, and reads the current curve.
RATED_SOURCES = ("chesscom", "lichess", "imported")


def game_ratings(source: str | None, pgn: str | None) -> tuple[int | None, int | None] | None:
    """BRIL-2 B: (White's, Black's) rating for `label_ply`'s *ratings*, from the PGN of a game of a
    rated source (`RATED_SOURCES`); None for any other source or when neither header holds a
    number. A side without a rating reads the current curve (`bound_win_prob`)."""
    if source not in RATED_SOURCES:
        return None
    ratings = ratings_from_pgn(pgn)
    return None if ratings == (None, None) else ratings


def stored_verify(ma: MoveAnalysis) -> tuple[int | None, int | None] | None:
    """BRIL-2 B: BR-F's verification result as stored on the row (`verify_*`, written by the
    analysis loop or the brilliant catch-up when a rule asked for it: BR-F, BR-H, M or D); None when no search was
    run. Every relabel reads this and never searches, so a label stays a function of stored data."""
    if getattr(ma, "verify_depth", None) is None:
        return None
    return ma.verify_cp, ma.verify_mate


_PIECE_VALUE = {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def _piece_balance(board: chess.Board, side: bool) -> int:
    return sum(v * (len(board.pieces(t, side)) - len(board.pieces(t, not side)))
               for t, v in _PIECE_VALUE.items())


def down_along_line(fen: str, line: Sequence[str], plies: int | None = None) -> bool:
    """BR-F check (1) (BRIL-1): a real sacrifice along the line. After the first *plies*
    (`BRILLIANT_LINE_DOWN_PLIES`, 5: the move, the reply, and the mover's second move after it) of
    *line* (the played move first), the mover's piece balance (N, B, R, Q; pawns not counted) is
    below its level before the move. The count is read after one of the mover's own moves, never
    mid-exchange after the opponent's: an odd count, and a shorter line is cut back to its last
    mover's move. At least three plies (the move, a reply, a mover's move) are needed."""
    k = C.BRILLIANT_LINE_DOWN_PLIES if plies is None else plies
    board = chess.Board(fen)
    side = board.turn
    start = _piece_balance(board, side)
    played = []
    for u in line[:k]:
        m = chess.Move.from_uci(u)
        if m not in board.legal_moves:
            break
        board.push(m)
        played.append(m)
    while played and len(played) % 2 == 0:          # end on the mover's move
        board.pop()
        played.pop()
    return len(played) >= 3 and _piece_balance(board, side) < start


def failure_shape(board: chess.Board, move: chess.Move) -> str | None:
    """BR-F check (3) (BRIL-1): BRILLIANT-WIDEN's (e) read's failure shapes as BR-E2 defined them —
    "endgame" (after the move no queen is on the board and each side has at most two N/B/R),
    "queen" (a queen offered), "exchange" (a rook offered whose best capture is by a knight or
    bishop, or a rook taking a knight or bishop). None otherwise. The lost position (BR-E2's X4)
    is X1b's already."""
    after = board.copy(stack=False)
    after.push(move)
    minors = lambda s: sum(len(after.pieces(t, s)) for t in (chess.KNIGHT, chess.BISHOP, chess.ROOK))
    if not after.pieces(chess.QUEEN, chess.WHITE) and not after.pieces(chess.QUEEN, chess.BLACK) \
            and minors(chess.WHITE) <= 2 and minors(chess.BLACK) <= 2:
        return "endgame"
    piece = move.promotion or board.piece_type_at(move.from_square)
    if piece == chess.QUEEN:
        return "queen"
    if piece == chess.ROOK:
        takes = [m for m in after.legal_moves if m.to_square == move.to_square]
        best = max(takes, key=lambda m: see(after, m)) if takes else None
        if (best is not None and after.piece_type_at(best.from_square) in (chess.KNIGHT, chess.BISHOP)) \
                or board.piece_type_at(move.to_square) in (chess.KNIGHT, chess.BISHOP):
            return "exchange"
    return None


# ── BRIL-2 (owner, 2026-11-26; BRILLIANT.md "BRIL-2"): BR-F rebuilt ───────────────────────────────

def _reaches_safety(board: chess.Board, move: chess.Move) -> bool:
    """BR-F's exclusion: after *move*, the piece that moved is not lost on its new square: nothing
    captures it there, or by SEE it loses nothing on landing (a trade counts as safe), or the
    opponent's best capture of it fails the two-ply minimax (`_holds_after_reply`, B4's test)."""
    pos = board.copy(stack=False)
    pos.push(move)
    takes = [m for m in pos.legal_moves if m.to_square == move.to_square and pos.is_capture(m)]
    if not takes or net_on_landing(board, move) >= 0:
        return True
    return _holds_after_reply(pos, max(takes, key=lambda m: see(pos, m)), 1.0) is None


def _threatened(null: chess.Board, sq: int) -> list[chess.Move]:
    """The opponent's captures of the unit on *sq* that win a pawn or more by SEE, in *null* (the
    position with the opponent to move)."""
    return [m for m in null.legal_moves
            if m.to_square == sq and null.is_capture(m) and see(null, m) >= 1.0]


def _trapped_next(pos: chess.Board, sq: int) -> bool:
    """T1 (BRIL-3, owner 2026-11-27): in *pos* (the opponent to move), the opponent has a reply after which the
    mover's piece on *sq* is lost: the reply hangs nothing by SEE on its own square (no capture of it by the mover
    wins a pawn or more), and then, with the mover's turn passed, a capture of the piece wins a pawn or more by SEE
    and no move of the piece reaches a safe square (`_reaches_safety`). The ruling's two misses: 18. Nxb5 (after the
    bishop's retreat to b3, ...a4 traps it) and 12. Nxb6 (the knight on a8 stays, ...Bb7 wins it)."""
    for reply in list(pos.legal_moves):
        if reply.to_square == sq:
            continue                    # a capture of the piece itself: `_reaches_safety`'s question
        pos.push(reply)
        try:
            if pos.piece_at(sq) is None:
                continue
            if any(pos.is_capture(m) and see(pos, m) >= 1.0
                   for m in pos.legal_moves if m.to_square == reply.to_square):
                continue                # the trapping move hangs: not a threat the mover must answer
            null = pos.copy(stack=False)
            null.push(chess.Move.null())
            if not _threatened(null, sq):
                continue
            if not any(_reaches_safety(pos, m) for m in pos.legal_moves if m.from_square == sq):
                return True
        finally:
            pos.pop()
    return False


def _lasting_safety(board: chess.Board, move: chess.Move) -> bool:
    """The piece's *move* reaches a safe square (`_reaches_safety`) and, with T1 on (`BRILLIANT_T1`), is not lost on
    the opponent's next move there (`_trapped_next`)."""
    if not _reaches_safety(board, move):
        return False
    if not C.BRILLIANT_T1:
        return True
    pos = board.copy(stack=False)
    pos.push(move)
    return not _trapped_next(pos, move.to_square)


def already_lost(board: chess.Board, move: chess.Move) -> str | None:
    """BR-F rebuilt (BRIL-2, owner 2026-11-26): the material the sacrifice gives up was already lost
    before *move*. With the mover's turn passed (a null move), the opponent wins a piece of the
    mover's (a capture of it at an SEE gain of a pawn or more) and:

    - "forked": a piece threatening the sacrificed piece forks it (D2's test, `_forker_threat`); in
      check, where no null move exists, a checking piece that also attacks the sacrificed piece for
      a pawn or more by SEE (a fork of the king and the piece);
    - "trapped": no move of the threatened piece reaches a safe square (`_reaches_safety`). The
      threatened piece is the sacrificed one, or another piece (not a pawn, not the king) whose loss
      the sacrifice replaces: the move gives up no more than that piece is worth.

    None otherwise."""
    sq = move.from_square
    null = board.copy(stack=False)
    if board.is_check():
        null.turn = not null.turn
        for c in board.checkers():
            if null.attacks(c) & chess.BB_SQUARES[sq] and see(null, chess.Move(c, sq)) >= 1.0:
                return "forked"
        return None
    null.push(chess.Move.null())
    threats = _threatened(null, sq)
    if any(_forker_threat(null, m.from_square) >= 1.0 for m in threats):
        return "forked"
    # T1 (BRIL-3): staying is lost too when the opponent's next move traps the piece where it stands
    lost_staying = bool(threats) or (C.BRILLIANT_T1 and _trapped_next(null, sq))
    if lost_staying and not any(_lasting_safety(board, m) for m in board.legal_moves if m.from_square == sq):
        return "trapped"
    gives_up = -net_on_landing(board, move)
    for other in board.piece_map():
        piece = board.piece_at(other)
        if other == sq or piece.color != board.turn or piece.piece_type in (chess.PAWN, chess.KING):
            continue
        if _VALUE[piece.piece_type] < gives_up or not _threatened(null, other):
            continue
        if not any(_lasting_safety(board, m) for m in board.legal_moves if m.from_square == other):
            return "trapped"
    return None

def eval_sound_candidate(ma: MoveAnalysis, line: Sequence[str],
                         after: tuple[int | None, int | None]) -> bool:
    """BR-F (BRIL-1; switch `BRILLIANT_EVAL_SOUND`, on since version 11, BRIL-3) without its search: for a piece offered on
    the landing square that B4 and B4b do not prove, the depth-14 after-score is scored (X1c then
    holds it within WPL_EXCELLENT of the before-score: option (e)), check (1)
    `down_along_line`, check (3) no `failure_shape`, and (BRIL-2's rebuild) the material was not
    already lost (`already_lost`: trapped or forked). The candidates are what the verification
    search (check (2), `eval_holds`) is run on. X (BRIL-6; switch `BRILLIANT_EXCHANGE_ATTACK`): the shape
    "exchange" passes checks (1) and (3) together when `exchange_for_attack` accepts it."""
    if not _scored(*after) or not _scored(ma.score_before_cp, ma.score_before_mate):
        return False
    board = chess.Board(ma.fen_before)
    move = chess.Move.from_uci(ma.played_uci)
    shape = failure_shape(board, move)
    if shape == "exchange" and C.BRILLIANT_EXCHANGE_ATTACK:
        if exchange_for_attack(ma, line) is None:
            return False
    elif shape is not None or not down_along_line(ma.fen_before, line):
        return False
    return already_lost(board, move) is None                         # BRIL-2: the rebuild


def eval_holds(ma: MoveAnalysis, deep_after: tuple[int | None, int | None] | None) -> bool:
    """BR-F check (2): the verification search's score of the position after the move (from the
    mover's side, depth `BRILLIANT_VERIFY_DEPTH`) keeps the mover within WPL_EXCELLENT of the
    stored before-score. No search given: not proven."""
    if deep_after is None or not _scored(*deep_after):
        return False
    return win_prob(ma.score_before_cp, ma.score_before_mate) - win_prob(*deep_after) <= WPL_EXCELLENT


# ── FIX-B11 C: BR-H, a sacrifice the opponent should decline (owner, 2026-11-29 23:48; BRILLIANT.md "FIX-B11 — BR-H") ──

def offered_captures(board: chess.Board, move: chess.Move) -> list[chess.Move]:
    """The opponent's captures of the piece *move* puts on its landing square, in the position after it."""
    pos = board.copy(stack=False)
    pos.push(move)
    return [m for m in pos.legal_moves if m.to_square == move.to_square and pos.is_capture(m)]


def declines(line: Sequence[str], move: chess.Move) -> bool:
    """The line B1 reads (the played move first) goes on with a reply that does not take the offered piece on its
    landing square: the best reply declines it."""
    if len(line) < 2:
        return False
    return chess.Move.from_uci(line[1]).to_square != move.to_square


def declined_candidate(ma: MoveAnalysis, line: Sequence[str],
                       after: tuple[int | None, int | None]) -> bool:
    """BR-H (switch `BRILLIANT_DECLINED`) without its searches, for a piece offered on the landing square that B4 and
    B4b do not prove: the before- and after-scores are scored, the line declines the piece (`declines`) so BR-F's
    check (1) fails (`down_along_line` false), no `failure_shape`, the material not `already_lost` (T1 included). The
    candidates are what the capture searches (`taking_loses`) and BR-F's verification (`eval_holds`) are run on."""
    if not _scored(*after) or not _scored(ma.score_before_cp, ma.score_before_mate):
        return False
    board = chess.Board(ma.fen_before)
    move = chess.Move.from_uci(ma.played_uci)
    return declines(line, move) and not down_along_line(ma.fen_before, line) and \
        failure_shape(board, move) is None and already_lost(board, move) is None and \
        bool(offered_captures(board, move))


def score_key(cp: int | None, mate: int | None) -> float:
    """A total order on (cp, mate) from one side's view: its own mate, the sooner the higher; then centipawns; then
    being mated, the sooner the lower (mate 0: mated now)."""
    if mate is not None:
        if mate > 0:
            return 100_000 - mate
        return -100_000 - mate if mate < 0 else -100_000
    return float(cp if cp is not None else 0)


def stored_declined(ma: MoveAnalysis) -> dict | None:
    """BR-H's capture searches as stored on the row (`declined_json`, written by the analysis loop for a candidate while
    `BRILLIANT_DECLINED` was on); None when none was run. A relabel reads this and never searches."""
    js = getattr(ma, "declined_json", None)
    return json.loads(js) if js else None


def taking_loses(after: tuple[int | None, int | None], results: dict | None, captures: Sequence[str]) -> bool:
    """BR-H's proof: every capture of the offered piece was searched (*results*: {uci: [cp, mate, ...]} from the
    mover's side, the mover to move after the capture), and after the opponent's best capture (the one worst for the
    mover) the mover's score is at least *after*, the stored after-score from the mover's side: declining really is the
    opponent's better choice. A capture not searched, or unscored, proves nothing."""
    if not results or not captures:
        return False
    keys = []
    for u in captures:
        r = results.get(u)
        if not r or not _scored(r[0], r[1]):
            return False
        keys.append(score_key(r[0], r[1]))
    return min(keys) >= score_key(*after)


def _mates_for_mover(ln: dict) -> bool:
    return ln.get("mate") is not None and ln["mate"] > 0


def _own_and_others(ma: MoveAnalysis) -> tuple[dict | None, list[dict]]:
    """The played move's own stored line (the stored line whose first move is the played move) and the other stored
    lines, in stored order."""
    own, others = None, []
    for ln in ma.lines or ():
        if not ln.get("uci"):
            continue
        if ln["uci"][0] == ma.played_uci:
            own = own if own is not None else ln
        else:
            others.append(ln)
    return own, others


def mate_is_the_move(ma: MoveAnalysis) -> bool:
    """BRIL-4B rule 1 (switch `BRILLIANT_MATE_IS_THE_MOVE`, on since version 15, SHIP-1 B; BRILLIANT.md "BRIL-4B", Q2): the played move's own stored
    line is a forced mate for the mover, at least one other line is stored, and none of them mates. Then the move is the
    mate, and `brilliant_path` skips both "the mover has no forced mate already" and the ceiling: they would read the move's
    own payoff. With one stored line, the played move on none, or another line mating: False (today's gates)."""
    if not C.BRILLIANT_MATE_IS_THE_MOVE:
        return False
    own, others = _own_and_others(ma)
    return own is not None and _mates_for_mover(own) and bool(others) and \
        not any(_mates_for_mover(ln) for ln in others)


def ceiling_score(ma: MoveAnalysis) -> tuple[int | None, int | None]:
    """The score B1's ceiling (0.90) reads: the before-score; with BRIL-4B rule 2 (switch
    `BRILLIANT_CEILING_WITHOUT_MOVE`, on since version 15, SHIP-1 B; BRILLIANT.md "BRIL-4B", Q3; BRIL-4's R), the first stored line whose first move
    is not the played move (what the position is worth without it), else the before-score."""
    if C.BRILLIANT_CEILING_WITHOUT_MOVE:
        _own, others = _own_and_others(ma)
        if others:
            return others[0].get("cp"), others[0].get("mate")
    return ma.score_before_cp, ma.score_before_mate


# ── BRIL-5 and BRIL-6 (owner, 2026-12-26; BRILLIANT.md "BRIL-6"): D, M and X, each behind its switch ────────

#: The depth-`BRILLIANT_VERIFY_DEPTH` score of a position (its FEN), from the side to move's view; None when it was not searched. A
#: rule that needs a search nobody ran does not fire.
Deep = Callable[[str], "tuple[int | None, int | None] | None"]


def stored_search(ma: MoveAnalysis, fen: str) -> tuple[int | None, int | None] | None:
    """The stored depth-22 score of *fen* on ply *ma*'s row (`deep_json`: {FEN: [cp, mate, depth]}, from the side to move there), written
    by the analysis loop and the brilliant catch-up for the positions D and M asked for; None when it was not searched."""
    js = getattr(ma, "deep_json", None)
    got = json.loads(js).get(fen) if js else None
    return None if got is None else (got[0], got[1])


def deep_for(ma: MoveAnalysis, verify: Callable[[MoveAnalysis], tuple[int | None, int | None] | None],
             search: Callable[[MoveAnalysis, str], tuple[int | None, int | None] | None]) -> Deep:
    """The depth-22 answers D and M read for ply *ma*: a finished position's result, for which nothing is searched (mated: mate 0; drawn:
    0); BR-F's verification (*verify*) for the position after the move, so that one position is searched and stored once
    (`verify_*`); *search* for any other."""
    own: list[str] = []

    def deep(fen: str) -> tuple[int | None, int | None] | None:
        board = chess.Board(fen)
        if board.is_checkmate():
            return None, 0
        if board.is_game_over():
            return 0, None
        if not own:
            own.append(_fen_after(ma.fen_before, ma.played_uci))
        if fen == own[0]:
            got = verify(ma)
            return None if got is None else _neg(*got)
        return search(ma, fen)

    return deep


def _fen_after(fen: str, *ucis: str) -> str:
    board = chess.Board(fen)
    for u in ucis:
        board.push(chess.Move.from_uci(u))
    return board.fen()


def _deep_after(ma: MoveAnalysis, uci: str, deep: Deep) -> tuple[int | None, int | None] | None:
    """The deep score, from the mover's side, of the position after *uci* is played instead of or as ply *ma*'s move."""
    got = deep(_fen_after(ma.fen_before, uci))
    return None if got is None or not _scored(*got) else _neg(*got)


def goes_after_king(fen: str, line: Sequence[str], plies: int | None = None) -> bool:
    """X (b)'s test (Q10): in the first *plies* (`BRILLIANT_LINE_DOWN_PLIES`, BR-F's check (1)) of *line* (the played move
    first), every move of the mover's after the reply, and there is at least one, goes after the opponent's king: it gives check,
    or attacks from its new square a square of the king's zone (`features.king_zone`), or opens a line (another bishop, rook or
    queen of the mover's attacks a zone square it did not attack before that move)."""
    from .move_effects.features import king_zone
    board = chess.Board(fen)
    side = board.turn
    seen = 0
    for k, u in enumerate(line[:C.BRILLIANT_LINE_DOWN_PLIES if plies is None else plies]):
        move = chess.Move.from_uci(u)
        if move not in board.legal_moves:
            break
        before = board.copy(stack=False)
        board.push(move)
        if k < 2 or before.turn != side:
            continue
        seen += 1
        zone = king_zone(board, not side)
        if board.is_check() or board.attacks_mask(move.to_square) & zone:
            continue
        sliders = (board.pieces_mask(chess.BISHOP, side) | board.pieces_mask(chess.ROOK, side)
                   | board.pieces_mask(chess.QUEEN, side)) & ~chess.BB_SQUARES[move.to_square]
        if not any(board.attacks_mask(s) & ~before.attacks_mask(s) & zone for s in chess.scan_forward(sliders)):
            return False
    return seen > 0


def exchange_attack(ma: MoveAnalysis, line: Sequence[str]) -> str | None:
    """X (Q10; switch `BRILLIANT_EXCHANGE_ATTACK`): why the exchange given up is an attack and not an escape: "mate" (a: the played
    move's own stored line is a forced mate for the mover), "king" (b: `goes_after_king`), or None."""
    own, _others = _own_and_others(ma)
    if own is not None and _mates_for_mover(own):
        return "mate"
    return "king" if goes_after_king(ma.fen_before, line) else None


def exchange_for_attack(ma: MoveAnalysis, line: Sequence[str]) -> str | None:
    """X as BRIL-6 turned it on (R2): the exchange is really given up (`down_along_line`) and given up for an attack (`exchange_attack`),
    both read five plies in, or, for (b) the king, both read three plies in (the move, the reply, the mover's next move): "mate",
    "king" or None. Three: in his 19. Rxh5 Black gives the queen back to stop the mate, so nothing is missing five plies in."""
    if down_along_line(ma.fen_before, line) and (why := exchange_attack(ma, line)) is not None:
        return why
    return "king" if down_along_line(ma.fen_before, line, 3) and goes_after_king(ma.fen_before, line, 3) else None


def _mates_in_one(board: chess.Board) -> Iterator[chess.Move]:
    for move in list(board.legal_moves):
        board.push(move)
        mate = board.is_checkmate()
        board.pop()
        if mate:
            yield move


def _mate_in_one(board: chess.Board) -> bool:
    return next(_mates_in_one(board), None) is not None


def threatened_mates(board: chess.Board, move: chess.Move) -> tuple[chess.Board, list[chess.Move]]:
    """The position after *move* with the opponent's turn passed, and the mover's mates in one there (none when *move* gives check)."""
    after = board.copy(stack=False)
    after.push(move)
    if after.is_check():
        return after, []
    after.push(chess.Move.null())
    return after, list(_mates_in_one(after))


def obvious_mate(board: chess.Board, mate: chess.Move) -> str | None:
    """BRIL-6 R3 (c): why *mate* (a mate in one in *board*) is one anybody sees: "queen" (the queen captures on a square next to the
    king), "backrank" (a rook goes to an empty square of the back rank the king stands on and checks along it), "promotion" (a pawn
    promotes); None otherwise."""
    if mate.promotion:
        return "promotion"
    king = board.king(not board.turn)
    piece = board.piece_type_at(mate.from_square)
    if piece == chess.QUEEN and board.is_capture(mate) and chess.square_distance(king, mate.to_square) == 1:
        return "queen"
    rank = chess.square_rank(king)
    if piece == chess.ROOK and rank == (0 if board.turn == chess.BLACK else 7) and chess.square_rank(mate.to_square) == rank \
            and not board.is_capture(mate):
        after = board.copy(stack=False)
        after.push(mate)
        if after.attacks_mask(mate.to_square) & chess.BB_SQUARES[king]:
            return "backrank"
    return None


def quiet_threat(board: chess.Board, move: chess.Move) -> bool:
    """BRIL-6 R3 (a) and (b): the mover was not in check, and *move* takes no knight, bishop, rook or queen (a pawn may be taken)."""
    return not board.is_check() and board.piece_type_at(move.to_square) not in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def piece_already_lost(board: chess.Board, sq: int) -> bool:
    """M's reading of `already_lost` (Q9, condition 3) for the mover's piece on *sq*, before the move: with the mover's turn passed
    it is forked, or lost where it stands (T1 included) with no move of its own to lasting safety. In check, where no turn can be
    passed: a checking piece also wins it."""
    null = board.copy(stack=False)
    if board.is_check():
        null.turn = not null.turn
        return any(null.attacks(c) & chess.BB_SQUARES[sq] and see(null, chess.Move(c, sq)) >= 1.0 for c in board.checkers())
    null.push(chess.Move.null())
    threats = _threatened(null, sq)
    if any(_forker_threat(null, m.from_square) >= 1.0 for m in threats):
        return True
    lost_staying = bool(threats) or (C.BRILLIANT_T1 and _trapped_next(null, sq))
    return lost_staying and not any(_lasting_safety(board, m) for m in board.legal_moves if m.from_square == sq)


def threatens_mate(board: chess.Board, move: chess.Move) -> bool:
    """M's condition 4 (Q9): with the opponent's turn passed after *move* the mover mates in one, and before it the mover had no mate
    in one. A move that gives check leaves no turn to pass: False."""
    after = board.copy(stack=False)
    after.push(move)
    if after.is_check() or _mate_in_one(board):
        return False
    after.push(chess.Move.null())
    return _mate_in_one(after)


def left_hanging(board: chess.Board, move: chess.Move) -> list[chess.Move]:
    """M's conditions 2 and 3 (Q9): the opponent's best capture by SEE of each of the mover's other pieces (N, B, R, Q) that a
    capture wins at a knight's worth or more after *move*; not one whose attacker *move* takes, and not one already lost before it
    (`piece_already_lost`)."""
    after = board.copy(stack=False)
    after.push(move)
    taken = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square)) \
        if board.is_en_passant(move) else move.to_square        # an en passant capture takes the pawn beside it
    out = []
    for sq in sorted(after.piece_map()):
        piece = after.piece_at(sq)
        if piece.color != board.turn or piece.piece_type in (chess.PAWN, chess.KING) or sq == move.to_square:
            continue
        takes = [m for m in after.legal_moves if m.to_square == sq]
        if not takes:
            continue
        best = max(takes, key=lambda m: see(after, m))
        if see(after, best) < _VALUE[chess.KNIGHT]:
            continue
        if board.is_capture(move) and board.attackers_mask(not board.turn, sq) & chess.BB_SQUARES[taken]:
            continue
        if not piece_already_lost(board, sq):
            out.append(best)
    return out


def taking_fails(ma: MoveAnalysis, capture: chess.Move, deep: Deep) -> bool:
    """M's condition 5 (Q9): after *capture* the mover mates in one, or the depth-22 search keeps the mover within WPL_EXCELLENT of
    the stored before-score. A capture that mates the mover does not fail."""
    fen = _fen_after(ma.fen_before, ma.played_uci, capture.uci())
    board = chess.Board(fen)
    return not board.is_checkmate() and (_mate_in_one(board) or eval_holds(ma, deep(fen)))


def mate_threat(ma: MoveAnalysis, board: chess.Board, move: chess.Move, deep: Deep,
                verify: Callable[[MoveAnalysis], tuple[int | None, int | None] | None] | None) -> bool:
    """M (Q9; switch `BRILLIANT_MATE_THREAT`), once the gates before B3 passed and B3 did not fire: the move leaves a piece
    hanging (`left_hanging`) to threaten mate (`threatens_mate`), taking it fails (`taking_fails`), and the move itself holds at
    depth 22 (`eval_holds`). BRIL-6 R3: never out of check or by taking a piece (`quiet_threat`), nor when one of the mates it
    threatens is obvious (`obvious_mate`)."""
    if not quiet_threat(board, move) or not threatens_mate(board, move):
        return False
    passed, mates = threatened_mates(board, move)
    if any(obvious_mate(passed, m) for m in mates):
        return False
    hanging = left_hanging(board, move)
    if not hanging:
        return False
    held = verify(ma) if verify is not None else None
    if held is None:
        held = _deep_after(ma, ma.played_uci, deep)
    if not eval_holds(ma, held):
        return False
    for m in hanging:
        if taking_fails(ma, m, deep):
            return True
        fen = _fen_after(ma.fen_before, ma.played_uci, m.uci())
        if not chess.Board(fen).is_checkmate() and deep(fen) is None:
            return False                # no answer yet: the next piece's capture is not asked before this one's is known (R7)
    return False


def beats_best(ma: MoveAnalysis, after: tuple[int | None, int | None]) -> str | None:
    """D's candidates (Q8): the played move is not the engine's best (nor tied with it) and the depth-14 after-score beats the
    before-score: "mate" (the mover mates after the move, with no mate before it) or "gap" (at least WPL_EXCELLENT better). None
    otherwise, and for the only legal move or a mate delivered (both "best" already)."""
    if not ma.best_uci or ma.played_uci == ma.best_uci or ties_best(ma):
        return None
    if not _scored(*after) or not _scored(ma.score_before_cp, ma.score_before_mate) or after[1] == 0:
        return None
    mates, mated = (m is not None and m > 0 for m in (after[1], ma.score_before_mate))
    gain = win_prob(*after) - win_prob(ma.score_before_cp, ma.score_before_mate)
    kind = "mate" if mates and not mated else "gap" if gain >= WPL_EXCELLENT else None
    if kind is None or chess.Board(ma.fen_before).legal_moves.count() < 2:
        return None
    return kind


def confirmed_better(played: tuple[int | None, int | None], best: tuple[int | None, int | None]) -> bool:
    """D's proof (Q6), on the depth-22 scores after the played move and after the stored best move, from the mover's side: the played
    move is at least WPL_EXCELLENT better, or it mates and the best move does not."""
    mates, best_mates = (m is not None and m >= 0 for m in (played[1], best[1]))
    return (mates and not best_mates) or win_prob(*played) - win_prob(*best) >= WPL_EXCELLENT


def at_confirmed_value(plies: Sequence[MoveAnalysis], i: int, final_lines: Sequence[dict] | None,
                       played: tuple[int | None, int | None], best: tuple[int | None, int | None]) -> MoveAnalysis:
    """Ply *i* as if the engine had seen its move (Q8): the played move is the best, at its confirmed value before and after, its line
    the stored line of the position it made; the other stored lines follow, the stored best at its depth-22 score, best first."""
    ma = plies[i]
    own = [ma.played_uci, *refutation(plies, i, final_lines)]
    stored = [ln for ln in ma.lines or () if ln.get("uci")] or [{"uci": (ma.pv_uci or ma.best_uci).split()}]
    others = [{**ln, "cp": best[0], "mate": best[1]} if ln["uci"][0] == ma.best_uci else ln
              for ln in stored if ln["uci"][0] != ma.played_uci]
    others.sort(key=lambda ln: -score_key(ln.get("cp"), ln.get("mate")))
    second = others[0] if others else None
    return replace(
        ma, best_uci=ma.played_uci, pv_uci=" ".join(own), score_before_cp=played[0], score_before_mate=played[1],
        score_after_cp=played[0], score_after_mate=played[1],
        second_best_uci=second["uci"][0] if second else None, second_best_cp=second.get("cp") if second else None,
        second_best_mate=second.get("mate") if second else None,
        lines=[{"cp": played[0], "mate": played[1], "uci": own}, *others])


def confirmed_label(plies: Sequence[MoveAnalysis], i: int, final_lines: Sequence[dict] | None,
                    after: tuple[int | None, int | None], deep: Deep, *, is_book: bool, rating: int | None,
                    declined: Callable[[MoveAnalysis, list[str]], dict | None] | None = None) -> str | None:
    """D (switch `classification.CONFIRMED_BETTER`; Q8): the label of a move the depth-22 searches confirm better than the engine's
    best (`beats_best`, `confirmed_better`): today's brilliant, book, great and best rules at its confirmed value
    (`at_confirmed_value`). None when it is no candidate, not confirmed, or not searched: today's label stands. The stored scores and
    the stored best move are untouched. BR-H's capture searches come from *declined*, as at any ply (`declined_json`), or from *deep*."""
    ma = plies[i]
    if beats_best(ma, after) is None:
        return None
    played, best = _deep_after(ma, ma.played_uci, deep), _deep_after(ma, ma.best_uci, deep)
    if played is None or best is None or not confirmed_better(played, best):
        return None
    seen = at_confirmed_value(plies, i, final_lines, played, best)

    def captured(m: MoveAnalysis, captures: list[str]) -> dict | None:
        if declined is not None:
            return declined(m, captures)
        got = {u: deep(_fen_after(m.fen_before, m.played_uci, u)) for u in captures}
        return {u: list(s) for u, s in got.items() if s is not None}

    return classify(
        played_uci=seen.played_uci, best_uci=seen.best_uci,
        score_before_cp=played[0], score_before_mate=played[1], score_after_cp=played[0], score_after_mate=played[1],
        second_best_uci=seen.second_best_uci, second_best_cp=seen.second_best_cp, second_best_mate=seen.second_best_mate,
        is_book=is_book, great_eligible=great_eligible(plies, i),
        brilliant=brilliant(seen, played, rating=rating, verify=lambda _m: played, declined=captured, deep=deep))


def offer_fails(ma: MoveAnalysis, board: chess.Board, move: chess.Move, line: Sequence[str]) -> bool:
    """B4 and B4b: taking the piece *move* offers on its landing square fails, on the board or by the move's own stored *line*."""
    pos = board.copy(stack=False)
    pos.push(move)
    takes = [m for m in pos.legal_moves if m.to_square == move.to_square]
    return not takes or _holds_after_reply(pos, max(takes, key=lambda m: see(pos, m)), 1.0) is None or \
        taking_it_fails_in_line(replace(ma, pv_uci=" ".join(line)))


def brilliant_path(ma: MoveAnalysis,
                   after: tuple[int | None, int | None] | None = None, *,
                   rating: int | None = None,
                   verify: Callable[[MoveAnalysis], tuple[int | None, int | None] | None] | None = None,
                   declined: Callable[[MoveAnalysis, list[str]], dict | None] | None = None,
                   deep: Deep | None = None,
                   ) -> str | None:
    """Which way ply *ma* is brilliant, or None: "landing" (B3 + B4 / B4b, the rule since W),
    "eval" (BR-F, switch `BRILLIANT_EVAL_SOUND`; BRIL-5 X widens it), "threat" (BRIL-5 M, switch
    `BRILLIANT_MATE_THREAT`; it needs *deep*), "declined" (BR-H, switch `BRILLIANT_DECLINED`; FIX-B11); BR-E's
    "other" was removed in CLEAN-1 F (dropped in BRIL-2; restore from f7e87011). *declined* is BR-H's capture searches, called only on a candidate
    (`declined_candidate`) with the row and the captures (UCI), returning `taking_loses`'s *results*.
    `brilliant` is its truth value; the gates are `brilliant`'s docstring. *rating* is the
    mover's (BR-A/C's bounds); *verify* is BR-F's verification search, called only on a
    candidate (`eval_sound_candidate`) with the row, returning the after-move score from the
    mover's side."""
    line = nearly_best_line(ma)
    if line is None:
        return None
    if not mate_is_the_move(ma):                                     # BRIL-4B rule 1 (switch, on since 15)
        if ma.score_before_mate is not None and ma.score_before_mate > 0:
            return None
        c_cp, c_mate = ceiling_score(ma)                             # BRIL-4B rule 2 (switch, on since 15)
        if bound_win_prob(c_cp, c_mate, rating) > C.BRILLIANT_MAX_WP_BEFORE:   # BR-A/C
            return None
    wp_bound = bound_win_prob(ma.score_before_cp, ma.score_before_mate, rating)   # BR-A/C
    if wp_bound < C.BRILLIANT_MIN_WP_BEFORE:                         # X1b
        return None
    wp_before = win_prob(ma.score_before_cp, ma.score_before_mate)
    a_cp, a_mate = after if after is not None else (ma.score_after_cp, ma.score_after_mate)
    if _scored(a_cp, a_mate) and _scored(ma.score_before_cp, ma.score_before_mate) and \
            wp_before - win_prob(a_cp, a_mate) > WPL_EXCELLENT:     # X1c
        return None
    board = chess.Board(ma.fen_before)
    if board.legal_moves.count() < C.BRILLIANT_MIN_LEGAL:             # B2, BR-D
        return None
    move = chess.Move.from_uci(ma.played_uci)
    if captures_the_forker(board, move):                             # D2
        return None
    if net_on_landing(board, move) < 0 and offers_a_piece(board, move) and \
            not immune_behind_a_pin(board, move):                    # B3, X1a
        if offer_fails(ma, board, move, line):                       # B4, B4b
            return "landing"
        if C.BRILLIANT_EVAL_SOUND and verify is not None and \
                eval_sound_candidate(ma, line, (a_cp, a_mate)) and eval_holds(ma, verify(ma)):
            return "eval"                                            # BR-F
        if C.BRILLIANT_DECLINED and declined is not None and verify is not None and \
                declined_candidate(ma, line, (a_cp, a_mate)):           # BR-H (FIX-B11)
            caps = [m.uci() for m in offered_captures(board, move)]
            if taking_loses((a_cp, a_mate), declined(ma, caps), caps) and eval_holds(ma, verify(ma)):
                return "declined"
    elif C.BRILLIANT_MATE_THREAT and deep is not None and mate_threat(ma, board, move, deep, verify):
        return "threat"                                              # BRIL-5 M
    return None


def brilliant(ma: MoveAnalysis,
              after: tuple[int | None, int | None] | None = None, *,
              rating: int | None = None,
              verify: Callable[[MoveAnalysis], tuple[int | None, int | None] | None] | None = None,
              declined: Callable[[MoveAnalysis, list[str]], dict | None] | None = None,
              deep: Deep | None = None,
              ) -> bool:
    """BRILLIANT.md's rule as ruled in W (owner, 2026-11-19: "brilliant is more about
    sacrificing"; classifier version 6), from the stored row and its FEN only (no engine):

    - B1 nearly best (`nearly_best_line`): the stored best, or a stored line within WPL 0.02
      of it; the mover had no forced mate already; win probability before at most
      `BRILLIANT_MAX_WP_BEFORE` (0.90). *No book exclusion* (ruling 9).
    - B2 not forced: at least `BRILLIANT_MIN_LEGAL` legal moves — 2 since BR-D (version 9, BRIL-1:
      "not the only legal move"); 5 before.
    - B3 a real sacrifice: `net_on_landing` < 0 — what the move took, less the
      opponent's best SEE back on its square — of a piece, not a pawn (`offers_a_piece`,
      ruling R6).
    - B4 taking it fails: the opponent's best capture there does not hold under gate P's
      two-ply minimax (`_holds_after_reply`) — or, B4b (ruling G1, 2026-11-13), the played
      move's own stored line shows it failing by force (`taking_it_fails_in_line`).
    - B5 (the 2nd and 3rd lines 0.15 worse) is **dropped** (W): "the only move" is `great`'s.

    X1 (owner, 2026-11-19, "i approve all"; BRILLIANT.md "X"; classifier version 7) excludes
    three shapes:

    - X1a the piece is immune behind a pin (`immune_behind_a_pin`);
    - X1b a lost position: the mover's win probability before under
      `BRILLIANT_MIN_WP_BEFORE` (0.30);
    - X1c a costly move: WPL from the before-score to *after* above `WPL_EXCELLENT` (0.02).
      *after* is the depth-14 after-score from the mover's side as `after_score` gives it
      (`label_ply` passes it); None reads the row's stored `score_after_*`, which is that
      score since version 3. An unscored after-score cannot be judged and does not exclude.

    Version 9 (BRIL-1, owner 2026-11-25): **D2** excludes capturing the piece that threatened at
    least what the move gives up (`captures_the_forker`). Version 10 (BRIL-2): **BR-A/C** reads
    the 0.90 / 0.30 bounds on the rating-aware curve (`bound_win_prob`, the mover's *rating*). Version 11
    (BRIL-3): **BR-F** passes B4 by the engine's evaluation (`eval_sound_candidate` and `eval_holds` on
    *verify*'s search; switch `BRILLIANT_EVAL_SOUND`, on). **BR-E** (another piece left en prise) was dropped (BRIL-2) and
    removed in CLEAN-1 F (restore from f7e87011). **BRIL-4B** (2026-12-09; both switches on since version 15, SHIP-1 B): rule 1
    (`mate_is_the_move`) skips B1's mate gate and ceiling when the move's own stored line is the only mate; rule 2
    (`ceiling_score`) reads the ceiling on the best other stored line.

    Checking sacrifices are included (ruling 9: "keep checking sacrifices, even if it's a
    book move it's still brilliant"); B4's minimax answers checks."""
    return brilliant_path(ma, after, rating=rating, verify=verify, declined=declined, deep=deep) is not None


def forfeited_mate_in_one(board: chess.Board, played: chess.Move) -> bool:
    """Whether mate was available in one and the move played was not it (a rule fact; see
    `classify`'s mate-in-one gate)."""
    board.push(played)
    played_mates = board.is_checkmate()
    board.pop()
    if played_mates:
        return False
    for move in board.legal_moves:
        board.push(move)
        mate = board.is_checkmate()
        board.pop()
        if mate:
            return True
    return False


def in_book(ma: MoveAnalysis) -> bool:
    """Whether a *labelled* ply (its `score_after_*` the depth-14 after-score, as
    `label_ply` returns it) passes the book rule: its move is in the book (`is_book`, the
    probe) and it is unscored or costs at most `WPL_INACCURACY`. The first ply that does not
    ends the game's book prefix (BOOK-PREFIX)."""
    return book_holds(ma.is_book, ma.score_before_cp, ma.score_before_mate,
                      ma.score_after_cp, ma.score_after_mate)


def label_ply(
    plies: Sequence[MoveAnalysis],
    i: int,
    final_lines: Sequence[dict] | None,
    *,
    book_open: bool = True,
    ratings: tuple[int | None, int | None] | None = None,
    verify: Callable[[MoveAnalysis], tuple[int | None, int | None] | None] | None = None,
    declined: Callable[[MoveAnalysis, list[str]], dict | None] | None = None,
    deep: Deep | None = None,
    search: Callable[[MoveAnalysis, str], tuple[int | None, int | None] | None] | None = None,
) -> MoveAnalysis:
    """Ply *i* with its version-3 after-score and label.

    *plies* must hold ply i+1 and ply i+2 (its position and move) when they exist: the
    after-score reads ply i+1, J1 reads ply i+2, so the analysis loop calls this two plies
    behind. *final_lines* matters only on the last ply. The label reads this game only
    (R4).

    *book_open* is whether the game's book prefix is still open: every earlier ply passed
    the book rule (`in_book`). Book is a prefix (BOOK-PREFIX, owner ruling 10, 2026-11-20
    fourth, version 8): once a ply fails it, no later ply is `book`, even one that
    transposes back into a book position. The caller keeps it (`label_game` and the
    analysis loop, in ply order); the stored `is_book` stays the probe.

    *ratings* (White's, Black's; `game_ratings`) reach BR-A/C's bounds; *verify* (the search of the position after the
    move) and *declined* (BR-H's capture searches) reach brilliant's rules and D. None reads the row's stored result (`stored_verify`,
    `stored_declined`): the analysis loop, the brilliant catch-up and the dragged moves' labels pass their own. *search* (BRIL-6) answers D's and M's
    depth-22 questions about any other position (`deep_for`); None reads the row's (`stored_search`). *deep*, if given, replaces both."""
    if verify is None:
        verify = stored_verify
    if declined is None:
        declined = lambda m, _caps: stored_declined(m)      # noqa: E731 — FIX-B11 C: a relabel reads, never searches
    ma = plies[i]
    #: BRIL-6 R7: brilliant's searches that have no answer yet. D waits for them, so that the catch-up and a dragged move, which run the
    #: searches between two labellings, ask exactly what the analysis loop asks, where each is answered at once
    waiting: list[bool] = []

    def noted(ask):
        def call(m, *what):
            got = ask(m, *what)
            if got is None or (ask is declined and any(c not in got for c in what[0])):      # a capture whose search failed waits too
                waiting.append(True)
            return got
        return call

    given = deep is not None
    if not given:
        search = search if search is not None else stored_search
        deep = deep_for(ma, verify, search)
        b_verify, b_declined = noted(verify), noted(declined)
        b_deep = deep_for(ma, b_verify, noted(search))
    else:
        b_verify, b_declined, b_deep = verify, declined, deep
    book = ma.is_book and book_open
    s_cp, s_mate = search_after(ma)
    a_cp, a_mate, _src = after_score(plies, i, final_lines)
    board = chess.Board(ma.fen_before)
    move = chess.Move.from_uci(ma.played_uci)
    hard = hard_only_move(plies, i)
    forfeited = forfeited_mate_in_one(board, move)
    event = missed_win(ma, refutation(plies, i, final_lines), a_cp, a_mate)
    ties = ties_best(ma)
    rating = None if ratings is None else ratings[0 if board.turn else 1]
    label = classify(
        played_uci=ma.played_uci,
        best_uci=ma.best_uci,
        score_before_cp=ma.score_before_cp,
        score_before_mate=ma.score_before_mate,
        score_after_cp=a_cp,
        score_after_mate=a_mate,
        second_best_uci=ma.second_best_uci,
        second_best_cp=ma.second_best_cp,
        second_best_mate=ma.second_best_mate,
        is_book=book,
        only_legal_move=board.legal_moves.count() == 1,
        forfeited_mate_in_one=forfeited,
        brilliant=brilliant(ma, (a_cp, a_mate), rating=rating, verify=b_verify, declined=b_declined, deep=b_deep),
        missed_win=event is not None,
        critical_missed=critical_missed(plies, i, final_lines, a_cp, a_mate),
        great_eligible=great_eligible(plies, i),
        ties_best=ties,
    )
    # J1 (owner, 2026-11-13, fifth round): not missed, only delayed — the label by cost.
    # K1 (2026-11-14, sixth round): never for a missed mate, only a material event.
    if (label == "miss" and not forfeited and event not in ("line_mates", "decided_mate")
            and delayed_not_missed(plies, i, final_lines, a_cp, a_mate)):
        label = classify(
            played_uci=ma.played_uci, best_uci=ma.best_uci,
            score_before_cp=ma.score_before_cp, score_before_mate=ma.score_before_mate,
            score_after_cp=a_cp, score_after_mate=a_mate,
            second_best_uci=ma.second_best_uci, second_best_cp=ma.second_best_cp,
            second_best_mate=ma.second_best_mate, is_book=book,
            only_legal_move=board.legal_moves.count() == 1,
            forfeited_mate_in_one=False, brilliant=False, missed_win=False,
            critical_missed=False, great_eligible=great_eligible(plies, i), ties_best=ties,
        )
    if K.CONFIRMED_BETTER and label != "brilliant" and not waiting:                             # D (BRIL-5, on in BRIL-6)
        label = confirmed_label(plies, i, final_lines, (a_cp, a_mate), deep, is_book=book, rating=rating,
                                declined=None if given else declined) or label
    return replace(ma, score_after_cp=a_cp, score_after_mate=a_mate,
                   after_search_cp=s_cp, after_search_mate=s_mate, classification=label,
                   hard_only_move=hard)


def ties_best(ma: MoveAnalysis) -> bool:
    """BOARD-2 E2 (version 13): the played move is one of the position's stored lines other than the first, scored
    exactly as line 1 in the same search: the same centipawns, or line 1 mates and the played move mates in the same
    number (the owner's report, 2026-11-29: "one mate in 2 move is given best while another is excellent"). Read from
    the stored lines only; never a tolerance, never the after-search (a different root)."""
    lines = [ln for ln in (ma.lines or ()) if ln.get("uci")]
    if len(lines) < 2 or ma.played_uci == ma.best_uci:
        return False
    top = (lines[0].get("cp"), lines[0].get("mate"))
    if top == (None, None):
        return False
    return any(ln["uci"][0] == ma.played_uci and (ln.get("cp"), ln.get("mate")) == top for ln in lines[1:])


def label_game(
    plies: Sequence[MoveAnalysis],
    final_lines: Sequence[dict] | None,
    *,
    ratings: tuple[int | None, int | None] | None = None,
    verify: Callable[[MoveAnalysis], tuple[int | None, int | None] | None] | None = None,
    declined: Callable[[MoveAnalysis, list[str]], dict | None] | None = None,
    deep: Deep | None = None,
    search: Callable[[MoveAnalysis, str], tuple[int | None, int | None] | None] | None = None,
) -> list[MoveAnalysis]:
    """Every ply of a run, labelled. *plies* ordered by ply, 0..n−1. The book prefix
    (`label_ply`'s *book_open*) is kept here, in ply order, as the analysis loop keeps it."""
    return list(label_steps(plies, final_lines, ratings=ratings, verify=verify, declined=declined, deep=deep, search=search))


def label_steps(plies: Sequence[MoveAnalysis], final_lines: Sequence[dict] | None, *,
                ratings: tuple[int | None, int | None] | None = None,
                verify: Callable[[MoveAnalysis], tuple[int | None, int | None] | None] | None = None,
                declined: Callable[[MoveAnalysis, list[str]], dict | None] | None = None,
                deep: Deep | None = None,
                search: Callable[[MoveAnalysis, str], tuple[int | None, int | None] | None] | None = None,
                ) -> Iterator[MoveAnalysis]:
    """`label_game`, one ply at a time (BRIL-6 E: the website's relabel answers a click between two plies)."""
    book_open = True
    for i in range(len(plies)):
        ma = label_ply(plies, i, final_lines, book_open=book_open, ratings=ratings, verify=verify, declined=declined,
                       deep=deep, search=search)
        book_open = book_open and in_book(ma)
        yield ma


def summary(plies: Sequence[MoveAnalysis]) -> dict:
    """The run summary `complete_analysis_run` stores: label counts and accuracy per side,
    from the labelled plies (so accuracy reads the same after-score the labels do)."""
    counts: dict[str, dict[str, int]] = {"white": {}, "black": {}}
    scores: list[PlyScore] = []
    for ma in plies:
        mover = "white" if " w " in ma.fen_before else "black"
        counts[mover][ma.classification] = counts[mover].get(ma.classification, 0) + 1
        scores.append(PlyScore(mover, ma.score_before_cp, ma.score_before_mate,
                               ma.score_after_cp, ma.score_after_mate))
    accuracy = game_accuracy(scores)
    return {
        side: {
            "counts": counts[side],
            "accuracy": round(accuracy[side], 1) if accuracy[side] is not None else None,
        }
        for side in ("white", "black")
    }
