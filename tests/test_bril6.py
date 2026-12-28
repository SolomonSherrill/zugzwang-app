"""BRIL-6 (owner, 2026-12-26; BRILLIANT.md "BRIL-6"): D, the looser X and M without obvious mates, on together as classifier version 16, and
their depth-22 searches stored per ply (`move_analyses.deep_json`). The moves of his two reads are in fixtures/bril6_cases.json: the stored
rows around each, cut short, and the depth-22 answers (tools/bril6/cases.py); the other positions are made up. No engine here."""
import importlib.util
import json
import sqlite3
from pathlib import Path

import chess
import chess.engine
import pytest

from tests.test_bril5 import RD1, RD1_LINES, RETI, RETI_LINES, RXF2, RXF2_LINES, Deep, row
from zugzwang import config as C
from zugzwang.core import analysis as A
from zugzwang.core import books
from zugzwang.core import brilliant_backfill as BB
from zugzwang.core import classification as K
from zugzwang.core import labelling as L
from zugzwang.core import move_labels as ML
from zugzwang.core import relabel
from zugzwang.core.database import Database, MoveAnalysis

ROOT = Path(__file__).resolve().parents[1]
CASES = {c["name"]: c for c in json.loads((Path(__file__).parent / "fixtures" / "bril6_cases.json").read_text())}

FIRES = ["M1", "M4", "M6", "M8", "M14", "M18", "M22", "M23", "M24", "M25", "M27"]
#: why M leaves the others out
LEFT_OUT = {"check": ["M3"], "takes a piece": ["M2", "M5", "M7", "M9", "M10", "M11", "M12", "M13", "M15", "M19"],
            "queen": ["M16", "M17", "M20", "M29", "M30", "M31"], "backrank": ["M21", "M28"], "promotion": ["M26"]}


def test_version_16_and_the_three_switches():
    assert K.CLASSIFIER_VERSION == 16 and BB.backfill_key() == "16.1"
    assert K.CONFIRMED_BETTER and C.BRILLIANT_MATE_THREAT and C.BRILLIANT_EXCHANGE_ATTACK


def case(name):
    c = CASES[name]
    plies = [MoveAnalysis(classification="", **{k: v for k, v in r.items() if k != "verify"},
                          verify_cp=r["verify"][0], verify_mate=r["verify"][1], verify_depth=r["verify"][2]) for r in c["rows"]]
    return c, plies


def label(name):
    """(label, path) of a read move, from its stored rows and the depth-22 answers."""
    c, plies = case(name)
    i, ma = c["i"], plies[c["i"]]

    def search(_m, fen):
        got = c["deep"].get(fen)
        return None if got is None else tuple(got)

    def verify(m):
        got = L.stored_verify(m)
        if got is None and m.ply == ma.ply:
            got = search(m, L._fen_after(m.fen_before, m.played_uci))
            got = None if got is None else L._neg(*got)
        return got

    ratings = tuple(c["ratings"]) if c["ratings"] else None
    out = L.label_ply(plies, i, c["final"], book_open=c["book_open"], ratings=ratings, verify=verify, search=search)
    rating = None if ratings is None else ratings[0 if " w " in ma.fen_before else 1]
    path = L.brilliant_path(ma, L.after_score(plies, i, c["final"])[:2], rating=rating, verify=verify, deep=L.deep_for(ma, verify, search))
    return out.classification, path


# ── his two reads ──
@pytest.mark.parametrize("name", FIRES)
def test_m_fires(name):
    assert label(name) == ("brilliant", "threat")


@pytest.mark.parametrize("why, name", [(w, n) for w, ns in LEFT_OUT.items() for n in ns])
def test_m_leaves_out_and_the_label_stays(why, name):
    lab, path = label(name)
    assert path != "threat" and lab == CASES[name]["off"]
    ma = case(name)[1][CASES[name]["i"]]
    b, m = chess.Board(ma.fen_before), chess.Move.from_uci(ma.played_uci)
    if why == "check":
        assert b.is_check()
    elif why == "takes a piece":
        assert b.piece_type_at(m.to_square) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
    else:
        assert L.quiet_threat(b, m) and L.threatens_mate(b, m)
        passed, mates = L.threatened_mates(b, m)
        assert {L.obvious_mate(passed, x) for x in mates} - {None} == {why}


def test_every_read_move_of_m_is_covered():
    assert sorted(FIRES + sum(LEFT_OUT.values(), []), key=lambda n: int(n[1:])) == [f"M{i}" for i in range(1, 32)]


