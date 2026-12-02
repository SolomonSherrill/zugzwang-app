"""COACH-3 D: the coach's move, its strength by results, its moments, and a Spar game through the RPCs.

The choice and the strength are pure (no engine); the RPC game runs Stockfish (skipped without it) with Maia faked by a
fixed distribution, so no model is needed. No test reads the owner's data.
"""
from __future__ import annotations

import random
import types

import chess
import pytest

import sidecar.main as sidecar
from zugzwang.core import spar as S
from zugzwang.core import spar_game as SG
from zugzwang.core import spar_strength as ST
from zugzwang.core.database import Database


def _black(pgn: str) -> str:
    """The PGN's Black player (read through python-chess, so the test names no player in a header literal)."""
    import io
    import chess.pgn
    game = chess.pgn.read_game(io.StringIO(pgn))
    assert game is not None
    return game.headers["Black"]
from zugzwang.core.engine_locator import find_stockfish

AIMS = list(S.DEFAULT_AIMS)


def _cands(rng: random.Random, n: int = 12) -> tuple[list[S.Candidate], dict[str, float]]:
    """A made-up position: n moves with random losses (some over the cap), some pointing at an aimed item."""
    out, probs = [], {}
    for i in range(n):
        loss = rng.choice([0.0, rng.uniform(0, 0.05), rng.uniform(0.05, 0.2), rng.uniform(0.2, 0.9)])
        c = S.Candidate(f"m{i:02d}", loss, i < 8)
        if rng.random() < 0.3:
            c.threat = [rng.choice(["hangingPiece", "mateIn1", "fork"])]
        if rng.random() < 0.15:
            c.chance = ["hangingPiece"]
        out.append(c)
        probs[c.move] = rng.random() ** 3
    out[0].loss = 0.0
    tot = sum(probs.values())
    return out, {m: p / tot for m, p in probs.items()}


# ── the move: never a pointed move outside the sound set, never a gifted blunder ─────────────────────────────

def test_the_pointed_move_is_always_within_the_sound_set_and_plausible():
    rng = random.Random(1)
    pointed = 0
    for _ in range(4000):
        cands, probs = _cands(rng)
        ch = S.choose(cands, probs, AIMS, rng)
        by = {c.move: c for c in cands}
        if ch.items:
            pointed += 1
            assert ch.how == "pointed"
            assert by[ch.move].loss <= S.BUDGET                     # within the sound set
            assert probs[ch.move] >= S.CUTOFF                       # Maia rates it plausible
            assert set(ch.items) <= set(AIMS) and S.pointed_items(by[ch.move], AIMS) == ch.items
    assert pointed > 500


def test_no_coach_move_is_a_gifted_blunder():
    rng = random.Random(2)
    for _ in range(4000):
        cands, probs = _cands(rng)
        for point in (True, False):
            ch = S.choose(cands, probs, AIMS, rng, point=point)
            assert {c.move: c for c in cands}[ch.move].loss <= S.BLUNDER_CAP


def test_with_sound_all_moves_every_move_is_within_the_sound_set():
    rng = random.Random(3)
    for _ in range(4000):
        cands, probs = _cands(rng)
        ch = S.choose(cands, probs, AIMS, rng, sound_all=True)
        assert {c.move: c for c in cands}[ch.move].loss <= S.BUDGET


def test_when_a_pointed_move_exists_the_coach_plays_one():
    rng = random.Random(4)
    for _ in range(2000):
        cands, probs = _cands(rng)
        q = [c for c in cands if c.loss <= S.BUDGET and probs[c.move] >= S.CUTOFF and S.pointed_items(c, AIMS)]
        ch = S.choose(cands, probs, AIMS, rng)
        assert bool(ch.items) == bool(q)


