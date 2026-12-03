"""OPEN-6 C (DESIGN.md "OPEN-6"): the repertoire (schema v31), Not covered yet, whose opening it is, the scores; the sidecar's
repertoire and Explore answers. Fixtures only (no engine, no real data)."""
from __future__ import annotations
from tests.sidecar_patch import patch_sidecar

import types
from datetime import date

import pytest

from tests.test_trainer2_sidecar import _sched, sidecar, srv  # noqa: F401  (the fixture and the module)
from zugzwang.core import repertoire as RP
from zugzwang.core.database import Database

ECO = [("C60", "Ruy Lopez", "1. e4 e5 2. Nf3 Nc6 3. Bb5"), ("B20", "Sicilian Defense", "1. e4 c5"),
       ("E61", "King's Indian Defense", "1. d4 Nf6 2. c4 g6 3. Nc3"), ("C47", "Four Knights Game", "1. e4 e5 2. Nf3 Nc6 3. Nc3 Nf6"),
       ("A40", "Queen's Pawn Game", "1. d4"), ("D00", "Queen's Pawn Game", "1. d4 d5"),
       ("C30", "King's Gambit", "1. e4 e5 2. f4"), ("C33", "King's Gambit Accepted", "1. e4 e5 2. f4 exf4")]


def U(san: str) -> tuple[str, ...]:
    u = RP.ucis_of(san)
    assert u is not None
    return u


def G(color, san, result="1-0", family=None, n=1):
    return [RP.Game(color, result, U(san), family)] * n


# ── whose opening, the defining moves ────────────────────────────────────────

def test_defining_moves_are_the_row_named_for_the_opening_the_shortest():
    assert RP.defining_moves("Ruy Lopez", ECO) == U("1. e4 e5 2. Nf3 Nc6 3. Bb5")
    assert RP.defining_moves("Queen's Pawn Game", ECO) == U("1. d4")


def test_without_a_row_of_its_own_a_variation_row_then_the_shared_moves_then_the_shortest_name():
    rows = ECO + [("D03", "Queen's Pawn Game: Torre Attack", "1. d4 d5 2. Nf3 Nf6 3. Bg5"),
                  ("A46", "Torre Attack: Classical Defense", "1. d4 Nf6 2. Nf3 e6 3. Bg5")]
    assert RP.defining_moves("Torre Attack", rows) == U("1. d4 d5 2. Nf3 Nf6 3. Bg5")
    rat = [("A41", "Rat Defense: English Rat", "", "1. d4 d6 2. c4 e5"), ("B00", "Rat Defense: Antal Defense", "", "1. e4 d6 2. d4 Nd7"),
           ("A82", "Rat Defense: Balogh Defense", "", "1. e4 d6 2. d4 f5"), ("A41", "Rat Defense: Small Center", "", "1. d4 d6 2. e4")]
    assert RP.defining_moves("Rat Defense", ECO, rat) == U("1. d4 d6 2. e4")                       # nothing shared: the shortest
    assert RP.opening_side("Rat Defense", ECO, rat) == ("black", U("1. d4 d6"))                    # cut back to Black's move


def test_whose_opening_it_is():
    assert RP.opening_side("Ruy Lopez", ECO) == ("white", U("1. e4 e5 2. Nf3 Nc6 3. Bb5"))
    assert RP.opening_side("Sicilian Defense", ECO) == ("black", U("1. e4 c5"))
    assert RP.opening_side("Four Knights Game", ECO)[0] == "black"            # 3...Nf6 ends its row
    # a Defense is Black's, its moves cut back to Black's last
    assert RP.opening_side("King's Indian Defense", ECO) == ("black", U("1. d4 Nf6 2. c4 g6"))
    assert RP.opening_side("King's Gambit Accepted", ECO) == ("black", U("1. e4 e5 2. f4 exf4"))
    # a Declined family without a row of its own: the other side's from its gambit, the gambit's move kept
    names = [("C30", "King's Gambit Declined: Keene Defense", "", "1. e4 e5 2. f4 Qh4+"),
             ("C30", "King's Gambit Declined: Classical", "", "1. e4 e5 2. f4 Bc5")]
    assert RP.opening_side("King's Gambit Declined", ECO, names) == ("black", U("1. e4 e5 2. f4"))


