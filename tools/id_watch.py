#!/usr/bin/env python3
"""SYNC-FIX C5 (addendum 2, 2026-12-10: "why was this not a test??"): does the app still read each platform's game ids?

Fetches one recent Chess.com monthly archive and one Lichess export of a public account (not a user of this app's: Chess.com's `erik`,
Lichess's `thibault`, the sites' founders), reads them with the app's own code (`platform_sync`, `import_pgn`, `game_identity`) and
fails, exit 1 with a GitHub `::error::` line per problem, when an id stops parsing:

  * Chess.com: the JSON's `url` must end in the numeric id and `uuid` be a UUID (what sync reads since SYNC-FIX), and the PGN's `Link`
    must carry one of the two and agree with the JSON (what a file import reads);
  * Lichess: every game's `Site` must give an eight-character id.

Run daily by .github/workflows/id-watch.yml (no secrets). A site that cannot be reached fails too: a watch that passes when it read
nothing proves nothing. Usage: python tools/id_watch.py [--chesscom ACCOUNT] [--lichess ACCOUNT]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zugzwang.core import platform_sync as ps  # noqa: E402
from zugzwang.core.game_identity import chesscom_ids_from_json  # noqa: E402
from zugzwang.core.import_pgn import parse_pgn_games  # noqa: E402

LICHESS_ID = re.compile(r"[A-Za-z0-9]{8}")
#: how many games of each site are read (the newest)
SAMPLE = 40


#: path words a message may show as they are; every other path segment is shown by its length only
_WORDS = {"game", "live", "daily", "g", "black", "white", "embed", "analysis"}


def _seg(s: str) -> str:
    if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}", s):
        return "<uuid>"
    if s.isdigit() and len(s) >= 6:
        return "<number>"
    return s if s.lower() in _WORDS else f"<{len(s)} chars>"


def _shape(url: str) -> str:
    """A URL's form without its id, for a message (a public CI log) that names no game, whatever the host: each path segment
    becomes `<uuid>`, `<number>` (six or more digits) or `<N chars>`, except the words in `_WORDS`; the query and fragment
    are dropped. Text that is not a URL keeps only its length."""
    m = re.match(r"\s*(https?://[^/?#\s]+)([^?#\s]*)", url or "")
    if not m:
        return f"<{len(url or '')} chars>"
    return m.group(1) + "".join("/" + _seg(s) for s in m.group(2).split("/") if s)


def check_chesscom(account: str, *, months: int = 6, sample: int = SAMPLE) -> tuple[list[str], dict]:
    archives = ps._http_get_json(ps._CHESSCOM_ARCHIVES_URL.format(username=account.lower())).get("archives", [])
    games: list[dict] = []
    for url in reversed(archives[-months:]):
        games = [g for g in ps._http_get_json(url).get("games", []) if g.get("rules") == "chess" and g.get("pgn")]
        if games:
            break
    if not games:
        return [f"Chess.com: no standard game in {account}'s last {months} archives (nothing was read)"], {}
    problems: list[str] = []
    read = {"games": 0, "number from the JSON": 0, "uuid from the JSON": 0, "id from the PGN": 0}
    for g in games[-sample:]:
        read["games"] += 1
        number, uuid = chesscom_ids_from_json(g)
        read["number from the JSON"] += bool(number)
        read["uuid from the JSON"] += bool(uuid)
        if not number:
            problems.append(f"Chess.com: the JSON url no longer ends in a game number: {_shape(str(g.get('url')))}")
        if not uuid:
            problems.append(f"Chess.com: the JSON uuid is missing or not a UUID: {_shape(str(g.get('uuid')))}")
        parsed = list(parse_pgn_games(g["pgn"], usernames=[account]))
        if not parsed:
            problems.append("Chess.com: a game's PGN did not parse")
            continue
        pg = parsed[0]
        if pg.external_id or pg.external_uuid:
            read["id from the PGN"] += 1
        else:
            link = re.search(r'\[Link "([^"]*)"\]', g["pgn"])
            problems.append(f"Chess.com: the PGN's Link names no id the app reads: {_shape(link.group(1) if link else '')}")
        if pg.external_id and number and pg.external_id != number:
            problems.append("Chess.com: the PGN's game number differs from the JSON's")
        if pg.external_uuid and uuid and pg.external_uuid != uuid:
            problems.append("Chess.com: the PGN's UUID differs from the JSON's")
    return sorted(set(problems)), read


def check_lichess(account: str, *, sample: int = SAMPLE) -> tuple[list[str], dict]:
    games = ps.fetch_lichess_games(account, usernames=[account], max_games=sample)
    if not games:
        return [f"Lichess: no game in {account}'s export (nothing was read)"], {}
    problems = []
    ok = 0
    for pg in games:
        if pg.external_id and LICHESS_ID.fullmatch(pg.external_id):
            ok += 1
        else:
            site = re.search(r'\[Site "([^"]*)"\]', pg.pgn)
            problems.append(f"Lichess: Site gives no eight-character id: {_shape(site.group(1) if site else '')}")
    return sorted(set(problems)), {"games": len(games), "id read": ok}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chesscom", default="erik")
    ap.add_argument("--lichess", default="thibault")
    a = ap.parse_args()
    problems: list[str] = []
    for name, fn, account in (("Chess.com", check_chesscom, a.chesscom), ("Lichess", check_lichess, a.lichess)):
        try:
            found, read = fn(account)
        except Exception as exc:                # unreachable, a changed answer: visible, never a pass
            found, read = [f"{name}: could not read {account}'s games: {exc}"], {}
        print(f"{name} ({account}): {read}")
        problems += found
    for p in problems:
        print(f"::error::{p}")
    print("ids: OK" if not problems else f"ids: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
