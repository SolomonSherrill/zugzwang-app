"""Labels on dragged moves and in Analysis (ANALYSIS-2 C; BRILLIANT.md and CLASSIFICATION.md "ANALYSIS-2: labels on dragged
moves and in Analysis", APPROVED 2026-11-30).

One rule, the game's own: a line of moves from a position is turned into the rows the analysis loop writes
(`analysis.analyze_game_plies`) and labelled by `labelling.label_ply`, at depth 14 (`ANALYSIS_STANDARD_DEPTH`).

- **The position before each move** comes from *before(j)*: a Review main-line position's stored row (the game's own
  analysis), else a depth-14 search with the analysis's lines (`ANALYSIS_MULTIPV`, PVs of `ANALYSIS_PV_STORE_LEN`, a new
  game per search: `search_position`), or in Analysis the live search's depth-14 answer.
- **The position after the last move** is its search (the run's "final lines", as the analysis loop's last ply).
- **Book** is the probe of the book in use, as a prefix (BOOK-PREFIX): open at the line's first labelled move as the
  caller says (Review: the game's stored rows before it), then while every move passes `labelling.in_book`.
- **Brilliant and D**: BR-F's verification, BR-H's capture searches and D's and M's positions are never run here. A candidate asks for them through
  *checks*; a search not yet run proves nothing, so the move gets the ladder's label and `checking` until the caller has
  run them in the background (`verification_search`, `declined_search`, D's and M's `position_search`) and labels the line again.
- Nothing is stored in the database.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

import chess
import chess.engine

from zugzwang import config as C
from zugzwang.core import labelling
from zugzwang.core.analysis import _extract_score, _lines_from_info
from zugzwang.core.classification import book_holds
from zugzwang.core.database import MoveAnalysis

DEPTH = C.ANALYSIS_STANDARD_DEPTH

#: A failed background search: it proves nothing, and is not asked for again.
FAILED = "failed"


def search_position(engine: chess.engine.SimpleEngine, fen: str, depth: int = DEPTH) -> list[dict]:
    """The position's lines as the analysis loop searches a position before a move: *depth*, `ANALYSIS_MULTIPV` lines,
    PVs of `ANALYSIS_PV_STORE_LEN`, a new game (python-chess sends `ucinewgame`). [] for a finished game."""
    board = chess.Board(fen)
    if not any(board.legal_moves):          # as the analysis loop: only a position with no move is not searched
        return []
    info = engine.analyse(board, chess.engine.Limit(depth=depth), multipv=C.ANALYSIS_MULTIPV, game=object())
    return _lines_from_info(info, board)


def verification_search(engine: chess.engine.SimpleEngine, fen: str, uci: str,
                        is_cancelled: Callable[[], bool] = lambda: False) -> tuple[int | None, int | None] | None:
    """BR-F's check (2), as the analysis loop runs it (`analysis._verify`): the position after the move at
    `BRILLIANT_VERIFY_DEPTH`, one line, a new game; the score from the mover's side. None when cancelled."""
    pos = chess.Board(fen)
    mover = pos.turn
    pos.push(chess.Move.from_uci(uci))
    info = _deep(engine, pos, is_cancelled)
    if info is None:
        return None
    cp, mate = _extract_score(info, mover)
    return cp, mate


def declined_search(engine: chess.engine.SimpleEngine, fen: str, uci: str, captures: Sequence[str],
                    is_cancelled: Callable[[], bool] = lambda: False) -> dict | None:
    """BR-H's capture searches, as the analysis loop runs them (`analysis._declined`): each capture of the offered
    piece at `BRILLIANT_VERIFY_DEPTH`, a new game each, {capture: [cp, mate, pv]} from the mover's side. None when
    cancelled."""
    pos = chess.Board(fen)
    pos.push(chess.Move.from_uci(uci))
    out: dict[str, list] = {}
    for u in captures:
        b = pos.copy(stack=False)
        b.push(chess.Move.from_uci(u))
        info = _deep(engine, b, is_cancelled)
        if info is None:
            return None
        cp, mate = _extract_score(info, b.turn)
        out[u] = [cp, mate, [m.uci() for m in (info.get("pv") or [])][:16]]
    return out