def test_one_focus_item_aims_at_that_item_only():
    a = S.Candidate("a", 0.01, True, threat=["mateIn1"])
    b = S.Candidate("b", 0.02, True, threat=["hangingPiece"])
    ch = S.choose([a, b], {"a": 0.6, "b": 0.4}, ["threat:hangingPiece"], random.Random(0))
    assert ch.move == "b" and ch.items == ["threat:hangingPiece"]


def test_all_your_weak_spots_weighs_each_item_by_miss_rate_and_confidence():
    w = S.aim_weights([{"key": "threat:hangingPiece", "missed": 9, "total": 14, "held": 1.0},
                       {"key": "threat:mateIn1", "missed": 3, "total": 12, "held": 0.5},
                       {"key": "chance:hangingPiece", "missed": 0, "total": 0, "held": None}])
    assert w["threat:hangingPiece"] == pytest.approx(9 / 14) and w["threat:mateIn1"] == pytest.approx(0.125)
    assert w["chance:hangingPiece"] == pytest.approx((9 / 14 + 0.125) / 2)
    # two pointed moves equally likely to Maia: the heavier item's is chosen about as often as the weights say
    a = S.Candidate("a", 0.01, True)
    a.threat = ["hangingPiece"]
    b = S.Candidate("b", 0.01, True)
    b.threat = ["mateIn1"]
    probs = {"a": 0.3, "b": 0.3}
    rng = random.Random(3)
    picks = [S.choose([a, b], probs, ["threat:hangingPiece", "threat:mateIn1"], rng,
                      weights={"threat:hangingPiece": 0.6, "threat:mateIn1": 0.2}).move for _ in range(2000)]
    assert abs(picks.count("a") / 2000 - 0.75) < 0.04
    # without Maia, the heavier item first
    assert S.choose([a, b], None, ["threat:hangingPiece", "threat:mateIn1"], rng,
                    weights={"threat:hangingPiece": 0.2, "threat:mateIn1": 0.6}).move == "b"


def test_the_humanlike_opponent_does_not_point():
    a = S.Candidate("a", 0.01, True, threat=["hangingPiece"])
    b = S.Candidate("b", 0.0, True)
    seen = {S.choose([a, b], {"a": 0.01, "b": 0.99}, AIMS, random.Random(i), point=False).move for i in range(50)}
    assert "b" in seen and all(S.choose([a, b], {"a": 0.01, "b": 0.99}, AIMS, random.Random(i), point=False).items == []
                               for i in range(50))


def test_without_maia_the_cheapest_pointed_move_else_stockfishs_own_under_the_cap():
    a = S.Candidate("a", 0.0, True)
    b = S.Candidate("b", 0.04, True, threat=["hangingPiece"])
    c = S.Candidate("c", 0.02, True, threat=["hangingPiece"])
    assert S.choose([a, b, c], None, AIMS, random.Random(0), own="a").move == "c"
    d = S.Candidate("d", 0.5, False)
    ch = S.choose([a, d], None, AIMS, random.Random(0), own="d")       # its own move a blunder: one of the 8 instead
    assert ch.move == "a" and ch.how == "capped"
    assert S.choose([a, d], None, AIMS, random.Random(0), own="a").how == "stockfish"


# ── strength by results ──────────────────────────────────────────────────────────────────────────────────────

def test_the_start_for_him_from_maia_0_ds_anchor():
    assert ST.label_for(1447) == 1800 and ST.label_for(1547) == 1900
    assert ST.label_for(100) == ST.LABEL_MIN and ST.label_for(5000) == ST.LABEL_MAX


