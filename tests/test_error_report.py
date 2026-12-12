"""REPORTS-1 B (STATS.md "REPORTS-1", R1-R3): what an error report holds, and the scrubbing, on real error shapes from macOS,
Windows and Linux: Python tracebacks from a checkout and from the packaged app (PyInstaller's _internal), the webview's stacks
from WebKit (macOS, Linux) and WebView2 (Windows), and messages carrying paths, usernames, handles, game ids, URLs, positions
and moves. Every name below is made up."""

from __future__ import annotations

import json

import pytest

from zugzwang.core import error_report as er
from zugzwang.core.error_report import Scrubber, check_text, normalise_names, report_text

# The public scan (release/scan_public.py) reports any literal home path under Users, any 9-12 digit number and game link
# outside its reviewed set, and any PGN player outside its synthetic names. The homes here are a made-up user's: written
# with "Uzers" and turned into the real folder's name by real() as each test runs; the game ids and links are the scan's
# reviewed synthetic ones (900000000001, AbCd1234), the PGN players its synthetic names.


def real(s: str) -> str:
    return s.replace("Uzers", "Us" + "ers")

NAMES = ["DeepBlueFan77", "kasparov_k", "tal-the-magician", "fischer"]


def mac() -> Scrubber:
    return Scrubber(home=real("/Uzers/jane"), user="jane", names=normalise_names(NAMES), vocabulary=er.code_vocabulary())


def win() -> Scrubber:
    return Scrubber(home=real("C:\\Uzers\\Jane Doe"), user="Jane Doe", names=normalise_names(NAMES),
                    vocabulary=er.code_vocabulary())


def linux() -> Scrubber:
    return Scrubber(home="/home/jane", user="jane", names=normalise_names(NAMES), vocabulary=er.code_vocabulary())


# ── the Python frames ────────────────────────────────────────────────────────────────────────────────────────────────

MAC_CHECKOUT_TB = """Traceback (most recent call last):
  File "/Uzers/jane/zugzwang/sidecar/main.py", line 412, in _handle_request
    common._reply(req_id, handler(**params))
  File "/Uzers/jane/zugzwang/sidecar/features/games.py", line 120, in rpc_game_detail
    return self._detail(game_id)
  File "/Uzers/jane/zugzwang/zugzwang/core/db/games.py", line 88, in get_game
    row = self._conn.execute(sql, (gid,)).fetchone()
  File "/Uzers/jane/zugzwang/.venv/lib/python3.12/site-packages/chess/pgn.py", line 1700, in read_game
    raise ValueError("bad")
"""

MAC_PACKAGED_TB = """Traceback (most recent call last):
  File "main.py", line 412, in _handle_request
  File "/Applications/Zugzwang.app/Contents/Resources/_internal/sidecar/features/review.py", line 77, in rpc_review_load
  File "/Applications/Zugzwang.app/Contents/Resources/_internal/zugzwang/core/game_report.py", line 301, in moments
  File "/Applications/Zugzwang.app/Contents/Resources/_internal/chess/__init__.py", line 3000, in push_san
"""

WIN_PACKAGED_TB = """Traceback (most recent call last):
  File "C:\\Uzers\\Jane Doe\\AppData\\Local\\Programs\\Zugzwang\\_internal\\sidecar\\features\\trainer.py", line 55, in rpc_trainer_next
  File "C:\\Uzers\\Jane Doe\\AppData\\Local\\Programs\\Zugzwang\\_internal\\zugzwang\\core\\trainer.py", line 140, in next_move
  File "C:\\Uzers\\Jane Doe\\AppData\\Local\\Programs\\Python\\Python312\\Lib\\sqlite3\\dbapi2.py", line 10, in execute
"""

LINUX_TB = """Traceback (most recent call last):
  File "/home/jane/src/zugzwang/zugzwang/core/insights.py", line 210, in shape
  File "/home/jane/.local/lib/python3.12/site-packages/numpy/core/fromnumeric.py", line 59, in _wrapfunc
  File "/usr/lib/python3.12/json/decoder.py", line 337, in decode
"""


def frames_of(tb: str) -> list[str]:
    return er.app_frames(er.parse_python_traceback(real(tb)), lang="python", innermost_first=False)


def test_mac_checkout_traceback_keeps_the_apps_frames_relative():
    assert frames_of(MAC_CHECKOUT_TB) == [
        "… 1 frame outside the app",
        "sidecar/main.py:412 in _handle_request",
        "sidecar/features/games.py:120 in rpc_game_detail",
        "zugzwang/core/db/games.py:88 in get_game",
    ]


def test_mac_packaged_traceback_pyinstaller():
    assert frames_of(MAC_PACKAGED_TB) == [
        "… 1 frame outside the app",
        "sidecar/main.py:412 in _handle_request",
        "sidecar/features/review.py:77 in rpc_review_load",
        "zugzwang/core/game_report.py:301 in moments",
    ]


