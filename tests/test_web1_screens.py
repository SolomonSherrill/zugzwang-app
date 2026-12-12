"""WEB-1 E: the screens' data (WEB.md "WEB-1", E): the games list's rating change (the prompt's rule, nothing estimated)."""
from zugzwang.core.games_list import Row, rating_changes


def _row(id, at, source, side="white", *, rated=True, welo=None, belo=None, wdiff=None, bdiff=None, speed="blitz",
         result="1-0"):
    head = [f'[White "w{id}"]', f'[Black "b{id}"]']
    if welo is not None:
        head.append(f'[WhiteElo "{welo}"]')
    if belo is not None:
        head.append(f'[BlackElo "{belo}"]')
    if wdiff is not None:
        head.append(f'[WhiteRatingDiff "{wdiff}"]')
    if bdiff is not None:
        head.append(f'[BlackRatingDiff "{bdiff}"]')
    if source == "chesscom" and rated is not None:
        head.append(f'[Rated "{"true" if rated else "false"}"]')
    if source == "lichess" and rated is not None:
        head.append(f'[Event "{"Rated" if rated else "Casual"} blitz game"]')
    return Row(id=id, played_at=at, player_color=side, skill_level=0, ladder_version=None, result=result, termination="",
               move_count=40, opening_eco=None, opening_name=None, source=source, external_id=None, speed=speed,
               head="\n".join(head) + "\n", run_id=None, white_accuracy=None, black_accuracy=None)


def test_lichess_both_sides_from_the_diff_tags():
    out = rating_changes([_row(1, "2026-12-01T10:00:00+00:00", "lichess", wdiff="+8", bdiff="-7")])
    assert out[1] == {"white": 8, "black": -7}


def test_lichess_without_tags_or_casual_has_none():
    out = rating_changes([_row(1, "2026-12-01T10:00:00+00:00", "lichess"),
                          _row(2, "2026-12-02T10:00:00+00:00", "lichess", rated=False, wdiff="+3", bdiff="-3")])
    assert out == {}


def test_chesscom_his_own_against_his_previous_rated_game_in_the_same_class():
    rows = [
        _row(1, "2026-12-01T10:00:00+00:00", "chesscom", "white", welo=1500, belo=1490),
        _row(2, "2026-12-01T11:00:00+00:00", "chesscom", "black", welo=1700, belo=1508),            # +8 on 1500
        _row(3, "2026-12-01T12:00:00+00:00", "chesscom", "white", welo=1400, belo=1400, speed="rapid"),  # first rapid: none
        _row(4, "2026-12-01T13:00:00+00:00", "chesscom", "white", rated=False, welo=1600, belo=1600),  # unrated: none, skipped
        _row(5, "2026-12-01T14:00:00+00:00", "chesscom", "white", welo=1499, belo=1500),            # -9 on 1508
    ]
    out = rating_changes(list(reversed(rows)))       # the list's order, newest first
    assert 1 not in out and 3 not in out and 4 not in out
    assert out[2] == {"white": None, "black": 8}
    assert out[5] == {"white": -9, "black": None}


def test_chesscom_side_unknown_or_no_rating_has_none():
    rows = [_row(1, "2026-12-01T10:00:00+00:00", "chesscom", None, welo=1500, belo=1490),
            _row(2, "2026-12-01T11:00:00+00:00", "chesscom", None, welo=1510, belo=1490),
            _row(3, "2026-12-01T12:00:00+00:00", "chesscom", "white", belo=1490),
            _row(4, "2026-12-01T13:00:00+00:00", "chesscom", "white", welo=1520, belo=1490)]
    assert rating_changes(rows) == {}


def test_other_sources_never_have_one():
    assert rating_changes([_row(1, "2026-12-01T10:00:00+00:00", "imported", welo=1500, belo=1500, wdiff="+5")]) == {}