@pytest.mark.parametrize("scores,delta,moves", [
    ([], 0, []),
    ([1, 1], 0, [0, 0]),                                    # fewer than MIN_GAMES: it stays
    ([1, 1, 1], 100, [0, 0, 100]),                          # won more than half: up
    ([0, 0, 0], -100, [0, 0, -100]),                        # under a third: down
    ([1, 0, 0.5], 0, [0, 0, 0]),                            # a half: stays
    ([1, 0, 1, 0, 0], 100, [0, 0, 100, 0, 0]),              # up after 3 (2/3), then counts again from the move
    ([1, 1, 1, 1, 1, 1], 200, [0, 0, 100, 0, 0, 100]),
    ([0, 1, 0, 1, 0, 1, 0], 100, [0, 0, 0, 0, 0, 100, 0]),  # in turn: 1/3 (not under), 1/2, 2/5, then the last 5 are 3/5: up
    ([0.5, 0, 0], -100, [0, 0, -100]),                      # 1/6 < 1/3
])
def test_the_strength_moves_by_results(scores, delta, moves):
    d, _since, ms = ST.adjustment(scores)
    assert d == delta and ms == moves


def test_plan_the_target_label_and_shown_follow_the_results():
    lv = ST.Level(lichess=1447, shown=1034, approx=False, source="chesscom", speed="blitz", platform_speed="blitz",
                  sentence="your Chess.com blitz is 1034")
    p0 = ST.plan(lv, "stronger", [])
    assert p0["target"] == 1547 and p0["label"] == 1900 and p0["lastMove"] == 0
    p1 = ST.plan(lv, "stronger", [1, 1, 1])
    assert p1["target"] == 1647 and p1["label"] == 2000 and p1["shown"] > p0["shown"] and p1["lastMove"] == 100
    pe = ST.plan(lv, "equal", [])
    assert pe["target"] == 1447 and pe["label"] == 1800 and pe["shown"] < p0["shown"]


def test_the_strength_line():
    lv = ST.Level(1447, 1034, False, "chesscom", "blitz", "blitz", "")
    og = SG.OpponentGame("coach", "maia", "23m", None, "stronger", ST.plan(lv, "stronger", []), lv, "blitz")
    assert SG.strength_line(og, ST.plan(lv, "stronger", [1])).endswith(": it moves after a few games.")
    assert SG.strength_line(og, ST.plan(lv, "stronger", [1])).startswith("The coach stays ≈")
    assert SG.strength_line(og, ST.plan(lv, "stronger", [1, 1, 1])).startswith("The coach moves up to ≈")
    assert SG.strength_line(og, ST.plan(lv, "stronger", [0, 0, 0])).startswith("The coach moves down to ≈")
    assert SG.strength_line(og, ST.plan(lv, "stronger", [1, 0, 0.5])).endswith("stays ≈" + str(
        ST.plan(lv, "stronger", [1, 0, 0.5])["shown"]) + ".")


# ── moments: judged as COACH-1 judges, against the coach's next line ─────────────────────────────────────────

# White to move; Black's queen on d6 attacks the knight on e5, which nothing defends
THREAT = "6k1/5ppp/3q4/4N3/8/8/PPPP1PPP/6K1 w - - 0 20"


def _threat_moment():
    return S.SparMoment(ply=37, move="d8d6", fen_before="3q2k1/5ppp/8/4N3/8/8/PPPP1PPP/6K1 b - - 0 19", san="Qd6",
                        item="threat:hangingPiece", theme="hangingPiece", fen=THREAT, line=["d6e5"], cp_before=-50)


def test_a_threat_left_standing_is_missed():
    assert S.judge(_threat_moment(), "a2a3", ["d6e5", "g1f1"], 300) == "missed"


def test_a_threat_parried_by_defending_is_caught():
    assert S.judge(_threat_moment(), "d2d4", ["g8f8", "g1f1"], 0) == "caught"


def test_moving_the_attacked_piece_away_is_not_a_catch():
    assert S.judge(_threat_moment(), "e5f3", ["g8f8", "g1f1"], 0) == "away"


