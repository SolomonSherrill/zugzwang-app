"""TRAINER-2 B and C (DESIGN.md "TRAINER-2"): the line rule, the chain, the engine check, distinct lines, the user's
lines, the badge and the coverage rule, on constructed sources (positions keyed by their moves from the start)."""
from __future__ import annotations

import chess
import pytest

from zugzwang.core import trainer_lines as T


def board_of(moves: str) -> chess.Board:
    b = chess.Board()
    for s in moves.split():
        b.push_san(s)
    return b


class Fake:
    """Games per move at positions given by their SAN moves from the start: {"e4 e5": {"Nf3": 900, "Bc4": 100}}."""

    def __init__(self, table: dict[str, dict[str, int]]) -> None:
        self.by = {}
        for moves, row in table.items():
            b = board_of(moves)
            self.by[b.epd()] = {b.parse_san(s).uci(): n for s, n in row.items()}

    def stats(self, board):
        return dict(self.by.get(board.epd(), {}))


def name(eco, nm, moves):
    b = board_of(moves)
    g = chess.Board()
    out, i = [], 0
    for s in moves.split():
        if g.turn == chess.WHITE:
            out.append(f"{g.fullmove_number}. {s}")
        else:
            out.append(s)
        g.push_san(s)
        i += 1
    return (eco, nm, b.fen(), " ".join(out))


def san(L):
    return " ".join(L.san)


ELITE = Fake({
    "": {"e4": 1000},
    "e4": {"e5": 1000},
    "e4 e5": {"Nf3": 1000},
    "e4 e5 Nf3": {"Nc6": 1000},
    "e4 e5 Nf3 Nc6": {"Bb5": 900, "Bc4": 100},
    "e4 e5 Nf3 Nc6 Bb5": {"a6": 600, "Nf6": 400},
    "e4 e5 Nf3 Nc6 Bb5 a6": {"Ba4": 800, "Bxc6": 200},
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4": {"Nf6": 500},
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6": {"O-O": 400, "d3": 100},
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O": {"Be7": 300},
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7": {"Re1": 30},          # thin: under ELITE_MIN
    "e4 e5 Nf3 Nc6 Bb5 Nf6": {"O-O": 300, "d3": 100},
    "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O": {"Nxe4": 280},
    "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4": {"d4": 200},
    "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4": {"Nd6": 100},
    "e4 e5 Nf3 Nc6 Bb5 a6 Bxc6": {"dxc6": 150},
})
LEVEL = Fake({
    "e4 e5 Nf3 Nc6 Bb5": {"a6": 300, "Nf6": 200, "d6": 500},
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4": {"Nf6": 100, "b5": 150},
    "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O": {"Bc5": 60, "Nxe4": 40},
    "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Bc5": {"c3": 5},
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 b5": {"Bb3": 50},
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 b5 Bb3": {"Nf6": 30},
})
RUY = name("C60", "Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5")
BERLIN = name("C65", "Ruy Lopez: Berlin Defense", "e4 e5 Nf3 Nc6 Bb5 Nf6")
MORPHY = name("C70", "Ruy Lopez: Morphy Defense", "e4 e5 Nf3 Nc6 Bb5 a6")
EXCH = name("C68", "Ruy Lopez: Exchange Variation", "e4 e5 Nf3 Nc6 Bb5 a6 Bxc6")
RIO = name("C67", "Ruy Lopez: Berlin Defense, Rio Gambit Accepted", "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4")


@pytest.fixture(autouse=True)
def floors(monkeypatch):
    monkeypatch.setattr(T, "MIN_LINE_SHARE", 0.0)


def test_a_line_runs_past_its_name_by_the_elite_book_and_stops_where_it_thins():
    src = T.Sources(elite=ELITE)                    # no level files: the opponent's replies are the elite book's too
    x = T.extend([board_of("").parse_san("e4").uci()], chess.WHITE, src.memo())
    assert " ".join(x["san"]) == "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7"     # Re1 has 30 games, under ELITE_MIN
    assert x["stop"] == "thin" and x["named"] == 1
    assert [s["part"] for s in x["steps"]][:2] == ["name", "line"]


def test_the_opponents_replies_come_from_the_users_level_when_installed():
    src = T.Sources(elite=ELITE, level=LEVEL)
    x = T.extend([u.uci() for u in board_of("").move_stack] or ["e2e4"], chess.WHITE, src.memo())
    assert " ".join(x["san"]).startswith("e4 e5 Nf3 Nc6 Bb5 d6")             # the most common reply at the level
    berlin = T.extend(T._parse(BERLIN[3]), chess.WHITE, src.memo())
    st = berlin["steps"][7]
    assert st["san"] == "Bc5" and st["source"] == "level" and st["share"] == 0.6
    assert [o["san"] for o in st["others"]] == ["Nxe4"] and st["strong"]["san"] == "Nxe4"
    assert len(berlin["san"]) == 8 and berlin["stop"] == "thin"           # the elite book has no games after 4...Bc5