# ── an Explore card's first sentence (approved 2026-12-01: skip one that only restates the name and the moves) ──

def test_a_card_skips_a_first_sentence_that_only_restates_the_name_and_the_moves():
    from zugzwang.core.opening_descriptions import card_text, restates_moves
    alekhine = ("Alekhine's Defence (or the Alekhine Defence) is a chess opening that begins with the moves: 1. e4 Nf6. "
                "Black tempts White's pawns forward.")
    assert card_text(alekhine, ("Alekhine Defense", "Alekhine's Defence")) == "Black tempts White's pawns forward."
    ruy = ("The Ruy Lopez, also called the Spanish Opening or Spanish Game, is a chess opening beginning with the moves: "
           "1. e4 e5 2. Nf3 Nc6 3. Bb5. White develops the bishop.")
    assert card_text(ruy, ("Ruy Lopez", "Ruy Lopez")) == "White develops the bishop."
    hun = ("The King's Fianchetto Opening, also known as the Rat Opening, the Benko Opening, and the Hungarian Opening, is a "
           "chess opening characterized by the move: 1. g3. White's 1.g3 ranks seventh.")
    assert card_text(hun, ("Hungarian Opening", "King's Fianchetto Opening")) == "White's 1.g3 ranks seventh."
    kpg = "The King's Pawn Game is any chess opening starting with the move: 1. e4. It is the most popular opening move."
    assert card_text(kpg, ("King's Pawn Game",)) == "It is the most popular opening move."
    # a first sentence saying more stays: a namesake, what it is a variation of
    zuk = "The Zukertort Opening is a chess opening named after Johannes Zukertort that begins with the move: 1. Nf3. A flank opening."
    assert not restates_moves(zuk[:zuk.index(" A flank")], ("Zukertort Opening",))
    assert card_text(zuk, ("Zukertort Opening",)) == zuk
    semi = "The Semi-Slav Defense is a variation of the Queen's Gambit Declined, defined by 1. d4 d5 2. c4 c6 3. Nf3 Nf6 4. Nc3 e6. More."
    assert card_text(semi, ("Semi-Slav Defense",)) == semi
    # no move list: not a restatement; one sentence, or nothing after it: the card keeps it
    assert not restates_moves("The Catalan Opening is a chess opening where White plays d4 and c4.", ("Catalan Opening",))
    one = "The Torre Attack is a chess opening that begins with the moves: 1. d4 Nf6 2. Nf3 e6 3. Bg5."
    assert card_text(one, ("Torre Attack",)) == one


# ── Not covered yet ──────────────────────────────────────────────────────────

def test_a_saved_opening_answers_the_moves_its_defining_moves_pass_through():
    ruy = U("1. e4 e5 2. Nf3 Nc6 3. Bb5")
    assert RP.answers(ruy, U("1. e4 e5"))
    assert RP.answers(ruy, U("1. e4 e5 2. Nf3 Nc6"))
    assert RP.answers(ruy, U("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4"))
    assert not RP.answers(ruy, U("1. e4 e5 2. Nf3 Nf6"))
    assert not RP.answers(ruy, U("1. e4 e5 2. Nf3 d6"))
    assert not RP.answers(ruy, U("1. e4 c5"))


