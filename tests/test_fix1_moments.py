"""FIX-1 B (APPROVED 2026-12-02; COACH.md "FIX-1"): Spar's judge, a trade offer is not a loose-piece threat, Practice's
retirement, the chance items' names. The two positions are the owner's Spar game of 2 Dec (his copy), plies 47 and 53:
24...Qf6 offering the queens (25.Qxf6 Bxf6) and 27...Rxe8 (28.Rxe8+ Bxe8)."""
from __future__ import annotations

import json

import chess
import pytest

from zugzwang.core import coach as CO
from zugzwang.core import practice as PR
from zugzwang.core import spar as S
from zugzwang.core.database import Database
from zugzwang.core.engine_locator import find_stockfish

# ply 47: before 24...Qf6 (d8f6), and after it (his move); his reply 25.Qxf6 (g6f6), the coach's 25...Bxf6 (g7f6)
P47_BEFORE = "r2qr1k1/pp4b1/4b1Q1/3p1p2/3P4/1PN3P1/1P2RPP1/R5K1 b - - 3 24"
P47 = "r3r1k1/pp4b1/4bqQ1/3p1p2/3P4/1PN3P1/1P2RPP1/R5K1 w - - 4 25"
# ply 53: before 27...Rxe8 (a8e8), and after it; his reply 28.Rxe8+ (e1e8), the coach's 28...Bxe8 (f7e8)
P53_BEFORE = "r3R1k1/pp3b2/5b2/3p1p2/3P4/1PN3P1/1P3PP1/4R1K1 b - - 0 27"
P53 = "4r1k1/pp3b2/5b2/3p1p2/3P4/1PN3P1/1P3PP1/4R1K1 w - - 0 28"


def _moment(ply, fen_before, move, fen, line, answer, reply):
    b = chess.Board(fen_before)
    return S.SparMoment(ply=ply, move=move, fen_before=fen_before, san=b.san(chess.Move.from_uci(move)),
                        item="threat:hangingPiece", theme="hangingPiece", fen=fen, line=line, cp_before=-300,
                        answer=answer, reply=reply, outcome="missed")


M47 = _moment(47, P47_BEFORE, "d8f6", P47, ["f6g6"], "g6f6", "g6f6")
M53 = _moment(53, P53_BEFORE, "a8e8", P53, ["e8e1"], "e1e8", "e1e8")


def test_both_are_trade_offers():
    assert CO.trade_offer(P47, ["f6g6"])          # Qxf6 Bxf6: a queen for a queen
    assert CO.trade_offer(P53, ["e8e1"])          # Rxe8+ Bxe8: a rook for a rook
    assert CO.is_trade_offer(["hangingPiece"], P47, ["f6g6"])
    assert not CO.is_trade_offer(["mateIn1"], P47, ["f6g6"])      # the rule is the loose-piece threat's


def test_a_trade_offer_keeps_its_other_themes():
    """Checker B, mismatch 1: only the loose-piece theme goes; a mate in one that also hangs a piece stays a mate in one."""
    assert CO.trade_themes(["hangingPiece"], P47, ["f6g6"]) == []
    assert CO.trade_themes(["mateIn1", "hangingPiece"], P47, ["f6g6"]) == ["mateIn1"]
    assert CO.trade_themes(["hangingPiece", "fork"], "4k3/8/8/3p4/8/8/8/4K3 w - - 0 1", ["d5c4"]) == ["hangingPiece", "fork"]


def test_a_defended_attacker_that_costs_more_to_take_is_still_a_threat():
    # a black pawn on d5 (defended by e6) attacks the white bishop on c4; Bxd5 exd5 loses the bishop for a pawn
    fen = "4k3/8/4p3/3p4/2B5/8/8/4K3 w - - 0 1"
    assert not CO.trade_offer(fen, ["d5c4"])
    # undefended, it can be taken for free: a trade offer (at least even)
    assert CO.trade_offer("4k3/8/8/3p4/2B5/8/8/4K3 w - - 0 1", ["d5c4"])


def test_his_replies_are_never_missed():
    # the stored answer, which also takes the attacking piece; the coach's next line recaptures
    assert S.answered(M47, "g6f6") and S.answered(M53, "e1e8")
    assert S.judge(M47, "g6f6", ["g7f6", "g1g2"], 0) != "missed"
    assert S.judge(M53, "e1e8", ["f7e8", "g1f1"], 0) != "missed"