def test_home_figures_say_their_games_and_wait_for_the_minimum():
    """WEB-1 E: every figure with its sample size and a minimum before it shows (Home's average accuracy and win rate)."""
    from datetime import datetime, timezone
    from zugzwang.config import FIGURE_MIN_GAMES
    from zugzwang.core.home_summary import summarize
    pgn = '[White "a"]\n[Black "b"]\n\n1. e4 *'

    def rows(n):
        return [(i, f"2026-12-0{1 + i % 9}T10:00:00+00:00", "white", "1-0", "", "lichess", "blitz", pgn, None, None, 80.0, 70.0, 1)
                for i in range(n)]
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    few = summarize(rows(FIGURE_MIN_GAMES - 1), now)
    assert few["avgAccuracy"] is None and few["winRate"] is None
    assert few["accuracyGames"] == FIGURE_MIN_GAMES - 1 and few["winRateGames"] == FIGURE_MIN_GAMES - 1
    assert few["figureMin"] == FIGURE_MIN_GAMES
    enough = summarize(rows(FIGURE_MIN_GAMES), now)
    assert enough["avgAccuracy"] == 80.0 and enough["winRate"] == 100.0
    assert enough["accuracyGames"] == FIGURE_MIN_GAMES


def test_games_overview_counts_by_colour_losses_and_openings_with_their_games_and_minimum():
    from zugzwang.core.games_list import games_overview

    def g(i, side, result, term, opening, source="lichess"):
        r = _row(i, f"2026-12-0{1 + i % 9}T10:00:00+00:00", source, side, result=result)
        r.termination = term
        r.opening_name = opening
        return r
    rows = [g(1, "white", "1-0", "resignation", "Sicilian Defense: Najdorf"),
            g(2, "white", "0-1", "checkmate", "Sicilian Defense: Dragon"),
            g(3, "black", "1-0", "timeout", "French Defense"),
            g(4, "black", "1/2-1/2", "agreement", "French Defense"),
            g(5, "white", "1-0", "timeout", "Sicilian Defense"),
            g(6, "white", "0-1", "resignation", "Italian Game", source="local"),      # played here: out
            g(7, None, "1-0", "resignation", "Italian Game")]                          # side unknown: out
    out = games_overview(rows, 3)
    assert out["byColour"]["white"] == {"win": 2, "draw": 0, "loss": 1, "games": 3, "score": 66.7, "shown": True}
    assert out["byColour"]["black"] == {"win": 0, "draw": 1, "loss": 1, "games": 2, "score": 25.0, "shown": False}
    assert out["losses"]["games"] == 2 and out["losses"]["shown"] is False and out["losses"]["wonOnTime"] == 1
    assert {e["key"]: e["count"] for e in out["losses"]["ends"]}["checkmate"] == 1
    assert {e["key"]: e["count"] for e in out["losses"]["ends"]}["timeout"] == 1
    assert out["openings"][0] == {"color": "white", "name": "Sicilian Defense", "games": 3, "score": 66.7, "shown": True}
    assert out["openings"][1]["name"] == "French Defense" and out["openings"][1]["shown"] is False


def test_the_websites_home_takes_its_win_rate_from_reviewed_games_only():
    """WEB-1 E, the checker's round 1 (3): every figure on the website's Home rests on reviewed games."""
    from datetime import datetime, timezone

    from zugzwang.core import home_summary as HS
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    head = '[Event "x"]\n[White "a"]\n[Black "b"]\n\n'
    rows = [(i, "2026-11-0%dT10:00:00+00:00" % (i + 1), "white", "1-0", "", "lichess", "blitz", head, None, None,
             80.0 if i < 5 else None, 70.0 if i < 5 else None, i < 5) for i in range(8)]
    rows += [(8, "2026-11-09T10:00:00+00:00", "white", "0-1", "", "lichess", "blitz", head, None, None, None, None, False)]
    every = HS.summarize(rows, now)
    reviewed = HS.summarize(rows, now, reviewed_only=True)
    assert every["winRateGames"] == 9
    assert reviewed["winRateGames"] == 5
    assert reviewed["accuracyGames"] == 5