def test_a_chance_taken_is_caught_and_one_passed_over_missed():
    m = S.SparMoment(ply=10, move="x", fen_before=THREAT, san="x", item="chance:hangingPiece", theme="hangingPiece",
                     fen=THREAT, line=["e5f7"], cp_before=250)
    assert S.judge(m, "e5f7", None, None) == "caught"
    assert S.judge(m, "a2a3", ["d6e5"], 200) == "missed"          # he went from +250 to -200
    assert S.judge(m, "a2a3", ["g8f8"], -200) == "caught"         # another move that keeps it (+200)


def test_a_moment_in_a_few_words():
    m = _threat_moment()
    assert SG.describe(m) == "a loose knight on e5"
    j = SG.moment_json(m)
    assert j["moveNumber"] == 19 and j["what"] == "a loose knight on e5" and j["label"].endswith("Qd6")
    m.theme, m.item = "mateIn1", "threat:mateIn1"
    assert SG.describe(m) == "a mate-in-one threat"


def test_the_summary_line_counts_the_judged_moments():
    a, b = _threat_moment(), _threat_moment()
    a.outcome, b.outcome = "caught", "missed"
    assert S.summary_line([a, b]) == "The coach set up 2 moments. You caught 1."
    assert S.summary_line([a]) == "The coach set up 1 moment. You caught 1."
    c = _threat_moment()
    c.outcome = "away"                       # moved the attacked piece away (ruling D9a): neither, so not counted
    assert S.summary_line([a, b, c]) == "The coach set up 2 moments. You caught 1."


# ── a Spar game through the RPCs (Stockfish; Maia faked) ─────────────────────────────────────────────────────

class _SyncEngine:
    """EngineWorker's interface, running each job at once on a real Stockfish."""

    def __init__(self, eng):
        self.eng = eng
        self.last_eval = None

    def cancel(self):
        pass

    def request_custom(self, fn, on_result):
        on_result(fn(self.eng))


@pytest.fixture
def spar_server(tmp_path, monkeypatch):
    path = find_stockfish()
    if path is None:
        pytest.skip("needs Stockfish (tools/get_stockfish.sh)")
    sent = []
    monkeypatch.setattr(sidecar, "_send", lambda obj: sent.append(obj))
    s = object.__new__(sidecar.Server)
    eng = chess.engine.SimpleEngine.popen_uci(str(path))
    eng.configure({"Threads": 1, "Hash": 16})
    s._engine = _SyncEngine(eng)
    s._openings = None
    s._db = Database(tmp_path / "spar.db")
    s._db_path = tmp_path / "spar.db"
    s._coach = None
    s._spar = None
    s._skill = 3
    s.post_call = lambda fn: fn()
    s._save_practice_items = lambda items: s._db.add_practice_items(items)

    class FakeRT:
        def predict_sync(self, **kw):
            b = chess.Board(kw.get("start_fen") or chess.STARTING_FEN)
            for u in kw["moves"]:
                b.push_uci(u)
            ms = sorted(m.uci() for m in b.legal_moves)
            return [{"moves": [[u, 1.0 / len(ms)] for u in ms]}]
    s._maia_runtime = lambda: FakeRT()
    yield s, sent
    eng.quit()


def test_a_spar_game_saves_a_coach_game_with_its_record(spar_server, monkeypatch):
    s, sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {"engine": "maia", "model": "23m",
                                                                               "reason": None})
    res = s.rpc_spar_new_game(opponent="coach", color="white", time_control="300+0", option="stronger")
    assert res["opponent"]["strip"].startswith("Coach ≈") and res["opponent"]["engine"] == "maia"
    for uci in ("e2e4", "g1f3", "f1c4"):
        b = s._session.board
        mv = chess.Move.from_uci(uci)
        if s._session.over or mv not in b.legal_moves:
            break
        assert s.rpc_user_move(uci)["ok"]
    replies = [f["data"] for f in sent if f.get("event") == "engine_move"]
    assert len(replies) >= 1
    end = s.rpc_resign()["end"]
    rec = s._db.get_game(end["gameId"])
    assert rec.source == "coach" and _black(rec.pgn) == "Coach"
    sp = end["spar"]
    assert sp["opponent"] == "coach" and sp["summary"].startswith("The coach set up ")
    assert sp["strengthLine"] == f"The coach stays ≈{sp['next']['shown']}: it moves after a few games."
    row = s._db.opponent_game(end["gameId"])
    assert row["opponent"] == "coach" and row["score"] == 0.0 and row["engine"] == "maia" and row["label"] == res["opponent"]["label"]
    assert s._db.opponent_scores("coach") == [0.0]