def test_not_covered_counts_the_shallowest_unanswered_move_from_fifty_games():
    games = (G("white", "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6", n=200) + G("white", "1. e4 c5 2. Nf3", n=60)
             + G("white", "1. e4 e5 2. Nf3 Nf6 3. Nxe5", n=55) + G("white", "1. e4 d6 2. d4", n=49)
             + G("black", "1. e4 c5", n=80))
    ruy = [U("1. e4 e5 2. Nf3 Nc6 3. Bb5")]
    gaps = RP.not_covered(games, "white", ruy)
    assert [(RP.move_label(g.moves), g.games) for g in gaps] == [("1…c5", 60), ("2…Nf6", 55)]   # 1…d6 has 49
    assert RP.after_label(gaps[1].moves) == "after 1.e4 e5 2.Nf3"
    # nothing saved: the first opponent move of every game
    assert [(RP.move_label(g.moves), g.games) for g in RP.not_covered(games, "white", [])] == [("1…e5", 255), ("1…c5", 60)]
    # saving an answer removes its row
    assert [RP.move_label(g.moves) for g in RP.not_covered(games, "white", ruy + [U("1. e4 c5")])] == ["2…Nf6"]


def test_six_rows_at_most_the_rest_in_one_line():
    moves = ["1. e4 d5", "1. e4 c5", "1. e4 e6", "1. e4 c6", "1. e4 Nf6", "1. e4 g6", "1. e4 d6", "1. e4 b6"]
    games = [g for i, m in enumerate(moves) for g in G("white", m, n=100 - i)]
    gaps = RP.not_covered(games, "white", [U("1. e4 e5")])
    assert len(gaps) == 8 and gaps[RP.MAX_ROWS].games == 94 and RP.MAX_ROWS == 6 and RP.MIN_GAMES == 50


def test_as_black_the_hint_is_your_usual_replies():
    games = G("black", "1. e4 e5", n=60) + G("black", "1. e4 c5", n=25) + G("black", "1. e4 e6", n=15)
    (gap,) = RP.not_covered(games, "black", [])
    assert RP.move_label(gap.moves) == "1.e4" and gap.games == 100
    # at most two, each in at least 15% of the games and at least 20 games: 1…e6 (15) is left out
    assert [(RP.move_label(gap.moves + (u,)), n) for u, n in RP.hint(gap)] == [("1…e5", 60), ("1…c5", 25)]
    # a saved Black opening answers 1.e4 when its moves pass through it
    assert RP.not_covered(games, "black", [U("1. e4 c5")]) == [] or all(
        RP.move_label(g.moves) != "1.e4" for g in RP.not_covered(games, "black", [U("1. e4 c5")]))


def test_with_too_few_games_there_are_no_rows():
    assert RP.not_covered(G("white", "1. e4 d5", n=49), "white", []) == []


# ── scores ───────────────────────────────────────────────────────────────────

class _File:
    def __init__(self, recs):
        self.recs = recs

    def moves(self, key):
        return self.recs.get(key, [])


def test_at_your_level_is_the_choosing_sides_score_at_the_defining_move():
    import chess
    from zugzwang.core.explorer import poly_key, poly_move
    b = chess.Board()
    b.push_san("e4")
    key, pm = poly_key(b), poly_move(b, b.parse_san("c5"))
    other = poly_move(b, b.parse_san("e5"))
    f1 = _File({key: [(pm, 100, 40, 20), (other, 500, 300, 50)]})
    f2 = _File({key: [(pm, 100, 50, 10)]})
    c = RP.level_counts([f1, f2], U("1. e4 c5"))
    assert c == (200, 90, 30)                                   # only the defining move's games, summed over the files
    assert RP.side_score(c, "white") == pytest.approx((90 + 15) / 200)
    assert RP.side_score(c, "black") == pytest.approx(1 - (90 + 15) / 200)   # 47.5 %
    assert RP.level_counts([f1, None], U("1. e4 c5")) is None   # a file not downloaded: no score