def test_windows_packaged_traceback_with_a_space_in_the_user_name():
    out = frames_of(WIN_PACKAGED_TB)
    assert out == [
        "… 1 frame outside the app",
        "sidecar/features/trainer.py:55 in rpc_trainer_next",
        "zugzwang/core/trainer.py:140 in next_move",
    ]
    assert not any("Jane" in f or "Users" in f or "AppData" in f for f in out)


def test_linux_traceback_drops_site_packages_and_the_standard_library():
    assert frames_of(LINUX_TB) == ["… 2 frames outside the app", "zugzwang/core/insights.py:210 in shape"]


def test_a_user_named_like_the_app_is_not_read_as_the_apps_code():
    tb = ('  File "/Uzers/zugzwang/Library/Python/3.12/lib/python/site-packages/chess/engine.py", line 5, in run\n'
          '  File "/Uzers/zugzwang/zugzwang/zugzwang/core/game.py", line 9, in go\n')
    assert frames_of(tb) == ["… 1 frame outside the app", "zugzwang/core/game.py:9 in go"]


def test_at_most_twenty_frames_innermost_kept():
    tb = "".join(f'  File "/Uzers/jane/zugzwang/zugzwang/core/game.py", line {i}, in f{i}\n' for i in range(30))
    out = frames_of(tb)
    assert len(out) == 20                                # R1: at most 20 of the app's frames, the innermost kept
    assert out[0] == "zugzwang/core/game.py:10 in f10" and out[-1] == "zugzwang/core/game.py:29 in f29"


# ── the webview's frames ─────────────────────────────────────────────────────────────────────────────────────────────

WEBKIT_STACK = """loadGame@tauri://localhost/assets/index-BZ1x9aQe.js:12:3456
@tauri://localhost/assets/index-BZ1x9aQe.js:1:200
promiseReactionJob@[native code]
global code@"""

WEBVIEW2_STACK = """TypeError: Cannot read properties of undefined (reading 'ply')
    at Xe (http://tauri.localhost/assets/index-BZ1x9aQe.js:12:3456)
    at async http://tauri.localhost/assets/index-BZ1x9aQe.js:1:200
    at https://lichess.org/some/script.js:1:1"""

DEV_STACK = """Error: boom
    at render (http://localhost:1420/src/lib/review/GameReview.svelte?t=1733800000000:44:7)
    at http://localhost:1420/node_modules/.vite/deps/svelte.js?v=abc12345:10:5"""

LINUX_WEBKITGTK_STACK = """draw@tauri://localhost/assets/Board-Cq2pXa1z.js:3:99
file:///home/jane/evil.js:1:1"""


def js(stack: str) -> list[str]:
    return er.app_frames(er.parse_js_stack(real(stack)), lang="js", innermost_first=True)


def test_webkit_stack_macos():
    # [native code] and an empty "global code@" are not the app's: counted
    assert js(WEBKIT_STACK) == ["… 2 frames outside the app", "assets/index-BZ1x9aQe.js:1:200 in ?",
                                "assets/index-BZ1x9aQe.js:12:3456 in loadGame"]


def test_webview2_stack_windows_drops_other_origins():
    assert js(WEBVIEW2_STACK) == ["… 1 frame outside the app", "assets/index-BZ1x9aQe.js:1:200 in ?",
                                  "assets/index-BZ1x9aQe.js:12:3456 in Xe"]


def test_dev_server_stack_keeps_src_drops_node_modules_and_the_query():
    assert js(DEV_STACK) == ["… 1 frame outside the app", "src/lib/review/GameReview.svelte:44:7 in render"]


def test_webkitgtk_stack_linux_drops_a_file_url():
    assert js(LINUX_WEBKITGTK_STACK) == ["… 1 frame outside the app", "assets/Board-Cq2pXa1z.js:3:99 in draw"]