def position_search(engine: chess.engine.SimpleEngine, fen: str,
                    is_cancelled: Callable[[], bool] = lambda: False) -> tuple[int | None, int | None] | None:
    """A position D or M asks about (BRIL-6), as the analysis loop searches it (`analysis._search`): the score from the side to move
    there. None when cancelled."""
    board = chess.Board(fen)
    info = _deep(engine, board, is_cancelled)
    return None if info is None else _extract_score(info, board.turn)


def _deep(engine: chess.engine.SimpleEngine, board: chess.Board,
          is_cancelled: Callable[[], bool]) -> chess.engine.InfoDict | None:
    """A depth-22 search that stops when *is_cancelled* (the live lines want the engine): None then."""
    with engine.analysis(board, chess.engine.Limit(depth=C.BRILLIANT_VERIFY_DEPTH), multipv=1,
                         game=object()) as stream:
        for _ in stream:
            if is_cancelled():
                stream.stop()
                return None
        if is_cancelled():
            return None
        return dict(stream.info)


def before_from_row(ma: MoveAnalysis) -> dict:
    """A stored row's before-search, as `row` takes it."""
    return {"best_uci": ma.best_uci, "pv_uci": ma.pv_uci, "cp": ma.score_before_cp, "mate": ma.score_before_mate,
            "second_best_uci": ma.second_best_uci, "second_best_cp": ma.second_best_cp,
            "second_best_mate": ma.second_best_mate, "lines": list(ma.lines or [])}


def before_from_lines(lines: list[dict]) -> dict:
    """A search's lines as the analysis loop turns them into a row's before-search."""
    top = lines[0] if lines else None
    sec = lines[1] if len(lines) > 1 else None
    return {"best_uci": top["uci"][0] if top and top.get("uci") else None,
            "pv_uci": " ".join(top["uci"]) if top else "",
            "cp": top.get("cp") if top else None, "mate": top.get("mate") if top else None,
            "second_best_uci": sec["uci"][0] if sec and sec.get("uci") else None,
            "second_best_cp": sec.get("cp") if sec else None, "second_best_mate": sec.get("mate") if sec else None,
            "lines": lines}


def row(ply: int, fen: str, uci: str, before: dict | None, is_book: bool) -> MoveAnalysis:
    b = before or {}
    return MoveAnalysis(
        ply=ply, fen_before=fen, played_uci=uci, best_uci=b.get("best_uci"), pv_uci=b.get("pv_uci") or "",
        score_before_cp=b.get("cp"), score_before_mate=b.get("mate"), score_after_cp=None, score_after_mate=None,
        second_best_uci=b.get("second_best_uci"), second_best_cp=b.get("second_best_cp"),
        second_best_mate=b.get("second_best_mate"), classification="", is_book=is_book, lines=b.get("lines") or [])


@dataclass
class Labelled:
    index: int
    label: str
    #: a candidate (brilliant's rules, or D since BRIL-6) whose depth-22 searches have not run yet: the label may still go up
    checking: bool = False
    #: the book prefix still open after this move
    book_open_after: bool = False


@dataclass
class Needs:
    """Background searches a line's candidates ask for: ("verify", fen, uci), ("declined", fen, uci, captures) and, for D and M
    (BRIL-6), ("deep", fen, "") for a position itself."""
    items: list[tuple] = field(default_factory=list)


def positions(start_fen: str, moves: Sequence[str]) -> list[str]:
    board = chess.Board(start_fen)
    out = [board.fen()]
    for u in moves:
        board.push(chess.Move.from_uci(u))
        out.append(board.fen())
    return out