def test_main_line_replies_read_the_elite_book_only():
    src = T.Sources(elite=ELITE, level=LEVEL, replies="elite")
    x = T.extend(T._parse(RUY[3]), chess.WHITE, src.memo())
    assert x["san"][5] == "a6" and x["steps"][5]["source"] == "elite"


def test_the_engine_check_replaces_a_users_move_worse_than_an_inaccuracy():
    ch = T.Checks({board_of("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6").epd(): {"best": "d2d3", "loss": {"e1g1": 0.25, "d2d3": 0.0}}})
    src = T.Sources(elite=ELITE)
    x = T.extend(T._parse(MORPHY[3]), chess.WHITE, src.memo(), ch)
    step = x["steps"][8]
    assert step["san"] == "d3" and step["replaced"]["san"] == "O-O"
    assert all(a["san"] != "O-O" for a in step["alts"])                     # a move worse than an inaccuracy is not offered


def test_the_chain_strong_games_then_the_engines_best_move():
    strong = Fake({"e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7": {"d3": 80}})
    src = T.Sources(elite=ELITE, strong=strong)
    x = T.extend(T._parse(MORPHY[3]), chess.WHITE, src.memo())
    assert x["san"][10] == "d3" and x["steps"][10]["source"] == "strong"
    ch = T.Checks({board_of("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7").epd(): {"best": "f1e1", "loss": {"f1e1": 0.0}}})
    y = T.extend(T._parse(MORPHY[3]), chess.WHITE, T.Sources(elite=ELITE).memo(), ch)
    assert y["san"][10] == "Re1" and y["steps"][10]["source"] == "engine"
    z = T.extend(T._parse(MORPHY[3]), chess.WHITE, T.Sources(elite=ELITE, engine_fallback=False).memo(), ch)
    assert len(z["san"]) == 10 and z["stop"] == "thin"                     # before the chain: the elite book only


def test_a_users_choice_is_played_from_then_on():
    src = T.Sources(elite=ELITE)
    b = board_of("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6")
    x = T.extend(T._parse(MORPHY[3]), chess.WHITE, src.memo(), None, {b.epd(): "d2d3"})
    assert x["san"][8] == "d3" and x["steps"][8]["source"] == "choice"


def test_nested_names_that_extend_to_the_same_line_are_one_line_with_the_general_name():
    src = T.Sources(elite=ELITE)
    lines, _cov = T.build([RUY, MORPHY], chess.WHITE, src)
    assert len(lines) == 1
    assert lines[0].name == "Ruy Lopez" and lines[0].also == [("C70", "Ruy Lopez: Morphy Defense")]