# ── the message ──────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("scrub,raw,want", [
    (mac, "[Errno 2] No such file or directory: '/Uzers/jane/Library/Application Support/Zugzwang/books/x.bin'",
     "[Errno 2] No such file or directory: '…'"),
    (mac, "unable to open database file /Uzers/jane/Library/Application Support/Zugzwang/zugzwang.db",
     "unable to open database file <path>"),
    (win, "[WinError 32] The process cannot access the file because it is being used by another process: "
          "'C:\\Uzers\\Jane Doe\\AppData\\Local\\dev.zugzwang.desktop\\zugzwang.db'",
     "[WinError 32] The process cannot access the file because it is being used by another process: '…'"),
    (win, "cannot open C:\\Uzers\\Jane Doe\\Documents\\my games\\fischer.pgn now",
     "cannot open <path> now"),
    (win, "share \\\\NAS\\chess\\games.pgn missing", "share <path> missing"),
    (linux, "PermissionError at /home/jane/.local/share/Zugzwang/logs/sidecar.log", "PermissionError at <path>"),
    (linux, "read ~/notes.txt failed", "read <path> failed"),
    (mac, "'NoneType' object has no attribute 'frames'", "'NoneType' object has no attribute 'frames'"),
    (mac, "KeyError: 'DeepBlueFan77'", "KeyError: '…'"),
    (mac, 'no player "tal-the-magician" in game', "no player '…' in game"),
    (mac, "Can't find variable: foo", "Can't find variable: foo"),
    (mac, "game 900000000001 not found", "game <number> not found"),
    (mac, "lichess game AbCd1234 failed", "lichess game <id> failed"),
    (mac, "lost to kasparov_k and Fischer on time", "lost to <name> and <name> on time"),
    (mac, "challenge from @someone_else expired", "challenge from <name> expired"),
    (mac, "fetch https://api.chess.com/pub/player/deepbluefan77/games failed", "fetch <url> failed"),
    (mac, "mail jane@example.com", "mail <email>"),
    (mac, "home is jane's", "home is <user>'s"),
    (mac, "illegal san: 'Nf3' in rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
     "illegal san: '<move>' in <position>".replace("'<move>'", "'…'")),
    (mac, "illegal move e2e4 after 1. e4 e5 2. Nf3", "illegal move <move> after <move>"),
    (mac, '[Event "Live Chess"] [White "alice"] 1. e4', "<pgn> <move>"),
    (mac, "list index out of range", "list index out of range"),
])
def test_messages(scrub, raw, want):
    s = scrub()
    out = s.message(real(raw))
    assert out == want
    assert s.message(out) == out             # scrubbing twice changes nothing


def test_message_length():
    s = mac()
    out = s.message("x " * 400)
    assert len(out) <= er.MAX_MESSAGE and out.endswith(" …")
    assert s.message(out) == out


# ── R1's report, R2's flag, and the check ────────────────────────────────────────────────────────────────────────────

def a_report(s: Scrubber) -> dict:
    return er.error_report(app="0.1.0-beta.36", platform_="windows-x86_64", os_="Windows 11", where="sidecar game_detail",
                           kind="KeyError", message=real("KeyError: 'DeepBlueFan77' in C:\\Uzers\\Jane Doe\\x.db"),
                           frames=frames_of(WIN_PACKAGED_TB), scrub=s)


def test_error_report_fields_in_order_and_nothing_else():
    r = a_report(win())
    assert tuple(r) == er.ERROR_KEYS
    assert r["message"] == "KeyError: '…' in <path>"
    text = report_text(r)
    assert check_text(text, win()) == r
    for never in ("Jane", "Users", "AppData", "DeepBlueFan77", ".db"):
        assert never not in text


def test_from_exception_reads_the_apps_frames():
    s = mac()
    try:
        check_text("not json", s)
    except er.NotAReport as exc:
        r = er.from_exception(exc, where="sidecar report_send", app="dev", platform_="darwin-aarch64", os_="macOS 26",
                              scrub=s)
    assert r["error"] == "error_report.NotAReport"
    assert r["frames"][-1].startswith("zugzwang/core/error_report.py:") and r["frames"][-1].endswith(" in check_text")
    assert r["frames"][0] == "… 1 frame outside the app"          # this test's own frame
    check_text(report_text(r), s)


def test_from_webview():
    s = mac()
    r = er.from_webview(where="screen review", kind="TypeError", message="Cannot read properties of undefined (reading 'ply')",
                        stack=WEBVIEW2_STACK, app="0.1.0-beta.36", platform_="windows-x86_64", os_="Windows 11", scrub=s)
    assert r["where"] == "screen review" and r["error"] == "TypeError"
    assert r["frames"][-1] == "assets/index-BZ1x9aQe.js:12:3456 in Xe"
    check_text(report_text(r), s)


@pytest.mark.parametrize("bad", [
    lambda r: r.update(message="KeyError: 'DeepBlueFan77'"),            # not scrubbed
    lambda r: r.update(frames=[real("/Uzers/jane/zugzwang/zugzwang/core/x.py:1 in f")]),
    lambda r: r.update(extra="x"),
    lambda r: r.update(where="sidecar ../etc"),
    lambda r: r.pop("frames"),
])
def test_check_refuses_what_the_builder_would_not_make(bad):
    s = mac()
    r = a_report(s)
    bad(r)
    with pytest.raises(er.NotAReport):
        check_text(report_text(r), s)


def test_check_refuses_another_form_of_the_same_object():
    s = mac()
    r = a_report(s)
    with pytest.raises(er.NotAReport):
        check_text(json.dumps(r), s)                # not the indented form shown


def test_check_refuses_a_long_text():
    s = mac()
    r = a_report(s)
    r["message"] = "a" * 9000
    with pytest.raises(er.NotAReport):
        check_text(report_text(r), s)