def test_humanlike_samples_maia_plainly_mistakes_included():
    import collections
    rng = random.Random(7)
    probs = {"e2e4": 0.5, "d1h5": 0.3, "a2a3": 0.2, "zzzz": 0.9}
    legal = {"e2e4", "d1h5", "a2a3", "g1f3"}
    n = collections.Counter(S.sample_plain(probs, legal, rng) for _ in range(4000))
    assert set(n) == {"e2e4", "d1h5", "a2a3"}                 # only Maia's legal moves, each as often as Maia says
    assert abs(n["d1h5"] / 4000 - 0.3) < 0.03
    assert S.sample_plain({}, legal, rng) == "a2a3"


def test_the_humanlike_move_job_can_play_a_blunder_the_coach_never_would():
    path = find_stockfish()
    if path is None:
        pytest.skip("needs Stockfish (tools/get_stockfish.sh)")
    import chess.engine
    from zugzwang.core import spar_strength as ST
    level = ST.Level(lichess=1500, shown=1100, approx=False, source="chesscom", speed="blitz", platform_speed="blitz",
                     sentence="your Chess.com blitz is 1100")
    fen = "rnb1kbnr/pppp1ppp/8/4p3/4P2q/5N2/PPPP1PPP/RNBQKB1R b KQkq - 3 3"      # Qh4 attacked: Qxe4+? and Qxf2+?? hang it
    blunder = "h4f2"
    def predict(**_kw):
        return [{"moves": [[blunder, 1.0]]}]
    plan = {"target": 1600, "label": 1900, "shown": 1200}
    eng = chess.engine.SimpleEngine.popen_uci(str(path))
    try:
        for opponent, plays in (("humanlike", True), ("coach", False)):
            og = SG.OpponentGame(opponent=opponent, engine="maia", model="23m", reason=None, option="stronger", plan=plan,
                                 level=level, speed="blitz", aims=["threat:hangingPiece"] if opponent == "coach" else [])
            res = SG.move_job(og, fen, None, [], True, predict)(eng)
            assert (res["choice"].move == blunder) is plays, opponent
            if plays:
                assert res["choice"].loss > S.BLUNDER_CAP              # a mistake the coach's cap would refuse
    finally:
        eng.quit()


def test_a_humanlike_game_is_an_ordinary_game_named_humanlike(spar_server, monkeypatch):
    s, _sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {"engine": "maia", "model": "23m",
                                                                               "reason": None})
    res = s.rpc_spar_new_game(opponent="humanlike", color="white", time_control="600+0", option="equal")
    assert res["opponent"]["strip"].startswith("Humanlike ≈") and res["aims"] == []
    assert s.rpc_draw()["declined"] == "Draw offers open after move 30."       # ruling 8, as against Stockfish
    end = s.rpc_resign()["end"]
    rec = s._db.get_game(end["gameId"])
    assert rec.source == "local" and _black(rec.pgn) == "Humanlike"
    sp = end["spar"]
    assert sp["opponent"] == "humanlike" and "summary" not in sp and "moments" not in sp
    assert sp["strengthLine"].startswith("Humanlike stays ≈")
    assert s._db.opponent_scores("humanlike") == [0.0] and s._db.opponent_scores("coach") == []