def test_you_is_your_games_named_by_the_opening_in_that_colour():
    games = (G("black", "1. e4 c5", "0-1", "Sicilian Defense", 20) + G("black", "1. e4 c5", "1/2-1/2", "Sicilian Defense", 10)
             + G("black", "1. e4 c5", "1-0", "Sicilian Defense", 10) + G("white", "1. e4 c5", "1-0", "Sicilian Defense", 5))
    assert RP.your_counts(games, "Sicilian Defense", "black") == (40, 20, 10)
    assert RP.score(40, 20, 10) == pytest.approx(0.625)
    assert RP.games_in(games, "Sicilian Defense", "white") == 5


def test_load_games_takes_your_games_against_people_of_the_last_twelve_months(tmp_path):
    db = Database(tmp_path / "g.db")
    pgn = '[Event "x"]\n\n1. e4 c5 2. Nf3 d6 1-0'
    for played, src, color in [("2026-06-01", "chesscom", "white"), ("2026-06-02", "lichess", "black"),
                               ("2026-06-03", "friends", "white"), ("2026-06-04", "local", "white"),
                               ("2025-11-30", "chesscom", "white")]:
        db.save_game(played_at=played, player_color=color, skill_level=0, result="1-0", termination="", move_count=4,
                     pgn=pgn, final_fen="", opening_eco="B50", opening_name="Sicilian Defense: Modern Variations",
                     source=src)
    db.save_game(played_at="2026-06-05", player_color="white", skill_level=0, result="1-0", termination="", move_count=1,
                 pgn='[Event "x"]\n\n1. e4 1-0', final_fen="", source="chesscom")
    db.close()
    games = RP.load_games(tmp_path / "g.db", date(2026, 12, 1))
    assert [(g.color, g.family) for g in games] == [("white", "Sicilian Defense"), ("black", "Sicilian Defense"),
                                                    ("white", "Sicilian Defense")]
    assert games[0].moves == U("1. e4 c5 2. Nf3 d6")


# ── the v31 table ────────────────────────────────────────────────────────────

def test_save_remove_change_colour_and_join(tmp_path):
    db = Database(tmp_path / "r.db")
    assert db.repertoire_save("Ruy Lopez", "white")
    assert not db.repertoire_save("Ruy Lopez", "white")                    # already saved
    assert db.repertoire_join("Sicilian Defense", "black")                 # training it: joins on its own
    assert not db.repertoire_join("Ruy Lopez", "white")
    assert {(r["family"], r["color"], r["saved"], r["how"]) for r in db.repertoire_rows()} == {
        ("Ruy Lopez", "white", 1, "saved"), ("Sicilian Defense", "black", 1, "trained")}
    assert db.repertoire_remove("Sicilian Defense", "black")
    assert not db.repertoire_join("Sicilian Defense", "black")             # removed by hand: never joins again on its own
    assert db.repertoire_save("Sicilian Defense", "black")                 # saved again by hand
    assert db.repertoire_change_color("Ruy Lopez", "white") == "black"
    rows = {(r["family"], r["color"]): r["saved"] for r in db.repertoire_rows()}
    assert rows[("Ruy Lopez", "black")] == 1 and rows[("Ruy Lopez", "white")] == 0
    with pytest.raises(ValueError):
        db.repertoire_change_color("Ruy Lopez", "white")
    db.close()


# ── the sidecar ──────────────────────────────────────────────────────────────

def _now(srv, monkeypatch):  # noqa: F811
    class _T:
        def __init__(self, target, name=None, daemon=None):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(sidecar.threading, "Thread", _T)
    monkeypatch.setattr(srv, "post_call", lambda fn: fn(), raising=False)
    out = []
    patch_sidecar(monkeypatch, sidecar, "_reply", lambda rid, r: out.append(r))
    patch_sidecar(monkeypatch, sidecar, "_reply_error", lambda rid, m: out.append({"error": m}))
    return out


def _games(srv, rows):  # noqa: F811
    for played, color, san, name, n in rows:
        for _ in range(n):
            srv._db.save_game(played_at=played, player_color=color, skill_level=0, result="1-0", termination="",
                              move_count=4, pgn=f'[Event "x"]\n\n{san} 1-0', final_fen="", opening_name=name,
                              source="chesscom")