@pytest.mark.parametrize("name", [f"X{i}" for i in range(1, 16)])
def test_x_fires(name):
    assert label(name) == ("brilliant", "eval")


def test_x_an_exchange_that_does_not_hold_at_depth_22():
    c, plies = case("N1")
    ma = plies[c["i"]]
    assert L.failure_shape(chess.Board(ma.fen_before), chess.Move.from_uci(ma.played_uci)) == "exchange"
    assert L.exchange_for_attack(ma, L.nearly_best_line(ma)) == "king"
    assert label("N1") == (c["off"], None)


@pytest.mark.parametrize("name", [f"D{i}" for i in range(2, 21)])
def test_d_the_new_label(name):
    assert CASES[name]["off"] == "excellent" and label(name)[0] == "best"


# ── M's obvious mates, each alone ──
def test_obvious_mate_each_kind():
    def kind(fen, uci):
        return L.obvious_mate(chess.Board(fen), chess.Move.from_uci(uci))
    # (i) the queen takes on a square next to the king; not a quiet queen move there, not a capture away from it
    assert kind("6k1/5ppp/5N2/8/8/3Q4/8/6K1 w - - 0 1", "d3h7") == "queen"
    assert kind("6k1/5pp1/5N2/8/8/3Q4/8/6K1 w - - 0 1", "d3h7") is None
    assert kind("3r2k1/5ppp/8/8/8/3Q4/8/6K1 w - - 0 1", "d3d8") is None
    # (ii) a rook to an empty square of the king's back rank, checking along it; not by a capture, not with the king off that rank
    assert kind("6k1/5ppp/8/8/8/8/8/3R2K1 w - - 0 1", "d1d8") == "backrank"
    assert kind("3n2k1/5ppp/8/8/8/8/8/3R2K1 w - - 0 1", "d1d8") is None
    assert kind("8/6k1/8/8/8/8/8/3R2K1 w - - 0 1", "d1d8") is None
    assert kind("3r2k1/8/8/8/8/8/5PPP/6K1 b - - 0 1", "d8d1") == "backrank"
    # (iii) a pawn promotes
    assert kind("6k1/3P1ppp/8/8/8/8/8/6K1 w - - 0 1", "d7d8q") == "promotion"


def test_one_obvious_mate_among_several_leaves_m_out(monkeypatch):
    ma, deep = row(49, RD1, "d8d1", RD1_LINES), Deep(RD1, {"d8d1": (777, None)})
    assert L.brilliant_path(ma, (527, None), rating=1200, deep=deep) == "threat"
    seen = []
    monkeypatch.setattr(L, "obvious_mate", lambda b, m: seen.append(m) or "queen")
    assert L.brilliant_path(ma, (527, None), rating=1200, deep=deep) is None and seen


def test_a_mate_already_there_before_the_move_does_not_count():
    # 1. h3 leaves Rd8# where it was
    b = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
    assert not L.threatens_mate(b, chess.Move.from_uci("h2h3"))


def test_a_pawn_may_be_taken_and_a_piece_may_not():
    b = chess.Board("6k1/5ppp/8/2rpP3/2B5/8/5PPP/4R1K1 w - d6 0 1")
    assert L.quiet_threat(b, chess.Move.from_uci("e5d6")) and L.quiet_threat(b, chess.Move.from_uci("f2f3"))
    assert not L.quiet_threat(chess.Board("6k1/5ppp/8/2n5/8/8/5PPP/2R3K1 w - - 0 1"), chess.Move.from_uci("c1c5"))


# ── X: three or five plies, together ──
def test_x_reads_both_checks_at_the_same_length(monkeypatch):
    ma = row(24, RXF2, "f5f2", RXF2_LINES)
    line = L.nearly_best_line(ma)
    for down, king, want in (({5}, {5}, "king"), ({3}, {3}, "king"), ({3}, {5}, None), ({5}, {3}, None), (set(), {3, 5}, None)):
        monkeypatch.setattr(L, "down_along_line", lambda _f, _l, k=5, d=down: k in d)
        monkeypatch.setattr(L, "goes_after_king", lambda _f, _l, k=5, d=king: k in d)
        assert L.exchange_for_attack(ma, line) == want


