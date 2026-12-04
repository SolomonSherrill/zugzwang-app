"""EFFECTS-2B D: the selectors on constructed rows (no data, no engine)."""
import pytest

choose = pytest.importorskip("tools.effects2.choose", reason="D's selectors need numpy (EVAL-0's venv and the app's both have it)")


def row(tag, rank, size, good=True, phrase=None):
    return {"tag": tag, "rank": rank, "size2": size, "good": good, "phrase": phrase or tag}


def test_hand_main_first_then_ranks_up_to_r1():
    rows = [row("A", 11, 0.9), row("N4", 0, 0.2), row("T", 8, 0.5), row("K", 7, 0.3, good=False)]
    inc, main = choose.hand(rows, 11, 8)
    assert main == 1 and inc[0] == 1                         # the capture first (rank 0), whatever the sizes
    assert 3 in inc and 2 in inc and 0 not in inc            # T (8) and the cost (K, 7) within R1; A (11) beyond it
    assert len(inc) <= choose.MAX


def test_hand_says_nothing_when_the_best_rank_is_beyond_r0():
    assert choose.hand([row("A", 11, 0.9)], 10, 8) == ([], None)
    assert choose.hand([], 11, 8) == ([], None)


def test_by_score_threshold_and_order():
    assert choose.by_score([0.2, 0.9, 0.5], 0.4) == ([1, 2], 1)
    assert choose.by_score([0.1], 0.4) == ([], None)


def test_mate_threat_ranks_first():
    from tools.effects2 import effects as EF
    rows = [row("N3", EF.RANK["N3"], 0.4), row("M", EF.RANK["M"], 0.1), row("T", EF.RANK["T"], 0.6)]
    inc, main = choose.hand(rows, 11, 8)
    assert rows[main]["tag"] == "M"                          # T130: "the main point of t130 is threatening mate in 1"


def test_seen_games_leaves_out_the_round_being_drawn(tmp_path, monkeypatch):
    """A round's draw does not count its own earlier key file as seen, so drawing it again draws the same games (E, F)."""
    import json
    from tools.effects2 import common as E
    from tools.effects2 import marks3 as M3
    (tmp_path / "lines.key.jsonl").write_text(json.dumps({"key": "g1"}) + "\n")
    (tmp_path / "marks3.key.jsonl").write_text(json.dumps({"key": "g2"}) + "\n")
    # EFFECTS-1's read set too, in its own place under the root (review/ is not in the public tree: EFFECTS-3 E's Windows run)
    rs = tmp_path / "review" / "scratch" / "effects1" / "read.set.txt"
    rs.parent.mkdir(parents=True)
    rs.write_text("# id\tsource\tkey\tply\n1\this\tg3\t10\n")
    monkeypatch.setattr(E, "DATA", tmp_path)
    monkeypatch.setattr(M3.E1, "ROOT", tmp_path)
    seen = M3.seen_games()
    assert {"g1", "g2", "g3"} <= seen
    seen = M3.seen_games(exclude=("lines.key.jsonl",))
    assert "g2" in seen and "g1" not in seen
