"""EXPLAIN-4 B (TIMELINE.md "EXPLAIN-4 B"): the gain an "allowed by" sentence names holds on the board against every reply
(the owner's R7 of the EXPLAIN-3 set-up read), and a tactic ending in mate whose first move is not mate "leads to mate"
(his R3). Positions by FEN only (the read's rows are keyed in review/scratch/explain3/setup_read.set.txt)."""
from __future__ import annotations

from zugzwang.core import explain_setup as W
from zugzwang.core import timeline as TL


def test_version_four():
    assert TL.TIMELINE_VERSION >= 4          # 5 since EXPLAIN-5 C (tests/test_timeline_e5.py)
    assert TL.GAIN_EVERY_REPLY is True


def test_r7_skewer_where_the_king_keeps_a7_guarded_is_no_win():
    # 42...Rf7+: 43.Kc6 loses the rook (the engine's one line), but 43.Kb6 or 43.Kb8 keeps a7 guarded: Rxa7 Kxa7 is a trade
    fen = "8/R1K4p/6pk/1p3r2/8/P7/8/8 b - - 2 42"
    held = TL.gain_holds(fen, ["f5f7", "c7c6", "f7a7"], False, 5.0, ["c7", "a7"])
    assert held["ok"] is False
    assert held["named"] == "rook" and held["worst"] == 0.0
    assert held["wins"] is None


def test_a_skewer_every_reply_loses_to_holds():
    # ...Be7+: every king move leaves the rook on a3 to the bishop (a pawn may fall in return: the rook is still won)
    fen = "8/8/5b2/2K1p1p1/3PP3/R5p1/7k/8 b - - 3 62"
    held = TL.gain_holds(fen, ["f6e7", "c5d5", "e7a3"], False, 5.0, ["c5", "a3"])
    assert held["ok"] is True
    assert held["wins"] == "rook"


def test_a_mate_is_left_to_the_stored_line():
    held = TL.gain_holds("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", ["a1a8"], True, 0.0)
    assert held["ok"] is True


def _idea(fen: str, line: list[str], mate: bool, side: str = "white", tactic: dict | None = None) -> dict:
    return {"side": side, "fen": fen, "line": line, "follow_up": [], "mate": mate, "value": 0.0,
            "source": {"tactic": tactic or {"kind": "mate", "key": "", "square": "", "targets": []}}}


def _allowed() -> dict:
    return {"actor": "allowed_by", "completes": True}


def test_r3_a_mate_that_is_not_the_first_move_leads_to_mate():
    fen = "r1bqr1k1/ppp2p2/3p1bp1/7Q/2BpPN2/3P4/PPP2PPP/R3R1K1 w - - 0 14"
    line = ["h5g6", "f6g7", "g6f7", "g8h7", "f7h5", "g7h6", "h5g6", "h7h8", "g6h6"]
    assert W.setup_sentence(_allowed(), _idea(fen, line, True)) == "This allowed White's Qxg6+, which leads to mate."


def test_an_immediate_mate_still_mates():
    assert W.setup_sentence(_allowed(), _idea("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", ["a1a8"], True)) == \
        "This allowed White's Ra8#, which mates."


FORK = "r1b2bnr/ppppq1kp/8/3P1QP1/2BnPB2/8/PPP2PP1/RN2K2R w KQ - 1 13"
FORK_LINE = ["f4e5", "e7e5", "f5e5", "g7f7", "e5d4"]


def test_a_smaller_target_that_falls_is_named_instead():
    # Be5+ forks the king on g7 and the knight on d4 (Black has only Nf6, Qf6 and Qxe5); the line's first capture after it is
    # the queen's (13...Qxe5 14.Qxe5+), but 13...Nf6 keeps the queen, so the queen does not fall against every reply; against
    # every reply something worth at least the knight less a pawn falls (the knight after Nf6, the queen after Qf6 or Qxe5):
    # the record names the knight
    held = TL.gain_holds(FORK, FORK_LINE, False, 3.0, ["d4", "g7"])
    assert held["named"] == "queen"
    assert held["ok"] is True and held["wins"] == "knight"


def test_the_piece_the_record_checked_is_the_one_named():
    tac = {"kind": "fork", "key": "Be5+", "square": "e5", "targets": ["d4", "g7"]}
    plain = _idea(FORK, FORK_LINE, False, tactic=tac)
    assert W.setup_sentence(_allowed(), plain) == "This allowed White's fork Be5+, which wins the queen."
    checked = _idea(FORK, FORK_LINE, False, tactic={**tac, "wins": "knight"})
    assert W.setup_sentence(_allowed(), checked) == "This allowed White's fork Be5+, which wins the knight."