def test_an_exchange_that_only_escapes_stays_out():
    fen = "r2qr1k1/1bpnppbp/1p1p1np1/3P4/N1P1P3/1P1QBN2/P4PPP/1K1R1B1R b - - 0 12"
    ma = row(23, fen, "a8a4", [(181, None, "a8a4 b3a4 h7h6 a4a5 h6h5"), (150, None, "d7c5 e3c5")])
    assert L.brilliant_path(ma, (181, None), verify=lambda _m: (181, None)) is None


# ── the searches: the loop, the catch-up, the stamp, the row ──
GAME = ["d3d8", "e8d8", "d2g5"]
PGN = f'[Event "t"]\n[SetUp "1"]\n[FEN "{RETI}"]\n[Result "*"]\n\n9. Qd8+ Kxd8 10. Bg5+ *\n'
AFTER = L._fen_after(RETI, "d3d8")
BEST = L._fen_after(RETI, "d1e1")


class Engine:
    """Reti's game: depth 14 as the app stored it, depth 22 after the move (mate in 2) and after the engine's best (+1.13)."""

    def __init__(self, fail=()):
        self.deep, self.fail = [], set(fail)

    def analyse(self, board, limit, *, multipv=None, game=None, **_kw):
        fen = board.fen()
        if limit.depth == C.BRILLIANT_VERIFY_DEPTH:
            self.deep.append(fen)
            if fen in self.fail:
                raise chess.engine.EngineError("no answer")
            lines = [{AFTER: (None, -2, "e8d8"), BEST: (-113, None, "c8f5")}[fen]]
        elif fen == RETI:
            lines = RETI_LINES
        else:
            lines = {AFTER: [(None, -2, "e8d8 d2g5 d8c7 g5d8")], L._fen_after(RETI, *GAME[:2]): [(None, 2, "d2g5 d8c7 g5d8")],
                     L._fen_after(RETI, *GAME): [(None, -1, "d8c7 g5d8")]}.get(fen, [(0, None, next(iter(board.legal_moves)).uci())])
        out = []
        for cp, mate, pv in lines:
            score = chess.engine.Mate(mate) if mate is not None else chess.engine.Cp(cp)
            out.append({"score": chess.engine.PovScore(score, board.turn), "pv": [chess.Move.from_uci(u) for u in pv.split()]})
        return out


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "b.db")
    yield d
    d.close()


def review(db, engine):
    """The game analysed by the review loop and stored, as the app does."""
    gid = db.save_game(played_at="2026-12-26T00:00:00", player_color="white", skill_level=0, result="*", termination="unterminated",
                       move_count=3, pgn=PGN, final_fen=RETI, source="imported")
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    plies, done = {}, None
    for ev in A.analyze_game_plies(engine, PGN, 14):
        if ev[0] == "ply":
            plies[ev[1]] = ev[3]
        elif ev[0] == "done":
            done = ev
    db.complete_analysis_run(run, done[1], plies=list(plies.values()), final_lines=done[2])
    return run


def test_the_review_loop_searches_once_stores_and_a_relabel_agrees(db):
    eng = Engine()
    run = review(db, eng)
    assert sorted(eng.deep) == sorted([AFTER, BEST])                        # each position once
    ma = db.load_move_analyses(run)[0]
    assert ma.classification == "brilliant"
    assert (ma.verify_cp, ma.verify_mate, ma.verify_depth) == (None, 2, 22)  # the position after the move: BR-F's column
    assert json.loads(ma.deep_json) == {BEST: [-113, None, 22]}
    assert [m.deep_json for m in db.load_move_analyses(run)[1:]] == [None, None]
    assert BB.stamp_if_complete(db, run) is True                            # nothing left for the catch-up
    db._conn.isolation_level = None
    assert relabel.relabel_run(db._conn, run) == 0


def test_a_failed_search_stores_nothing_and_the_catch_up_asks_again(db):
    run = review(db, Engine(fail=[BEST]))
    ma = db.load_move_analyses(run)[0]
    assert ma.classification == "excellent" and ma.deep_json is None        # version 15's label
    assert BB.stamp_if_complete(db, run) is False
    eng = Engine()
    res = BB.compute_run(*BB.load_run(db, run), run, eng)
    assert eng.deep == [BEST] and res.deep == {0: {BEST: [-113, None, 22]}}   # the stored one is not run again
    db._conn.isolation_level = None
    assert BB.apply(db._conn, res) == 1
    ma = db.load_move_analyses(run)[0]
    assert ma.classification == "brilliant" and json.loads(ma.deep_json) == {BEST: [-113, None, 22]}
    assert db._conn.execute("SELECT brilliant_backfill FROM analysis_runs").fetchone()[0] == BB.backfill_key()