def test_the_users_alternative_is_not_a_line_of_theirs_until_chosen():
    src = T.Sources(elite=ELITE)
    lines, _ = T.build([MORPHY, EXCH, BERLIN, name("C78", "Ruy Lopez: Morphy Defense, x", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6")],
                       chess.WHITE, src)
    assert {L.name for L in lines} == {"Ruy Lopez: Morphy Defense", "Ruy Lopez: Berlin Defense"}   # 4.Ba4: two lines
    b = board_of("e4 e5 Nf3 Nc6 Bb5 a6")
    lines, _ = T.build([MORPHY, EXCH, BERLIN, name("C78", "Ruy Lopez: Morphy Defense, x", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6")],
                       chess.WHITE, src, None, {b.epd(): "b5c6"})
    # the Morphy Defense's name now extends by 4.Bxc6 into the Exchange's line: one line, the general name kept
    by = {L.name: L for L in lines}
    assert set(by) == {"Ruy Lopez: Morphy Defense", "Ruy Lopez: Berlin Defense"}
    assert by["Ruy Lopez: Morphy Defense"].san[6] == "Bxc6"
    assert ("C68", "Ruy Lopez: Exchange Variation") in by["Ruy Lopez: Morphy Defense"].also
    kept, _ = T.build([MORPHY, EXCH, BERLIN], chess.WHITE, src, None, {}, keep={("C68", "Ruy Lopez: Exchange Variation")})
    assert len(kept) == 3                                                   # a scheduled line is never hidden


def test_a_most_common_reply_that_is_a_mistake_badges_the_line():
    src = T.Sources(elite=ELITE, level=LEVEL)
    ch = T.Checks({board_of("e4 e5 Nf3 Nc6 Bb5 Nf6 O-O").epd(): {"best": "f6e4", "loss": {"f6e4": 0.0, "f8c5": 0.18}}})
    lines, _ = T.build([BERLIN], chess.WHITE, src, ch)
    L = lines[0]
    assert L.steps[7]["mistake"] is True and L.mistake_ply() == 7
    ch2 = T.Checks({board_of("e4 e5 Nf3 Nc6 Bb5 Nf6 O-O").epd(): {"best": "f6e4", "loss": {"f6e4": 0.0, "f8c5": 0.04}}})
    assert T.build([BERLIN], chess.WHITE, src, ch2)[0][0].mistake_ply() is None
    # the main line's replies play 4...Nxe4 there: the level's mistake is not the line's, no badge (checker B round 1)
    main = T.build([BERLIN], chess.WHITE, T.Sources(elite=ELITE, level=LEVEL, replies="elite"), ch)[0][0]
    assert main.san[7] == "Nxe4" and main.steps[7]["mistake"] is False and main.mistake_ply() is None


def test_coverage_counts_the_opponents_choices_once_each():
    """The worked example (DESIGN.md "TRAINER-2", the coverage rule), on the level's shares after 3.Bb5: d6 50 %, a6
    30 %, Nf6 20 %; after 4.O-O in the Berlin, Bc5 60 %, Nxe4 40 %."""
    src = T.Sources(elite=ELITE, level=LEVEL)
    lines, cov = T.build([MORPHY, BERLIN, RIO], chess.WHITE, src)
    by = {L.name: L for L in lines}
    assert cov.root == 5
    berlin, rio, morphy = by["Ruy Lopez: Berlin Defense"], by["Ruy Lopez: Berlin Defense, Rio Gambit Accepted"], \
        by["Ruy Lopez: Morphy Defense"]
    assert berlin.uci[7] == "f8c5"                                          # 4...Bc5, the level's most common
    assert cov.covered({berlin.key}) == pytest.approx(0.2 * 0.6)          # 3...Nf6, then 4...Bc5: its own position
    assert cov.covered({rio.key}) == pytest.approx(0.2 * 0.4)
    assert cov.covered({berlin.key, rio.key}) == pytest.approx(0.2)        # both Berlin replies: every 3...Nf6 game once
    assert cov.covered({morphy.key}) == pytest.approx(0.3)
    assert cov.covered({morphy.key, berlin.key, rio.key}) == pytest.approx(0.5)
    assert berlin.weight == pytest.approx(0.2) and rio.weight == pytest.approx(0.2 * 0.4)


def test_an_alternative_by_the_users_own_move_adds_no_coverage():
    src = T.Sources(elite=ELITE, level=LEVEL)
    keep = {("C68", "Ruy Lopez: Exchange Variation"), ("C70", "Ruy Lopez: Morphy Defense")}
    lines, cov = T.build([MORPHY, EXCH], chess.WHITE, src, None, {}, keep)
    by = {L.name: L for L in lines}
    morphy = cov.covered({by["Ruy Lopez: Morphy Defense"].key})
    exch = cov.covered({by["Ruy Lopez: Exchange Variation"].key})
    both = cov.covered({L.key for L in lines})
    assert both == pytest.approx(max(morphy, exch)) and morphy < both     # the better of the two, not their sum


def test_needed_lists_the_users_candidates_and_the_levels_reply():
    src = T.Sources(elite=ELITE, level=LEVEL)
    lines, _ = T.build([BERLIN], chess.WHITE, src)
    todo = dict((chess.Board(f).epd(), set(m)) for f, m in T.needed(lines, chess.WHITE, src, T.Checks()))
    assert todo[board_of("e4 e5 Nf3 Nc6 Bb5 Nf6 O-O").epd()] == {"f8c5"}
    assert {"e1g1", "d2d3"} <= todo[board_of("e4 e5 Nf3 Nc6 Bb5 Nf6").epd()]


def test_needed_asks_the_engine_where_a_line_ran_out_of_the_users_moves():
    src = T.Sources(elite=ELITE)
    lines, _ = T.build([MORPHY], chess.WHITE, src)
    stop = board_of("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7")                # Re1 has 30 elite games: thin
    todo = {chess.Board(f).epd(): m for f, m in T.needed(lines, chess.WHITE, src, T.Checks())}
    assert todo[stop.epd()] == []
    off = T.Sources(elite=ELITE, engine_fallback=False)
    assert stop.epd() not in {chess.Board(f).epd() for f, _m in T.needed(lines, chess.WHITE, off, T.Checks())}


def test_the_default_colour_is_the_side_whose_move_ends_the_names_start():
    assert T.names_color([RUY, BERLIN, MORPHY]) == chess.WHITE
    assert T.names_color([name("B20", "Sicilian Defense", "e4 c5"), name("B21", "Sicilian Defense: x", "e4 c5 d4")]) \
        == chess.BLACK


def test_lines_stop_at_the_cap():
    big = Fake({})
    big.stats = lambda b: {next(iter(b.legal_moves)).uci(): 1000}
    x = T.extend(["e2e4"], chess.WHITE, T.Sources(elite=big).memo())
    assert len(x["uci"]) == T.CAP_PLIES and x["stop"] == "cap"
