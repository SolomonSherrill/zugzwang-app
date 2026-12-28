"""EXPLAIN-FIX-2 (owner, 2026-12-26; EXPLANATIONS.md "EXPLAIN-FIX-2", X1-X14): the plain loss is never silent, and the repaired sentences, on
positions with their stored lines (tests/fixtures/xfix2_cases.json, no ids; tools/xfix2/fixture.py). No engine."""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

import chess
import pytest

from zugzwang.core import claim_truth as T
from zugzwang.core import explain_loss as L
from zugzwang.core import explain_text as ET
from zugzwang.core.card import build_card
from zugzwang.core.compose import explain_ply_full

CASES = json.loads((Path(__file__).parent / "fixtures" / "xfix2_cases.json").read_text())
IDS = [f"{i}-{c['kind']}" for i, c in enumerate(CASES)]
WORTH = {"knight": 3, "bishop": 3, "rook": 5, "queen": 9, "pawn": 1}


def _row(fen, played, pv, score, after, label="good"):
    return {"fen_before": fen, "played_uci": played, "best_uci": pv[0] if pv else None, "pv_uci": " ".join(pv), "classification": label,
            "lines": [{"uci": pv, "cp": score[0], "mate": score[1]}] if pv else [], "score_before_cp": score[0], "score_before_mate": score[1],
            "score_after_cp": after[0], "score_after_mate": after[1], "hard_only_move": None}


def _neg(s):
    return [None if x is None else -x for x in s]


def _rows(c):
    b = chess.Board(c["fen"])
    b.push_uci(c["played"])
    rows = {10: _row(c["fen"], c["played"], c["pv"], c["sb"], c["sa"], c["label"])}
    if c["after"]:
        rows[11] = _row(b.fen(), c["after"][0], c["after"], _neg(c["sa"]), c["sa"])
    if c.get("prev"):
        rows[9] = _row(c["prev"][0], c["prev"][1], [], [None, None], [None, None])
    if c.get("prev2"):
        rows[8] = _row(c["prev2"][0], c["prev2"][1], [], [None, None], [None, None])
    return rows


def _card(c):
    rows = _rows(c)
    return build_card(rows, 10, c["side"], explain_ply_full(rows, 10, c["side"]), depth=16)


@pytest.mark.parametrize("c", CASES, ids=IDS)
def test_the_sentence_now(c):
    card = _card(c)
    assert card is not None and card["sentence"] == c["now"] and card["source"] == c["source"]


@pytest.mark.parametrize("c", [c for c in CASES if c["kind"] == "example"], ids=lambda c: c["now"][:40])
def test_the_four_examples_say_the_loss_and_the_move(c, monkeypatch):
    """The prompt's four: silent after EXPLAIN-FIX, the piece and the capture that takes it now."""
    b = chess.Board(c["fen"])
    b.push_uci(c["played"])
    r = chess.Move.from_uci(c["after"][0])
    s = _card(c)["sentence"]
    assert chess.piece_name(b.piece_type_at(r.to_square)) in s and b.san(r) in s
    monkeypatch.setattr(L, "PLAIN", False)
    monkeypatch.setattr(T, "REWORD", False)
    assert _card(c) is None                                   # the undo: as EXPLAIN-FIX left it


@pytest.mark.parametrize("c", CASES, ids=IDS)
def test_a_shown_loss_draws_only_what_is_true(c):
    card = _card(c)
    after = chess.Board(c["fen"])
    after.push_uci(c["played"])
    for m in card["marks"]:
        if m["kind"] == "square" and m["position"] == "after" and m["step"] == 0:
            pc = after.piece_at(chess.parse_square(m["sq"]))
            assert pc is not None and pc.symbol().upper() == m["piece"]
    if card["line"]:
        b = chess.Board(card["line"]["startFen"])
        for u in card["line"]["ucis"]:
            b.push_uci(u)                                     # raises on an illegal move
    assert card["why"]["groups"]