def test_a_run_from_before_gets_its_searches_from_the_catch_up(db):
    run = review(db, Engine())
    db._conn.execute("UPDATE move_analyses SET deep_json=NULL, verify_cp=NULL, verify_mate=NULL, verify_depth=NULL, classification='excellent'")
    db._conn.execute("UPDATE analysis_runs SET classifier_version=15, brilliant_backfill='15.1'")
    db._conn.commit()
    db._conn.isolation_level = None
    relabel.relabel_run(db._conn, run)
    assert db.load_move_analyses(run)[0].classification == "excellent"      # version 15's label until the searches are there
    assert BB.runs_to_backfill(db._conn) == [run]
    eng = Engine()
    BB.apply(db._conn, BB.compute_run(*BB.load_run(db, run), run, eng))
    assert sorted(eng.deep) == sorted([AFTER, BEST])
    assert db.load_move_analyses(run)[0].classification == "brilliant" and BB.runs_to_backfill(db._conn) == []


def test_a_failed_catch_up_search_leaves_the_run_for_the_next_time(db):
    run = review(db, Engine(fail=[BEST]))
    res = BB.compute_run(*BB.load_run(db, run), run, Engine(fail=[BEST]))
    db._conn.isolation_level = None
    BB.apply(db._conn, res)
    assert res.failed and BB.runs_to_backfill(db._conn) == [run]


# 17. Bxh6 (made up): BR-H's candidate and, when taking the bishop is no mistake, D's
BXH6 = "r1b1r1k1/ppp2pp1/4p2p/3qP3/2nP4/2P1BN2/P4PPP/R1Q1R1K1 w - - 4 17"


@pytest.mark.parametrize("taken, label_, asked", [(600, "brilliant", ["", "g7h6"]), (450, "best", ["", "g7h6", "best"])])
def test_the_loop_and_the_catch_up_ask_the_same_positions_each_once(db, taken, label_, asked):
    after, best = L._fen_after(BXH6, "e3h6"), L._fen_after(BXH6, "e3f4")
    names = {after: "", L._fen_after(BXH6, "e3h6", "g7h6"): "g7h6", best: "best"}
    deep22 = {"": -490, "g7h6": taken, "best": -400}

    class Eng:
        def __init__(self):
            self.deep = []

        def analyse(self, board, limit, *, multipv=None, game=None):
            fen = board.fen()
            if limit.depth == C.BRILLIANT_VERIFY_DEPTH:
                self.deep.append(names[fen])
                lines = [(deep22[names[fen]], next(iter(board.legal_moves)).uci())]
            elif fen == BXH6:
                lines = [(402, "e3f4 c4b6"), (400, "e3h6 c4b6 h6f4"), (100, "h2h3 b7b6")]
            else:
                lines = {after: [(-480, "c4b6 h6f4")]}.get(fen, [(0, next(iter(board.legal_moves)).uci())])
            return [{"score": chess.engine.PovScore(chess.engine.Cp(cp), board.turn), "pv": [chess.Move.from_uci(u) for u in pv.split()]}
                    for cp, pv in lines]

    pgn = f'[Event "t"]\n[SetUp "1"]\n[FEN "{BXH6}"]\n[Result "*"]\n\n17. Bxh6 Nb6 *\n'
    loop = Eng()
    evs = [e for e in A.analyze_game_plies(loop, pgn, 14)]
    ma = next(e[3] for e in evs if e[0] == "ply" and e[1] == 0)
    assert ma.classification == label_ and sorted(loop.deep) == sorted(asked)
    plies = [e[3] for e in evs if e[0] == "ply" and e[3].avoids_mate_json is None][:2]
    bare = [MoveAnalysis(**{**p.__dict__, "verify_cp": None, "verify_mate": None, "verify_depth": None, "declined_json": None,
                            "deep_json": None}) for p in sorted(plies, key=lambda m: m.ply)]
    later = Eng()
    res = BB.compute_run(bare, evs[-1][2], None, 1, later)
    assert sorted(later.deep) == sorted(asked) and not res.failed
    assert res.brilliants == ([0] if label_ == "brilliant" else [])