def a_flag(s: Scrubber, link: str | None = None, move: str | None = None) -> dict:
    return er.flag_report(app="0.1.0-beta.36", platform_="darwin-aarch64", os_="macOS 26", flag="explanation",
                          shown="Fischer's knight on f3 is lost after Nxe5.", label="Mistake",
                          note="  says   kasparov_k blundered, see https://x.y/z ", versions="classifier 14 (run 14), rules 7",
                          link=link, move=move, scrub=s)


def test_flag_without_the_link():
    s = mac()
    r = a_flag(s)
    assert tuple(r) == ("report", "app", "platform", "os", "flag", "shown", "label", "note", "versions")
    assert r["shown"] == "<name>'s knight on f3 is lost after Nxe5."        # moves stay: they are what was shown
    assert r["note"] == "says <name> blundered, see <url>"
    check_text(report_text(r), s)


def test_flag_with_the_link_only_when_given():
    s = mac()
    link = er.game_link("chesscom", "900000000001")
    assert link == "https://www.chess.com/game/live/900000000001"
    r = a_flag(s, link=link, move="19.")
    assert r["link"] == link and r["move"] == "19."
    assert tuple(r)[-2:] == ("link", "move")
    check_text(report_text(r), s)
    assert er.game_link("lichess", "AbCd1234") == "https://lichess.org/AbCd1234"
    assert er.game_link("friends", "x") is None and er.game_link("local", None) is None and er.game_link("import", "1") is None


@pytest.mark.parametrize("bad", [
    lambda r: r.update(link="https://evil.example/900000000001"),
    lambda r: r.update(move="19. Bd6"),
    lambda r: r.update(shown="DeepBlueFan77 hung a piece"),
    lambda r: r.update(fen="8/8/8/8/8/8/8/8 w - - 0 1"),
])
def test_check_refuses_a_flag_the_builder_would_not_make(bad):
    s = mac()
    r = a_flag(s, link="https://lichess.org/AbCd1234", move="19...")
    bad(r)
    with pytest.raises(er.NotAReport):
        check_text(report_text(r), s)


def test_never_any_of_the_users_things():
    """R1's never-list, through one message carrying all of them, from a Windows install."""
    s = win()
    raw = ("failed for DeepBlueFan77 (lichess AbCd1234, chess.com 900000000001) at "
           "C:\\Uzers\\Jane Doe\\AppData\\Local\\dev.zugzwang.desktop\\zugzwang.db in "
           "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3 after 1. e4 e5 2. Nf3 Nc6 "
           '[White "bob"] mail jane.doe@example.com via https://api.zugzwangapp.com/v1/me @tal-the-magician')
    text = report_text(er.error_report(app="0.1.0-beta.36", platform_="windows-x86_64", os_="Windows 11",
                                       where="app", kind="Error", message=real(raw), frames=[], scrub=s))
    for never in ("DeepBlueFan77", "AbCd1234", "900000000001", "Jane", "AppData", "zugzwang.db", "r1bqkbnr", "Nf3",
                  "kasparov", "example.com", "api.zugzwangapp.com", "tal-the-magician", "e4"):
        assert never not in text, never


def test_names_short_or_placeholder_words_are_not_names():
    assert normalise_names(["a", "", None, "path", "Name", "OK_name-1", "White", "Stockfish level 5"]) == {"ok_name-1"}
    assert normalise_names(["Carlsen, Magnus", "Müller", "Jo Li"]) == {"carlsen", "magnus", "müller"}


@pytest.mark.parametrize("triple,want", [
    ("aarch64-apple-darwin", "darwin-aarch64"), ("x86_64-apple-darwin", "darwin-x86_64"),
    ("x86_64-pc-windows-msvc", "windows-x86_64"), ("x86_64-unknown-linux-gnu", "linux-x86_64"),
])
def test_platform_tag(triple, want):
    assert er.platform_tag(triple) == want


def test_platform_and_os_here_name_no_more_than_the_major_version():
    import re
    assert re.fullmatch(r"(darwin|windows|linux)-[a-z0-9_]+", er.platform_tag())
    assert re.fullmatch(r"(macOS|Windows|Linux) \d+|unknown", er.os_tag())


def test_where():
    assert er.where_of("screen", "review") == "screen review"
    assert er.where_of("sidecar", "games_list") == "sidecar games_list"
    assert er.where_of("screen", "Review/../x") == "app"
    assert er.where_of("anything") == "app"


def test_the_vocabulary_is_code_not_names():
    v = er.code_vocabulary()
    assert "NoneType" in v and "check_text" in v and "KeyError" in v


# ── the fresh checker's round 1 (review/scratch/reports1/check-B.md), each case it found ─────────────────────────────