def test_a_set_rating_is_maias_setting_and_leaves_the_adjustment_alone(spar_server, monkeypatch):
    s, _sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {"engine": "maia", "model": "23m",
                                                                               "reason": None})
    with pytest.raises(ValueError):
        s.rpc_spar_new_game(opponent="coach", color="white", time_control="600+0", option="rating", rating=2100)
    res = s.rpc_spar_new_game(opponent="humanlike", color="white", time_control="600+0", option="rating", rating=2149)
    assert res["opponent"]["strip"] == "Humanlike · Maia 2100" and res["opponent"]["label"] == 2100
    end = s.rpc_resign()["end"]
    assert end["spar"]["strengthLine"] == "Humanlike plays at Maia's 2100 setting."
    assert s._db.opponent_scores("humanlike") == []          # a set rating is not one of the adjusted games


def test_a_refused_first_download_is_said_in_its_own_words(spar_server, monkeypatch):
    from zugzwang.maia import choice as maia_choice
    s, _sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {
        "engine": "stockfish", "model": None, "reason": maia_choice.NOT_DOWNLOADED})
    why = "The humanlike model was not downloaded (the download was cancelled)."
    res = s.rpc_spar_new_game(opponent="coach", color="white", time_control="300+0", fallback_reason=why)
    assert res["opponent"]["engine"] == "stockfish" and res["opponent"]["reason"] == why


def test_without_maia_stockfish_plays_and_says_why(spar_server, monkeypatch):
    s, sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {
        "engine": "stockfish", "model": None, "reason": "The humanlike model is not downloaded."})
    res = s.rpc_spar_new_game(opponent="coach", color="black", time_control="180+2", option="equal")
    assert res["opponent"]["engine"] == "stockfish" and res["opponent"]["reason"] == "The humanlike model is not downloaded."
    assert res["engineToMove"] is True
    mv = [f["data"] for f in sent if f.get("event") == "engine_move"]
    assert len(mv) == 1 and chess.Move.from_uci(mv[0]["uci"]) in chess.Board().legal_moves
    end = s.rpc_resign()["end"]
    assert s._db.opponent_game(end["gameId"])["reason"] == "The humanlike model is not downloaded."


def test_the_coach_declines_a_draw_in_its_own_words(spar_server, monkeypatch):
    s, _sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {"engine": "maia", "model": "23m",
                                                                               "reason": None})
    s.rpc_spar_new_game(opponent="coach", color="white", time_control="300+0")
    assert s.rpc_user_move("e2e4")["ok"]
    assert s.rpc_draw()["declined"] == "Draw offers open after move 30."
    s._engine.last_eval = (s._session.board.fen(), 900, None)
    s._session.board.fullmove_number = 40
    assert s.rpc_draw()["declined"] == "The coach declined the draw."


def test_missed_moments_go_to_practice_and_the_end_lists_them(spar_server, monkeypatch):
    s, _sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {"engine": "maia", "model": "23m",
                                                                               "reason": None})
    s.rpc_spar_new_game(opponent="coach", color="white", time_control="300+0")
    m = _threat_moment()
    m.reply, m.outcome, m.answer = "a2a3", "missed", "d2d4"
    c = _threat_moment()
    c.ply, c.reply, c.outcome, c.answer = 39, "d2d4", "caught", "d2d4"
    s._spar.moments = [m, c]
    end = s.rpc_resign()["end"]
    sp = end["spar"]
    assert sp["summary"] == "The coach set up 2 moments. You caught 1."
    assert [(x["outcome"], x["practice"], x["name"]) for x in sp["moments"]] == [
        ("missed", True, "Hanging piece"), ("caught", False, "Hanging piece")]
    items = s._db.practice_items()
    assert len(items) == 1 and items[0]["kind"] == "threat" and items[0]["grp"] == "threat:hangingPiece"
    assert items[0]["ply"] == 38 and items[0]["answer_uci"] == "d2d4" and items[0]["fen"] == THREAT
    # the report marks what the coach set up, analysed or not
    rep = s.rpc_game_report(end["gameId"])
    assert rep["spar"]["summary"] == "The coach set up 2 moments. You caught 1."
    assert [(x["replyPly"], x["outcome"], x["practice"], x["what"]) for x in rep["spar"]["moments"]] == [
        (38, "missed", True, "a loose knight on e5"), (40, "caught", False, "a loose knight on e5")]