def test_an_opening_with_a_scheduled_line_joins_and_a_removed_one_stops_counting(srv, monkeypatch):  # noqa: F811
    out = _now(srv, monkeypatch)
    srv._db_path = None                                                     # no games: Not covered yet is empty
    monkeypatch.setattr(srv, "_rp_eco_rows", lambda: ECO)
    _sched(srv._db, "C65", "Ruy Lopez: Berlin Defense", "white", 0, date(2026, 11, 30))   # due
    srv.rpc_repertoire(1)
    r = out[-1]
    assert [c["family"] for c in r["saved"]["white"]] == ["Ruy Lopez"] and r["saved"]["black"] == []
    card = r["saved"]["white"][0]
    assert card["how"] == "trained" and card["moves"] == "1. e4 e5 2. Nf3 Nc6 3. Bb5" and card["progress"]["due"] == 1
    assert card["nextDue"] == "2026-11-30"
    assert r["due"]["count"] == 1 and srv.rpc_trainer_due()["count"] == 1
    # removed: the schedule stays, the due line no longer counts (Due today, Home, Review), and it does not join again
    srv.rpc_repertoire_remove("Ruy Lopez", "white")
    assert srv.rpc_trainer_due()["count"] == 0
    assert srv._db.get_line_schedule("C65", "Ruy Lopez: Berlin Defense", "white") is not None
    srv.rpc_repertoire(2)
    assert out[-1]["saved"]["white"] == [] and out[-1]["due"]["count"] == 0
    srv.rpc_repertoire_save("Ruy Lopez", "white")
    assert srv.rpc_trainer_due()["count"] == 1


def test_not_covered_and_explore_on_the_users_games(srv, monkeypatch, tmp_path):  # noqa: F811
    out = _now(srv, monkeypatch)
    srv._db_path = tmp_path / "t.db"
    srv._openings = types.SimpleNamespace(name_after=lambda b: ("B20", "Sicilian Defense") if b.fen().startswith(
        "rnbqkbnr/pp1ppppp/8/2p5/4P3") else None)
    monkeypatch.setattr(srv, "_rp_eco_rows", lambda: ECO)
    monkeypatch.setattr(srv, "_t2_place", lambda: {"files": ["level-blitz-5"], "label": "x", "speed": "blitz"})
    monkeypatch.setattr(srv, "_explorer", lambda: {"lib": type("L", (), {"get": lambda self, s: None})()})
    _games(srv, [("2026-11-01", "white", "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6", "Ruy Lopez: Morphy Defense", 40),
                 ("2026-11-01", "white", "1. e4 c5 2. Nf3", "Sicilian Defense", 55),
                 ("2026-11-01", "black", "1. e4 e5 2. Nf3", "King's Knight Opening", 52)])
    srv.rpc_repertoire_save("Ruy Lopez", "white")
    srv.rpc_repertoire(1)
    r = out[-1]
    assert r["games"] == {"white": 95, "black": 52}
    assert r["saved"]["white"][0]["games"] == 40                             # in 40 of your games
    assert [(x["move"], x["games"], x["after"], x["opening"]) for x in r["notCovered"]["white"]["rows"]] == [
        ("1…c5", 55, "after 1.e4", "Sicilian Defense")]
    (b,) = r["notCovered"]["black"]["rows"]
    assert (b["move"], b["games"], b["opening"]) == ("1.e4", 52, None) and b["replies"] == [{"uci": "e7e5", "move": "1…e5", "games": 52}]
    srv.rpc_openings_explore(2)
    e = out[-1]
    ruy = next(f for f in e["families"] if f["name"] == "Ruy Lopez")
    assert ruy["side"] == "white" and ruy["saved"] == {"white": True, "black": False}
    assert ruy["you"]["white"] == {"games": 40, "wins": 40, "draws": 0}
    assert ruy["level"] is None and e["levelInstalled"] is False             # Your level not downloaded: no score