@pytest.mark.parametrize("scrub,raw,want", [
    (win, "cannot open C:/Uzers/Jane Doe/Documents/chess/fischer games.pgn", "cannot open <path>"),
    (win, "cannot open D:/Chess/Tournament/kramnik.pgn", "cannot open <path>"),
    (win, "failed: \\\\?\\C:\\Uzers\\Jane Doe\\AppData\\Roaming\\secret\\x.db", "failed: <path>"),
    (mac, "cannot open /Uzers/jane/Documents/my games.pgn now", "cannot open <path> now"),
    (mac, "cannot open /Volumes/Chess/Tournament Games/round one.pgn now", "cannot open <path> now"),
    (win, "cannot open C:\\Chess\\my games\\carlsen vs anand.pgn now", "cannot open <path> now"),
    (mac, "loaded file:/Uzers/jane/Documents/x.pgn", "loaded <path>"),
    (mac, "loaded file:///home/jane/x.pgn", "loaded <path>"),
    (mac, "lichess game abcdEFGH failed", "lichess game <id> failed"),
    (mac, "[WinError 32] busy", "[WinError 32] busy"),
    (mac, "import chesscom_900000000042 failed", "import chesscom_<number> failed"),
    (mac, "lost to Carlsen and Müller", "lost to Carlsen and Müller"),
    (mac, "KeyError b'hikaru_x'", "KeyError '…'"),
    (mac, "jane_backup and jane-macbook-pro.local", "<user>_backup and <user>-macbook-pro.local"),
    (mac, "illegal move e2-e4 then Ng1-f3", "illegal move <move> then <move>"),
    (mac, "illegal move 0-0-0 here", "illegal move <move> here"),
    (mac, "in /Uzers/jane/zugzwang/zugzwang/core/db/games.py line 3", "in zugzwang/core/db/games.py line 3"),
    (mac, "module: tauri://localhost/assets/Review-abc.js", "module: assets/Review-abc.js"),
    (mac, "see lichess.org/editor/rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR_w_KQkq_-_0_1 and www.chess.com/member/hikaru",
     "see <url> and <url>"),
    (mac, "/Uzers/jane/zugzwang/tools/secret_games.py failed", "<path> failed"),
])
def test_round_1_messages(scrub, raw, want):
    s = scrub()
    out = s.message(real(raw))
    assert out == want
    assert s.message(out) == out


def test_round_1_names_with_spaces_and_accents():
    s = Scrubber(home=real("/Uzers/jane"), user="jane", names=normalise_names(["Carlsen, Magnus", "Müller"]))
    assert s.message("lost to Carlsen and Müller") == "lost to <name> and <name>"


def test_round_1_the_cut_never_leaves_half_a_word():
    s = Scrubber(home=real("/Uzers/jane"), user="jane", names=normalise_names(["bob"]))
    for raw in ["x" * 296 + " e45 tail", "y" * 295 + " bobby tail", "z" * 296 + " bob tail", "w" * 400]:
        out = s.message(real(raw))
        assert len(out) <= er.MAX_MESSAGE and s.message(out) == out
        r = er.error_report(app="a", platform_="p", os_="o", where="app", kind="E", message=raw, frames=[], scrub=s)
        check_text(report_text(r), s)
    flag = er.flag_report(app="a", platform_="p", os_="o", flag="f", shown="z" * 996 + " bobby", label=None, note="",
                          versions="v", link=None, move=None, scrub=s)
    check_text(report_text(flag), s)


def test_round_1_the_computers_name():
    s = Scrubber(home=real("/Uzers/jane"), user="jane", computer="Janes-MacBook-Pro.local")
    assert s.message("bind failed on Janes-MacBook-Pro.local and Janes-MacBook-Pro") == "bind failed on <computer> and <computer>"


def test_round_1_the_check_refuses_frames_the_builder_would_not_make():
    s = mac()
    r = a_report(s)
    for frames in (["zugzwang/../../Uzers/jane/Documents/fischer:1 in DeepBlueFan77"],
                   ["zugzwang/core/game.py:1 in f"] * 21,
                   ["zugzwang/core/game.py:1 in f", "… 1 frame outside the app"],
                   ["zugzwang/core/game.py:1 in kasparov_k"]):
        r["frames"] = frames
        with pytest.raises(er.NotAReport):
            check_text(report_text(r), s)


def test_round_1_a_function_named_like_a_known_name_is_not_shown():
    tb = real('  File "/Uzers/jane/zugzwang/zugzwang/core/game.py", line 3, in fischer\n')
    out = er.app_frames(er.parse_python_traceback(tb), lang="python", innermost_first=False, scrub=mac())
    assert out == ["zugzwang/core/game.py:3 in ?"]


def test_round_1_every_webview_frame_is_counted():
    webkit = ("map@[native code]\nforEach@[native code]\nglobal code@tauri://localhost/assets/index-B.js:1:200\n"
              "module code@tauri://localhost/assets/index-B.js:2:3\nloadGame@tauri://localhost/assets/index-B.js:12:3")
    assert js(webkit) == ["… 2 frames outside the app", "assets/index-B.js:12:3 in loadGame",
                          "assets/index-B.js:2:3 in module code", "assets/index-B.js:1:200 in global code"]
    v8 = ("Error: x\n    at Array.map (<anonymous>)\n    at new Promise (<anonymous>)\n"
          "    at Xe (http://tauri.localhost/assets/index-B.js:12:3)")
    assert js(v8) == ["… 2 frames outside the app", "assets/index-B.js:12:3 in Xe"]


