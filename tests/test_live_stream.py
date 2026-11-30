"""ANALYSIS-1 C (ruling 3): the analysis board's live lines deepen depth by depth until the maximum, and stop on pause.

Needs Stockfish (skipped without, as the other engine tests)."""
import time

import chess
import pytest

from zugzwang.core.engine_locator import find_stockfish
from zugzwang.core.live_stream import MIN_REPORT_DEPTH, LiveStream

pytestmark = pytest.mark.skipif(find_stockfish() is None, reason="Stockfish not found")


def _stream():
    import sidecar.main as m
    events = []
    return LiveStream(m._analysis_engine_starter("test"), lambda e, d: events.append((e, d))), events


def _wait(events, cond, secs=30):
    t = time.time()
    while not cond() and time.time() - t < secs:
        time.sleep(0.05)


def test_depths_rise_to_the_maximum_then_final():
    live, events = _stream()
    try:
        live.request(chess.STARTING_FEN, 12)
        _wait(events, lambda: events and events[-1][1].get("final"))
        depths = [d["depth"] for _e, d in events]
        assert all(e == "analysis_live" for e, _d in events)
        assert depths[0] >= MIN_REPORT_DEPTH and depths[-1] == 12 and events[-1][1]["final"]
        assert depths == sorted(depths)
        last = events[-1][1]
        assert len(last["lines"]) == 3 and last["bestUci"] == last["lines"][0]["uci"][0]
        assert all(len(ln["san"]) == len(ln["uci"]) <= 6 for ln in last["lines"])
    finally:
        live.shutdown()


def test_pause_stops_reporting_and_a_new_position_supersedes():
    live, events = _stream()
    try:
        live.request(chess.STARTING_FEN, 40)
        _wait(events, lambda: len(events) >= 2)
        live.stop()
        time.sleep(0.3)
        n = len(events)
        time.sleep(1.0)
        assert len(events) == n and not any(d.get("final") for _e, d in events)
        fen = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1").fen()
        live.request(fen, 10)
        _wait(events, lambda: events[-1][1].get("final") and events[-1][1]["fen"] == fen)
        assert events[-1][1]["fen"] == fen and events[-1][1]["depth"] == 10
    finally:
        live.shutdown()