def test_the_coach_line_is_counted_from_before_his_reply():
    # a reply that is neither the answer nor takes the attacker, read with the coach's recapture: the recapture of
    # what his reply took is not a gain (the line nets to level), so not missed either
    m = _moment(47, P47_BEFORE, "d8f6", P47, ["f6g6"], "c3d5", None)
    played = __import__("zugzwang.core.pv_reading", fromlist=["read_line"]).read_line(P47, ["g6f6", "g7f6"], chess.WHITE, 1)
    assert S.net_gain(played) == pytest.approx(0.0)
    # leaving the queen: the coach takes it, a real gain
    assert S.judge(m, "a1a2", ["f6g6", "a2a1"], 900) == "missed"


def test_stored_moments_are_judged_again():
    assert S.rejudged(M47) is None and S.rejudged(M53) is None        # trade offers: no moment
    js = json.dumps([M47.to_json(), M53.to_json()])
    assert S.stored_moments(js) == []


def test_the_coach_does_not_aim_at_a_trade_offer():
    path = find_stockfish()
    if path is None:
        pytest.skip("needs Stockfish (tools/get_stockfish.sh)")
    import chess.engine
    eng = chess.engine.SimpleEngine.popen_uci(str(path))
    try:
        eng.configure({"Threads": 1, "Hash": 16})
        cands = S.examine(eng, chess.Board(P47_BEFORE), {"d8f6": 0.6, "e6f7": 0.4})
        qf6 = next(c for c in cands if c.move == "d8f6")
        assert "hangingPiece" not in qf6.threat
        assert not S.pointed_items(qf6, ["threat:hangingPiece"])
    finally:
        eng.quit()


def test_retirement_plan():
    items = [(1, "g1", 10, "threat", False), (2, "g1", 12, "find", False), (3, "g2", 5, "threat", False),
             (4, "g1", 14, "threat", True)]
    made = {("g1", 12, "find"), ("g1", 14, "threat")}
    retire, revive = PR.retire_plan(items, made, judged={"g1"})
    assert retire == [1] and revive == [4]           # g2's moments are not current yet: its item is left as it is
    assert PR.spar_made_keys([(9, json.dumps([M47.to_json(), M53.to_json()]))]) == set()


def test_retired_items_leave_the_queue_and_keep_their_attempts(tmp_path):
    db = Database(tmp_path / "p.db")
    it = PR.Item(id=0, source="game", kind="threat", theme="hangingPiece", grp="threat:hangingPiece", fen=P47,
                 answer_uci="g6f6", game_key="local-9", ply=48)
    [iid] = db.add_practice_items([it])
    db.add_practice_attempt(item_id=iid, kind="threat", source="game", at="2026-12-02T10:00:00+00:00",
                            answer_uci="g6f6", correct=True, time_ms=1000, hint=False, revealed=False, loss=None,
                            session=None)
    assert db.set_practice_retired([iid], [], "coach v4") == 1
    assert db.practice_items() == [] and len(db.practice_items(retired=True)) == 1
    assert db.practice_keys_for_game("local-9") == set()
    assert len(db.practice_attempt_rows()) == 1                       # the log is kept (ruling CP1)
    assert db.set_practice_retired([], [iid], "") == 1 and len(db.practice_items()) == 1


def test_the_chance_items_names():
    assert CO.item_title("chance", "hangingPiece") == "Loose pieces you could have won"
    assert CO.item_title("chance", "fork") == "Forks you could have played"
    assert CO.item_title("chance", "knightFork") == "Knight forks you could have played"
    assert CO.item_title("threat", "fork") == "Forks against you"
    assert CO.COACH_VERSION == 4


def test_a_version_bump_reuses_the_stored_null_searches(tmp_path):
    import types
    import sidecar.main as sidecar
    from tests.test_coach_sidecar import _store
    db = Database(tmp_path / "r.db")
    _, run = _store(db)
    log = []
    runner = object.__new__(sidecar.AnalysisRunner)
    runner._engine = types.SimpleNamespace(
        analyse=lambda board, limit, game=None: log.append(board.fen()) or {"pv": []})
    first = runner._coach_row(db, run)
    searched = len(log)
    assert searched >= 2
    db.save_coach_moments([(run, CO.COACH_VERSION - 1, *first[2:])])     # the row an older version wrote
    again = runner._coach_row(db, run)
    assert len(log) == searched                                          # no search: the stored ones are reused
    assert again[3] == first[3] and again[4] == first[4]
    db._conn.execute("UPDATE coach_moments SET inputs_fp = 'other' WHERE run_id = ?", (run,))
    runner._coach_row(db, run)
    assert len(log) == 2 * searched                                      # inputs changed: searched again