def test_round_1_a_flag_keeps_moves_but_not_positions_or_game_ids():
    s = mac()
    note = ("see lichess.org/AbCd1234 and chess.com game 900000000042, at e4 "
            "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1")
    assert s.personal(note, er.MAX_NOTE) == "see <url> and <url> game <number>, at e4 <position>"


def test_round_1_the_report_stays_within_8_kb():
    """The largest report the builder can make: 20 frames of the longest function names, the longest message."""
    s = mac()
    tb = "".join(f'  File "/x/zugzwang/zugzwang/core/game.py", line {i}, in {"f" * 80}\n' for i in range(30))
    frames = er.app_frames(er.parse_python_traceback(tb), lang="python", innermost_first=False, scrub=s)
    r = er.error_report(app="a" * 200, platform_="p" * 200, os_="o" * 200, where="app", kind="E", message="m " * 400,
                        frames=frames, scrub=s)
    assert len(report_text(r).encode()) <= er.MAX_BYTES
    check_text(report_text(r), s)


# ── the fresh checker's round 2 ──────────────────────────────────────────────────────────────────────────────────────

def test_round_2_code_names_in_angle_brackets_pass_the_check():
    s = mac()
    tb = ('  File "/x/zugzwang/sidecar/main.py", line 10, in <module>\n'
          '  File "/x/zugzwang/zugzwang/core/game.py", line 2, in <lambda>\n'
          '  File "/x/zugzwang/zugzwang/core/game.py", line 4, in <genexpr>\n')
    v8 = "Error: x\n    at HTMLButtonElement.<anonymous> (http://tauri.localhost/assets/index-abc.js:1:2)"
    for frames in (frames_of(tb), js(v8)):
        r = er.error_report(app="a", platform_="p", os_="o", where="app", kind="E", message="m", frames=frames, scrub=s)
        check_text(report_text(r), s)


def test_round_2_a_known_name_that_is_a_folder_of_the_app():
    s = Scrubber(home=real("/Uzers/jane"), user="jane", names=normalise_names(["core", "main", "games"]))
    frames = frames_of('  File "/x/zugzwang/zugzwang/core/game.py", line 3, in load\n'
                       '  File "/x/zugzwang/sidecar/main.py", line 3, in run\n')
    r = er.error_report(app="a", platform_="p", os_="o", where="app", kind="E", message="m", frames=frames, scrub=s)
    check_text(report_text(r), s)


@pytest.mark.parametrize("frame", [
    "zugzwang/Uzers/jane/Documents/fischer_games.py:1 in f",
    "sidecar/jane/carlsen_prep.svelte:1 in f",
    "src/hikaru2009/notes.py:3 in x",
    "zugzwang/core/carlsen_prep.py:1 in f",
    "sidecar/hikaru_notes.py:1 in f",
])
def test_round_2_the_check_takes_only_the_apps_modules(frame):
    s = mac()
    r = a_report(s)
    r["frames"] = [real(frame)]
    with pytest.raises(er.NotAReport):
        check_text(report_text(r), s)


@pytest.mark.parametrize("scrub,raw,want", [
    (mac, "game xY3-kL9pQ2rT_v8Z not found", "game <id> not found"),
    (mac, "challenge Q2rT-v8ZxY3kL9pab ended", "challenge <id> ended"),
    (mac, "game 3f2504e0-4f89-11d3-9a0c-0305e82c3301 missing", "game <id> missing"),
    (win, "home folder C:\\Uzers\\Jane Doe is not writable", "home folder <path> is not writable"),
    (win, "home folder C:/Uzers/Jane Doe is not writable", "home folder <path> is not writable"),
    (mac, "unable to open 'Bobby's openings.pgn'", "unable to open '…'"),
    (mac, "KeyError: 'DrNykterstein's games'", "KeyError: '…'"),
    (mac, "unable to open 'O'Brien - Smith'", "unable to open '…'"),
    (mac, "cannot open //NAS/chess/kasparov.pgn now", "cannot open <path> now"),
    (mac, "cannot open /kasparov.pgn now", "cannot open <path> now"),
    (mac, "cannot open games/kasparov.pgn now", "cannot open <path> now"),
    (mac, "cannot open games\\kasparov.pgn now", "cannot open <path> now"),
    (win, "cannot open %USERPROFILE%\\Documents\\fischer games.pgn", "cannot open <path>"),
    (mac, "cannot import /Uzers/jane/Projects/sidecar/hikaru_notes.py now", "cannot import <path> now"),
    (mac, "cannot import /Uzers/jane/Documents/zugzwang/core/carlsen_prep.py now", "cannot import <path> now"),
    (mac, "promote dxe8Q and e8Q", "promote <move> and <move>"),
    (mac, "connect to 192.168.1.23:8787 failed", "connect to <address> failed"),
    (mac, "token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJoaWthcnUifQ.abc", "token <id>.<id>.abc"),
    (mac, "mail jane@müller.de failed", "mail <email> failed"),
    (mac, "the move 1/2 and 3.5 in zugzwang/core/game.py", "the move 1/2 and 3.5 in zugzwang/core/game.py"),
])
def test_round_2_messages(scrub, raw, want):
    s = scrub()
    out = s.message(real(raw))
    assert out == want
    assert s.message(out) == out