@pytest.mark.parametrize("c", [c for c in CASES if re.search(r" now (?:wins?) | would have won |^The engine's line", c["now"]) and " mate" not in c["now"]
                               and not re.search(r"(?:wins?|won) (?:your|the) ", c["now"])], ids=lambda c: c["now"][:50])       # (SHIP-2 E: whose piece, not a count)
def test_the_words_add_up_to_the_line(c):
    """"White now wins X for Y by move N": X less Y is the balance on the line at that move, counted from the board before the move."""
    s = c["now"]
    if "at least" in s:
        pytest.skip("a lower bound")
    best = "would have won" in s or s.startswith("The engine's line")
    line = c["pv"] if best else [c["played"], *c["after"]]
    r = T.replay(c["fen"], line)
    side = r.boards[0].turn if best else not r.boards[0].turn
    what = re.search(r"(?:wins?|won) (.+?)(?: by move|:|, though|\.)", s).group(1)

    def worth(t):
        n = {"a": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "the": 1, "an": 1}
        return sum(n[k] * WORTH[p] for k, p in re.findall(r"(\w+) (pawn|knight|bishop|rook|queen)s?", t))
    x, _, y = what.partition(" for ")
    net = worth(x) - worth(y)
    base = max(r.bal(0, side), 0 if best else -T.base_before({9: _rows(c).get(9)} if c.get("prev") else None, 10, r.boards[0], r.moves[0], far=False)) \
        if not best else r.bal(0, side)
    assert any(abs(r.bal(i, side) - r.bal(0, side) - net) < 1e-6 or abs(r.bal(i, side) - base - net) < 1e-6 for i in range(1, len(r.boards)))


def _plain(c) -> bool:
    b = chess.Board(c["fen"])
    me, val = b.turn, {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}

    def mat(x):
        return sum(v * (len(x.pieces(p, me)) - len(x.pieces(p, not me))) for p, v in val.items())
    start = mat(b)
    b.push_uci(c["played"])
    if not c["after"] or b.piece_type_at(chess.parse_square(c["after"][0][2:4])) in (None, 1, 6):
        return False
    downs = []
    for i, u in enumerate(c["after"][:12]):
        b.push_uci(u)
        if i % 2:
            downs.append(start - mat(b))
    return bool(downs) and min(downs) >= 3


def test_a_plain_loss_is_never_silent_whatever_the_label_or_the_reader():
    """X1's invariant on the fixture's own plain losses (the library's: tools/xfix2/say.py counts it, 0): each error label, each reader."""
    plain = [c for c in CASES if _plain(c)]
    assert len(plain) >= 10
    for c in plain:
        for label in sorted(L.ERRORS):
            for side in ("white", "black", ET.UNKNOWN_SIDE):
                card = _card({**c, "label": label, "side": side})
                assert card is not None, (c["now"], label, side)


def test_a_hung_piece_on_random_boards_is_said():
    """The same, on positions made here: a queen put where a lone minor takes it, with nothing back."""
    rng = random.Random(7)
    done = 0
    while done < 25:
        b = chess.Board(None)
        for pc in ("K", "k", "Q", "n", "P", "P", "p", "p"):
            free = [s for s in chess.SQUARES if b.piece_at(s) is None and (pc not in "Pp" or 0 < chess.square_rank(s) < 7)]
            b.set_piece_at(rng.choice(free), chess.Piece.from_symbol(pc))
        b.turn = chess.WHITE
        if not b.is_valid() or b.is_check():
            continue
        q = next(iter(b.pieces(chess.QUEEN, chess.WHITE)))
        n = next(iter(b.pieces(chess.KNIGHT, chess.BLACK)))
        for m in b.legal_moves:
            a = b.copy(stack=False)
            a.push(m)
            r = chess.Move(n, m.to_square)
            if m.from_square != q or b.is_capture(m) or a.is_check() or r not in a.legal_moves or a.attackers(chess.WHITE, m.to_square):
                continue
            line = [r.uci()]
            a.push(r)
            for _ in range(3):
                quiet = [x for x in a.legal_moves if not a.is_capture(x) and not x.promotion and not a.gives_check(x)]
                if not quiet:
                    break
                line.append(quiet[0].uci())
                a.push(quiet[0])
            best = next((x for x in b.legal_moves if x.from_square != q or x.to_square not in b.attacks(n)), None)
            if len(line) < 3 or best is None or best == m:
                continue
            c = {"fen": b.fen(), "played": m.uci(), "pv": [best.uci()], "after": line, "sb": [500, None], "sa": [-300, None], "label": "blunder", "side": "white"}
            assert "queen" in _card(c)["sentence"]
            done += 1
            break