def label_line(start_fen: str, moves: Sequence[str], from_index: int,
               before: Callable[[int, str], dict | None], *,
               book_probe: Callable[[chess.Board, chess.Move], bool] | None = None,
               book_open: bool = True,
               ratings: tuple[int | None, int | None] | None = None,
               checks: dict | None = None,
               needs: Needs | None = None,
               rows_before: Sequence[MoveAnalysis] = (),
               label_from: int | None = None,
               label_to: int | None = None) -> list[Labelled]:
    """Label the moves of the line from *start_fen*, indices [label_from, label_to) (default: from *from_index* to the
    end). *before(j, fen)* is position j's before-search (`row`'s dict) or None when not searched yet; position
    len(moves) is the last move's "final lines" (its 'lines'). *rows_before*: stored rows for plies before
    *from_index* (Review's game, read by the strata that look one ply back); otherwise a ply outside the range is a row
    with its position and move only (all `label_ply` reads of plies i−1 and i+2). *book_open*: the book prefix still
    open at the first index labelled. *checks*: the background searches run so far, keyed ("verify"|"declined", fen,
    uci) or ("deep", fen, "") → the result or FAILED; a candidate whose searches are missing is added to *needs* and labelled without them
    (`checking`).

    A move is labelled once its position and the next are searched; the result lists only those, in order, and stops
    at the first that is not (the book prefix after it is not known yet)."""
    checks = checks if checks is not None else {}
    fens = positions(start_fen, moves)
    n = len(moves)
    lf = from_index if label_from is None else max(from_index, label_from)
    lt = n if label_to is None else min(n, label_to)
    befores: dict[int, dict | None] = {}

    def b(j: int) -> dict | None:
        if j not in befores:
            befores[j] = before(j, fens[j])
        return befores[j]

    plies: list[MoveAnalysis] = []
    for j in range(n):
        if j < from_index and j < len(rows_before):
            plies.append(rows_before[j])
            continue
        inside = lf <= j <= lt
        bk = bool(book_probe(chess.Board(fens[j]), chess.Move.from_uci(moves[j]))) if (
            inside and book_probe is not None) else False
        plies.append(row(j, fens[j], moves[j], b(j) if inside else None, bk))
    terminal = not any(chess.Board(fens[n]).legal_moves)
    final = b(n) if lt == n and not terminal else None
    final_lines = (final or {}).get("lines") if final is not None else None

    def known(j: int) -> bool:
        if j < n:
            return b(j) is not None
        return final is not None or terminal

    out: list[Labelled] = []
    open_ = book_open
    for i in range(lf, lt):
        if not (known(i) and known(i + 1)):
            break
        ma = plies[i]
        pending: list[tuple] = []

        def verify(m: MoveAnalysis, _p=pending):
            k = ("verify", m.fen_before, m.played_uci)
            r = checks.get(k)
            if r is None:
                _p.append(k)
                return None
            return None if r == FAILED else tuple(r)

        def declined(m: MoveAnalysis, caps: list[str], _p=pending):
            k = ("declined", m.fen_before, m.played_uci)
            r = checks.get(k)
            if r is None:
                _p.append((*k, tuple(caps)))
                return None
            return None if r == FAILED else r

        def search(_m: MoveAnalysis, fen: str, _p=pending):
            k = ("deep", fen, "")
            r = checks.get(k)
            if r is None:
                _p.append(k)
                return None
            return None if r == FAILED else tuple(r)

        lab = labelling.label_ply(plies, i, final_lines if i == n - 1 else None, book_open=open_, ratings=ratings,
                                  verify=verify, declined=declined, search=search)
        plies[i] = replace(ma, score_after_cp=lab.score_after_cp, score_after_mate=lab.score_after_mate)
        if pending and needs is not None:
            needs.items.extend(pending)
        out.append(Labelled(i, lab.classification, checking=bool(pending) and lab.classification != "brilliant",
                            book_open_after=open_ and labelling.in_book(lab)))
        open_ = open_ and labelling.in_book(lab)
    return out


def book_open_after(rows: Sequence[MoveAnalysis], upto: int) -> bool:
    """The game's book prefix still open at ply *upto*, from its stored rows (labelled: `score_after_*` the depth-14
    after-score)."""
    for ma in rows[:upto]:
        if not book_holds(ma.is_book, ma.score_before_cp, ma.score_before_mate, ma.score_after_cp,
                          ma.score_after_mate):
            return False
    return True
