"""EXPLAIN-MAP: the strata, what the card shows, and diff.py (EXPLANATIONS.md "EXPLAIN-MAP"). Made-up rows; no database, no engine."""
import json

from tools.xmap import analyse as A
from tools.xmap import common as C
from tools.xmap import diff as D
from tools.xmap import say as S


def row(**k):
    return {"card": None, "card_text": None, "grey": None, "effects": None, "compared": [], **k}


def test_why_now_takes_the_sentence_and_hides_the_effects_line():
    r = row(card="good_wins", card_text="This wins a rook.", grey="g", effects="Re1 attacks")
    assert A.shown(r, None) == (["good_wins", "effects"], ["This wins a rook.", "g", "Re1 attacks"])
    assert A.shown(r, "Their last move left it.") == (["why_now"], ["Their last move left it."])


def test_effects_alone_is_not_silent_but_gives_no_reason():
    fams, _ = A.shown(row(effects="x"), None)
    assert fams == ["effects"] and not any(f in C.SENTENCE for f in fams)
    assert A.shown(row(), None) == ([], [])


def test_speeds_and_bands():
    assert [C.speed_of(x) for x in ("60+0", "120+1", "180+0", "300+5", "600+0", "1800+0", "1/86400", None)] == \
        ["bullet", "bullet", "blitz", "rapid", "rapid", "classical", "none", "none"]
    assert [C.band(x) for x in (999, 1000, 1400, 1800, 2200, None)] == \
        ["under 1000", "1000-1399", "1400-1799", "1800-2199", "2200 and over", None]


def test_tactical_or_quiet():
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert S.tactical(start, True, ["e2e4", "e7e5", "g1f3", "b8c6"], ["d2d4", "d7d5"], [None, None]) == []
    # 1. e4 e5 2. Qh5 Nf6? 3. Qxe5+ is a pawn (quiet by ii); a queen left en prise is material
    fen = "rnbqkb1r/pppp1ppp/5n2/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR w KQkq - 2 3"
    assert any("material" in w for w in S.tactical(fen, True, ["h5f3", "b8c6"], ["a2a3", "f6h5"], [None, None]))
    assert S.tactical(start, True, [], [], [2, None]) == ["mate"]


def test_the_reply_in_a_shown_line():
    assert S.reply_in({"root": "after", "ucis": ["e7e5"]}, "e2e4") == "e7e5"
    assert S.reply_in({"root": "before", "ucis": ["e2e4", "e7e5"]}, "e2e4") == "e7e5"
    assert S.reply_in({"root": "before", "ucis": ["d2d4", "e7e5"]}, "e2e4") is None
    assert S.reply_in(None, "e2e4") is None


def base_rows():
    b = {"corpus": "his", "whose": "his", "half": "B", "phase": "endgame", "tactical": False, "tc": "blitz", "band": None, "colour": "white"}
    return [{**b, "key": "g1", "ply": 1, "label": "mistake", "loss": 0.2, "families": [], "silent": True, "text": None},
            {**b, "key": "g1", "ply": 3, "label": "mistake", "loss": 0.1, "families": ["rules"], "silent": False, "text": C.text_hash(["a"])},
            {**b, "key": "g2", "ply": 5, "label": "best", "loss": 0.0, "families": ["effects"], "silent": False, "text": C.text_hash(["b"])}]


def write(p, rows, sha):
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    p.with_suffix(".meta.json").write_text(json.dumps({"copy_sha256": sha, "sha256": "f" * 64, "code": "c"}))


def test_diff_by_stratum():
    d, extra = D.compare(base_rows(), [{"corpus": "his", "key": "g1", "ply": 1, "families": ["cost"], "text": ["new"]},
                                       {"corpus": "his", "key": "g1", "ply": 3, "families": ["rules"], "text": ["a"]},
                                       {"corpus": "his", "key": "g2", "ply": 5, "families": [], "text": None},
                                       {"corpus": "his", "key": "g9", "ply": 5, "families": [], "text": None}], ("label",))
    m, b = d[("mistake",)], d[("best",)]
    assert (m["silent_before"], m["silent_after"], m["now_speaks"], m["now_silent"], m["text_changed"]) == (1, 0, 1, 0, 0)
    assert round(m["silent_points_before"], 6) == 0.2 and m["silent_points_after"] == 0
    assert (b["now_silent"], b["now_speaks"]) == (1, 0) and extra == [("his", "g9", 5)]


def test_diff_refuses_another_copy(tmp_path, capsys):
    b, s = tmp_path / "b.jsonl", tmp_path / "s.jsonl"
    write(b, base_rows(), "one")
    write(s, [{"corpus": "his", "key": "g1", "ply": 1, "families": ["cost"], "text": ["new"]}], "two")
    assert D.main([str(s), "--baseline", str(b)]) == 2 and "refused" in capsys.readouterr().out
    write(s, [{"corpus": "his", "key": "g1", "ply": 1, "families": ["cost"], "text": ["new"]}], "one")
    assert D.main([str(s), "--baseline", str(b)]) == 0 and "all | 3" in capsys.readouterr().out