def test_two_hanging_pieces_are_asked_one_at_a_time():
    """Checker, round 2: with no answer to the first capture the second is not asked, so the catch-up asks what the loop asks."""
    fen = "rnb1kb1r/2r3pp/2p2n2/ppB1p1N1/2P1P1q1/2N2Q2/PPP3PP/R2R2K1 w - - 6 14"
    board, move = chess.Board(fen), chess.Move.from_uci("f3d3")
    assert [m.uci() for m in L.left_hanging(board, move)] == ["f8c5", "g4g5"]
    ma = MoveAnalysis(ply=0, fen_before=fen, played_uci="f3d3", best_uci="f3d3", pv_uci="f3d3", score_before_cp=100, score_before_mate=None,
                      score_after_cp=100, score_after_mate=None, second_best_uci=None, second_best_cp=None, second_best_mate=None,
                      classification="best", is_book=False)
    answers, asked = {}, []

    def deep(f):
        asked.append(f)
        return answers.get(f)
    own, first, second = (L._fen_after(fen, "f3d3", *x) for x in ((), ("f8c5",), ("g4g5",)))
    answers[own] = (-100, None)
    assert L.mate_threat(ma, board, move, deep, None) is False and second not in asked
    answers[first] = (100, None)
    assert L.mate_threat(ma, board, move, deep, None) is True and second not in asked
    answers[first] = (-900, None)
    assert L.mate_threat(ma, board, move, deep, None) is False and second in asked       # taking the first is fine: then the second


# ── a database without the column ──
def test_a_database_from_before_v38_opened_read_only_has_no_searches(tmp_path):
    p = tmp_path / "old.db"
    d = Database(p)
    run = review(d, Engine())
    d.close()
    con = sqlite3.connect(p)
    con.execute("ALTER TABLE move_analyses DROP COLUMN deep_json")
    con.execute("UPDATE meta SET value='37' WHERE key='schema_version'")
    con.commit()
    con.close()
    before = p.read_bytes()

    ro = Database(p, read_only=True)
    rows = ro.load_move_analyses(run)
    assert len(rows) == 3 and rows[0].deep_json is None and rows[0].verify_mate == 2
    assert BB.load_run(ro, run)[0][0].deep_json is None
    assert L.label_game(rows, [])[0].classification == "excellent"
    ro.close()
    assert books.relabel_for_book(p, None, write=False)["runs"] == 1
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    assert relabel.columns(con).endswith("declined_json, NULL")
    spec = importlib.util.spec_from_file_location("cls_v3_relabel", ROOT / "review/baselines/cls_v3_relabel.py")
    if spec is not None and Path(spec.origin).exists():                     # not in the public tree
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert mod.to_ma(next(iter(mod.load(con).values()))["rows"][0]).deep_json is None
    con.close()
    assert p.read_bytes() == before

    d = Database(p)                                                         # opened to write: the column comes back
    assert "deep_json" in {r[1] for r in d._conn.execute("PRAGMA table_info(move_analyses)")}
    d.close()


# ── the same rule on a dragged move and in Analysis ──
def test_a_dragged_move_asks_the_same_searches():
    lines = {0: [{"cp": c, "mate": m, "uci": pv.split()} for c, m, pv in RETI_LINES], 1: [{"cp": None, "mate": -2, "uci": ["e8d8", "d2g5", "d8c7", "g5d8"]}]}
    before = lambda j, _fen: {"lines": lines[j]} if j == 1 else ML.before_from_lines(lines[j])   # noqa: E731
    needs = ML.Needs()
    out = ML.label_line(RETI, ["d3d8"], 0, before, needs=needs)
    assert (out[0].label, out[0].checking) == ("excellent", True)
    assert set(needs.items) == {("verify", RETI, "d3d8"), ("deep", BEST, "")}
    checks = {("verify", RETI, "d3d8"): (None, 2), ("deep", BEST, ""): (-113, None)}
    out = ML.label_line(RETI, ["d3d8"], 0, before, checks=checks)
    assert (out[0].label, out[0].checking) == ("brilliant", False)
    checks[("deep", BEST, "")] = ML.FAILED
    out = ML.label_line(RETI, ["d3d8"], 0, before, checks=checks)
    assert (out[0].label, out[0].checking) == ("excellent", False)


def test_finished_positions_are_never_searched():
    ma = row(0, RETI, "d3d8", RETI_LINES)
    deep = L.deep_for(ma, lambda _m: (None, 2), lambda _m, _f: pytest.fail("searched"))
    assert deep(AFTER) == (None, -2)
    assert deep("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1") == (None, 0)
    assert deep("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1") == (0, None)