def test_an_away_moment_is_not_listed_at_the_end(spar_server, monkeypatch):
    s, _sent = spar_server
    monkeypatch.setattr("zugzwang.maia.choice.choose", lambda last_error=None: {"engine": "maia", "model": "23m",
                                                                               "reason": None})
    s.rpc_spar_new_game(opponent="coach", color="white", time_control="300+0")
    a, w = _threat_moment(), _threat_moment()
    a.reply, a.outcome = "d2d4", "caught"
    w.ply, w.reply, w.outcome = 41, "e5c4", "away"
    s._spar.moments = [a, w]
    sp = s.rpc_resign()["end"]["spar"]
    assert sp["summary"] == "The coach set up 1 moment. You caught 1."
    assert [x["outcome"] for x in sp["moments"]] == ["caught"]


def test_a_game_against_stockfish_has_no_spar_marks(spar_server):
    s, _sent = spar_server
    s.rpc_new_game(color="white", skill=1)
    end = s.rpc_resign()["end"]
    assert "spar" not in end and "spar" not in s.rpc_game_report(end["gameId"])


def test_home_leaves_games_played_here_out_of_the_win_rate_and_names_their_opponent():
    from datetime import datetime, timezone
    from zugzwang.core import home_summary as HS

    def pgn(white, black, result):
        return f'[White "{white}"]\n[Black "{black}"]\n[Result "{result}"]\n\n1. e4 {result}\n'
    rows = [
        (1, "2026-12-01T10:00:00+00:00", "white", "1-0", "checkmate", "chesscom", "blitz", pgn("me", "x", "1-0"),
         None, None, None, None, False),
        (2, "2026-12-01T11:00:00+00:00", "white", "0-1", "resignation", "coach", "blitz", pgn("me", "Coach", "0-1"),
         None, None, None, None, False),
        (3, "2026-12-01T12:00:00+00:00", "black", "1-0", "resignation", "local", "blitz",
         pgn("Humanlike", "me", "1-0"), None, None, None, None, False),
        (4, "2026-12-01T13:00:00+00:00", "white", "0-1", "resignation", "local", "blitz",
         pgn("me", "Stockfish", "0-1"), None, None, None, None, False),
    ]
    out = HS.summarize(rows, datetime(2026, 12, 2, tzinfo=timezone.utc))
    assert out["winRate"] == 100.0                          # the one Chess.com game; none played here
    assert {r["id"]: r["opponent"] for r in out["recent"]} == {1: "x", 2: "Coach", 3: "Humanlike", 4: "Stockfish"}


def test_spar_games_stay_out_of_insights(tmp_path):
    from zugzwang.core.database import InsightsFilter
    db = Database(tmp_path / "i.db")
    for src in ("local", "coach"):
        db.save_game(played_at="2026-12-01T10:00:00+00:00", player_color="white", skill_level=3, result="1-0",
                     termination="checkmate", move_count=10, pgn='[White "Player"]\n[Black "x"]\n\n1. e4 *',
                     final_fen=chess.STARTING_FEN, source=src)
    sql, params = db._insights_where(InsightsFilter(include_local=True))
    n = db._conn.execute(f"SELECT count(*) FROM games g WHERE {sql}", params).fetchone()[0]
    assert n == 1                                             # the game against Stockfish, not the coach's
    sql, params = db._insights_where(None, excluded_only=True)
    assert db._conn.execute(f"SELECT count(*) FROM games g WHERE {sql}", params).fetchone()[0] == 1