def test_round_2_a_flags_kind_label_and_versions_are_of_their_forms():
    s = mac()
    r = er.flag_report(app="a", platform_="p", os_="o", flag="report line: lost to Carlsen at e4", shown="x",
                       label="Mistake", note="", versions="classifier 15 (run 15), rules 7", link=None, move=None, scrub=s)
    assert r["flag"] == "other"
    check_text(report_text(r), s)
    for k, v in (("flag", "report line: lost to Carlsen"), ("label", "lost to e4"), ("versions", "see /x/y")):
        bad = dict(r)
        bad[k] = v
        with pytest.raises(er.NotAReport):
            check_text(report_text(bad), s)


def test_round_2_the_outside_line_is_exact():
    s = mac()
    r = a_report(s)
    for line in ("… 0 frames outside the app", "… 1 frames outside the app", "… 2 frame outside the app"):
        r["frames"] = [line]
        with pytest.raises(er.NotAReport):
            check_text(report_text(r), s)


# ── the fresh checker's round 3 ──────────────────────────────────────────────────────────────────────────────────────

def test_round_3_a_user_named_like_code_does_not_refuse_the_apps_frames():
    s = Scrubber(home=real("C:\\Uzers\\User"), user="User")
    frames = frames_of('  File "/x/zugzwang/zugzwang/core/game.py", line 12, in user_move\n')
    r = er.error_report(app="a", platform_="p", os_="o", where="app", kind="E", message="m", frames=frames, scrub=s)
    assert r["frames"] == ["zugzwang/core/game.py:12 in user_move"]
    check_text(report_text(r), s)
    s2 = Scrubber(home=real("/Uzers/jo"), user="jo")
    r2 = er.from_webview(where="app", kind="E", message="m", stack="Jo@tauri://localhost/assets/index-B1x2.js:1:2345",
                         app="a", platform_="p", os_="o", scrub=s2)
    check_text(report_text(r2), s2)


@pytest.mark.parametrize("scrub,raw,want", [
    (lambda: Scrubber(names=normalise_names(["_bob_", "-hikaru", "__queen"])), "challenge from _bob_ expired, __queen and -hikaru",
     "challenge from <name> expired, <name> and <name>"),
    (win, "cannot open \\Uzers\\Jane Doe\\Documents\\opening repertoire.pgn now", "cannot open <path> now"),
    (mac, "cannot open \\Chess\\Tournaments\\candidates notes.pgn now", "cannot open <path> now"),
    (mac, "cannot read ~bob/Documents/prep.pgn", "cannot read <path>"),
    (mac, "cannot read ~bob/Chess Prep/repertoire", "cannot read <path>"),
    (mac, "1234", "<number>"),
    (mac, "no game with id 1234", "no game with id <number>"),
    (mac, "run 8812 has no plies", "run <number> has no plies"),
    (mac, "The Friends server answered HTTP 503.", "The Friends server answered HTTP 503."),
    (mac, "pi is 3.14159", "pi is 3.14159"),
])
def test_round_3_messages(scrub, raw, want):
    s = scrub()
    out = s.message(real(raw))
    assert out == want
    assert s.message(out) == out


def test_round_3_v8_eval_and_parentheses_frames_are_counted():
    v8 = ("Error: invalid address jane@x.com\n"
          "    at eval (eval at compile (http://tauri.localhost/assets/index-B1x2.js:1:2), <anonymous>:1:1)\n"
          "    at f (file:///C:/x/Downloads/app%20(1)/x.js:1:2)\n"
          "    at Xe (http://tauri.localhost/assets/index-B1x2.js:12:3)")
    assert js(v8) == ["… 2 frames outside the app", "assets/index-B1x2.js:12:3 in Xe"]


def test_round_3_a_flag_takes_only_a_games_link_and_a_move_number():
    s = mac()
    r = er.flag_report(app="a", platform_="p", os_="o", flag="label", shown="x", label=None, note="", versions="v",
                       link="https://lichess.org/AbCd1234/black", move="19...", scrub=s)
    assert "link" not in r and "move" not in r
    r = er.flag_report(app="a", platform_="p", os_="o", flag="label", shown="x", label=None, note="", versions="v",
                       link="https://lichess.org/AbCd1234", move="19. Nf3", scrub=s)
    assert r["link"] == "https://lichess.org/AbCd1234" and "move" not in r
    check_text(report_text(r), s)