def test_mate_words():
    """X7: "allows" only for a mate in one that was not there and that another move avoids; "now mates" for the longer ones."""
    fool = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2")
    assert T.mate_words(fool.fen(), "g2g4", ["d8h4"], 1, "e2e4") == "allows"
    there = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR w KQkq - 0 3")
    assert T.mate_words(there.fen(), "a2a3", ["d8h4"], 1, "e2e4") == "does not stop"
    assert ET.mates_now(fool.fen(), 3, "white") == "Black now mates in 3"
    assert ET.mates_now(fool.fen(), 3, "black") == "You can now mate in 3"
    assert ET.mates_now(fool.fen(), 3, ET.UNKNOWN_SIDE) == "Black now mates in 3"


def _loss(fen, sans, best, side="black", label="blunder"):
    b = chess.Board(fen)
    ucis = []
    for s in sans.split():
        ucis.append(b.push_san(s).uci())
    p = chess.Board(fen)
    pv = [p.push_san(s).uci() for s in best.split()]
    rows = _rows({"fen": fen, "played": ucis[0], "pv": pv, "sb": [-112, None], "sa": [-395, None], "label": label, "after": ucis[1:]})
    return L.loss_of(rows, 10, side)


def test_a_queen_trade_later_in_the_line_does_not_silence_a_lost_knight():
    """The second check: after 11.Qg5 Qxg5 12.Bxg5 the mover is up a queen for a half-move; the knight is lost all the same."""
    got = _loss("r1bqkb1r/pppp1ppp/5n2/1B2P3/3p4/8/PPPP1PPP/RNBQ1RK1 b kq - 0 6",
                "Ng4 Qxg4 c6 Be2 d5 Qg3 h5 d3 h4 Qg5 Qxg5 Bxg5 f6 exf6", "c6 Bc4 d5 exf6 dxc4 Re1+")
    assert got is not None and "knight" in got.text and "7.Qxg4" in got.text


def test_a_count_the_line_gives_back_is_not_said():
    """The second check: "Black now wins a pawn by move 27", the line ending 28.Rxf7, the pawn back."""
    fen = "r3r3/pp3ppp/1kn5/3R4/2p2B2/8/PPP3PP/R6K w - - 5 21"
    b = chess.Board(fen)
    line = [b.push_san(s).uci() for s in "a4 Rad8 Bd6 Ka6 h3 Ne7 Rdd1 Nf5 Bc7 Rxd1+ Rxd1 Re2 Rd7 Rxc2 Rxf7".split()]
    r = T.replay(fen, line)
    assert L.settled(r, chess.BLACK, 1, r.bal(0, chess.BLACK)) is None


def test_a_traded_queen_is_not_the_loss_named():
    """Read before round p1: "Black now takes your queen: 18...Qxc7" where the queen is taken back and what the line wins is a knight."""
    got = _loss("N2k1b1r/pQ2ppp1/4bn1p/1B1p4/3n4/5P2/PPq3PP/R1B1K1NR w KQ - 3 18",
                "Qc7+ Qxc7 Nxc7 Kxc7 Bf4+ Kd8 Bd3 Bd7 Rc1 Nc6 Bb5 Nb4 Bc7+ Ke8",
                "Bd2 Nxb5 Rc1 Qxc1+ Bxc1 Nd6 Qxa7 Bf5 Bd2 e5 Qc7+ Ke8 Bb4 Nc8 Bxf8", side="white")
    assert got.text == "Black now wins your knight, starting with 18...Qxc7."