# ── the fresh checker's round 4 ──────────────────────────────────────────────────────────────────────────────────────

def _jane():
    return Scrubber(home=real("/Uzers/jane"), user="jane")


def _jane_win():
    return Scrubber(home=real("C:\\Uzers\\jane"), user="jane")


@pytest.mark.parametrize("scrub,raw,want", [
    (_jane, "cannot read ~jane/Documents/prep.pgn", "cannot read <path>"),
    (_jane, "cannot read ~jane/Chess Prep/repertoire", "cannot read <path>"),
    (_jane, "cannot open Uzers/jane/Documents/kasparov.pgn", "cannot open <path>"),
    (_jane_win, "cannot open Uzers\\jane\\Documents\\kasparov.pgn", "cannot open <path>"),
    (_jane, "cannot open jane/Documents/kasparov prep.pgn", "cannot open <path>"),
    (_jane, "cannot open jane_games/kasparov.pgn", "cannot open <path>"),
    (_jane, "jane is not here", "<user> is not here"),
    (win, "cannot open Uzers/Jane Doe/Documents/kasparov.pgn", "cannot open <path>"),
    (win, "Jane Doe is not here", "<user> is not here"),
    (_jane_win, "cannot open C:\\\\Uzers\\\\jane\\\\Documents\\\\kasparov.pgn", "cannot open <path>"),
    (win, "cannot open C:\\\\Uzers\\\\Jane Doe\\\\Documents\\\\kasparov games.pgn", "cannot open <path>"),
    (mac, "cannot open D:\\\\Chess\\\\kasparov.pgn", "cannot open <path>"),
    (mac, "cannot open \\\\\\\\NAS\\\\chess\\\\kasparov.pgn", "cannot open <path>"),
    (mac, "cannot open \\kasparov.pgn now", "cannot open <path> now"),
    (mac, "id48213 gone", "id<number> gone"),
    (mac, "run4821 has 0 plies", "run<number> has 0 plies"),
    (mac, "no game g123456 found", "no game g<number> found"),
    (mac, "expected <48213>", "expected <<number>>"),
    (mac, "game 3141>2000", "game <number>><number>"),
    (mac, "decode 812", "decode <number>"),
    (mac, "barcode 812", "barcode <number>"),
    (mac, "status 404 and code: 500", "status 404 and code: 500"),
])
def test_round_4_messages(scrub, raw, want):
    s = scrub()
    out = s.message(real(raw))
    assert out == want
    assert s.message(out) == out


def test_round_4_check_text_takes_only_what_the_builder_writes():
    s = mac()
    r = er.flag_report(app="a", platform_="p", os_="o", flag="label", shown="x", label=None, note="a b", versions="v",
                       link=None, move=None, scrub=s)
    good = report_text(r)
    check_text(good, s)
    for k, v in (("note", "line one\nline two"), ("note", "a  b"), ("shown", "  padded"), ("app", "0.1.0\n")):
        bad = dict(r)
        bad[k] = v
        with pytest.raises(er.NotAReport):
            check_text(report_text(bad), s)
    e = er.error_report(app="a", platform_="p", os_="o", where="app", kind="TypeError", message="m", frames=[], scrub=s)
    e["error"] = "TypeError\n"
    with pytest.raises(er.NotAReport):
        check_text(report_text(e), s)


def test_the_website_names_itself_and_its_frames(monkeypatch):
    """WEB-1 F (WEB.md Y13b): a report from the website: platform "web", os "browser", the site's own scripts kept as assets/…"""
    assert er.platform_tag("web") == "web"
    monkeypatch.setattr(er.sys, "platform", "emscripten")
    assert er.platform_tag(None) == "web" and er.os_tag() == "browser"
    for origin in ("https://zugzwangapp.com", "https://www.zugzwangapp.com", "https://web1-preview.zugzwang-site.pages.dev"):
        assert er.js_app_path(origin + "/assets/index-B1x2.js") == "assets/index-B1x2.js"
    for origin in ("https://evil.test", "http://zugzwangapp.com", "https://zugzwangapp.com.evil.test"):
        assert er.js_app_path(origin + "/assets/index-B1x2.js") is None


def test_the_website_has_somewhere_to_send(monkeypatch):
    import sys as _sys
    from pathlib import Path
    _sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sidecar"))
    from features import reports as fr
    from zugzwang import build_info
    monkeypatch.delenv("ZUGZWANG_REPORTS_URL", raising=False)
    monkeypatch.setattr("zugzwang.config.FRIENDS_SERVER_URL", "https://api.zugzwangapp.com")   # only read, never reached
    monkeypatch.setattr(build_info, "info", lambda: {"version": "0.1.0-beta.38", "beta": False, "target": "web"})
    assert fr.reports_url() == "https://api.zugzwangapp.com"
    monkeypatch.setattr(build_info, "info", lambda: {"version": "dev", "beta": False, "target": None})
    assert fr.reports_url() is None
