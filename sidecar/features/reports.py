"""REPORTS-1 C (STATS.md "REPORTS-1", rulings R1-R7; owner 2026-12-10): error reports and flags the user chooses to send.

The sidecar builds every report (zugzwang/core/error_report.py: the fields, the scrubbing) and sends it; the webview only shows
the text and passes it back when the user presses Send. Three ways a report is made:

- report_build: an error the webview caught (a screen that failed while drawing, or one caught nowhere else);
- an exception a method raised that is not a deliberate one (Server._handle_request in main.py asks report_for_exception and
  puts the text in the error reply as "report");
- flag_report: Flag this → "Send to the developer", the game's link only when the user ticked "Include the game's link".

report_send sends the text as it is, after check_text (a text this module would not build is never sent), to the Friends
server's POST /v1/reports. A development build never sends (the app is not packaged and not a beta); ZUGZWANG_REPORTS_URL
(the tests and the end-to-end run only) points a checkout's sidecar at a local server.

Part of the sidecar: sidecar/main.py dispatches to it.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time

import zugzwang.config as C
from zugzwang.core import error_report as er

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it)
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()

#: R4: the exceptions that are deliberate, carrying a sentence for the user: exactly these classes, and the error classes
#: defined in the app's own code (their module is zugzwang's, the sidecar's features', or main.py's)
DELIBERATE = (RuntimeError, ValueError)
_APP_MODULES = ("zugzwang", "features", "sidecar", "__main__", "main")

#: how long the known names are kept before they are read again (a sync adds players)
NAMES_TTL_S = 600.0

NOT_SENT_DEV = "A development build never sends reports."


def is_deliberate(exc: BaseException) -> bool:
    cls = type(exc)
    if cls in DELIBERATE:
        return True
    mod = getattr(cls, "__module__", "") or ""
    return mod.split(".")[0] in _APP_MODULES


def reports_url() -> str | None:
    """Where reports go: ZUGZWANG_REPORTS_URL (tests, the end-to-end run), else the Friends server, only from a packaged or
    beta build; None from a development build."""
    url = os.environ.get("ZUGZWANG_REPORTS_URL")
    if url:
        return url.rstrip("/")
    from zugzwang.build_info import info
    # WEB-1 F (WEB.md Y13b): the website's build sends too (its page posts the report: web_entry's report_send)
    if not (C.FROZEN or info().get("beta") or info().get("target") == "web"):
        return None
    from zugzwang.core.friends.client import server_url
    return server_url() or None


_PGN_NAME = re.compile(r'^\[(?:White|Black) "([^"]*)"\]', re.M)


class ReportsMixin:
    """Error reports and sent flags: Server's methods for them, mixed into sidecar/main.py's Server."""

    _report_names_cache: tuple[float, set[str]] | None = None
    _report_lock = threading.Lock()

    # ── what the scrubbing knows ──────────────────────────────────────────────

    def _known_names(self) -> set[str]:
        """Every player name, username and handle this app holds: the games' and the friends' games' players, the friends'
        linked usernames, the Friends handle. Read again every NAMES_TTL_S."""
        with self._report_lock:
            hit = self._report_names_cache
            if hit is not None and time.monotonic() - hit[0] < NAMES_TTL_S:
                return hit[1]
        names: set[str] = set()
        db = getattr(self, "_db", None)
        if db is not None:
            try:
                conn = db._conn
                for (head,) in conn.execute("SELECT substr(pgn, 1, 1200) FROM games"):
                    names.update(_PGN_NAME.findall(head or ""))
                for row in conn.execute("SELECT white, black, player FROM friend_games"):
                    names.update(x for x in row if x)
                for (u,) in conn.execute("SELECT username FROM friend_players"):
                    names.add(u)
            except Exception:
                logger.debug("report names: a table could not be read", exc_info=True)
        try:
            from zugzwang.core.friends import settings as fs
            handle = fs.load().get("handle")
            if handle:
                names.add(handle)
        except Exception:
            pass
        with self._report_lock:
            self._report_names_cache = (time.monotonic(), names)
        return names

    #: the usernames in Settings → Accounts, as the webview last gave them (report_names): its own reports pass them with the
    #: call; an exception's report, built here, takes these
    _report_usernames: tuple[str, ...] = ()

    def _scrubber(self, usernames: list | None = None) -> er.Scrubber:
        given = [str(u) for u in (usernames or []) if u]
        return er.Scrubber.here(list(self._known_names()) + list(self._report_usernames) + given)

    @staticmethod
    def _report_where() -> tuple[str, str, str]:
        from zugzwang.build_info import info
        b = info()
        return b["version"], er.platform_tag(b.get("target")), er.os_tag()

    def report_for_exception(self, method: str, exc: BaseException) -> str | None:
        """R4: the report's text for an exception a method raised, or None for a deliberate one. Never raises. The dispatch
        asks it, and a DEFERRED method's catch-all through common._reply_exception."""
        try:
            if is_deliberate(exc):
                return None
            app, plat, os_ = self._report_where()
            r = er.from_exception(exc, where=er.where_of("sidecar", method), app=app, platform_=plat, os_=os_,
                                  scrub=self._scrubber())
            return er.report_text(r)
        except Exception:
            logger.debug("no report for %s", method, exc_info=True)
            return None

    # ── methods ───────────────────────────────────────────────────────────────

    def rpc_report_names(self, usernames: list | None = None) -> dict:
        """The usernames in Settings → Accounts (the webview's own store), for the reports built here (an exception's)."""
        self._report_usernames = tuple(str(u) for u in (usernames or []) if u)[:8]
        return {"ok": True}

    def rpc_report_status(self) -> dict:
        """Whether this build sends reports (R5): false in a development build, whose dialog shows Send off."""
        return {"canSend": reports_url() is not None}

    def rpc_report_build(self, where: str = "app", screen: str = "", kind: str = "Error", message: str = "",
                         stack: str = "", usernames: list | None = None) -> dict:
        """An error the webview caught, as its report's text (R1): where is "screen" (screen names it) or "app"."""
        app, plat, os_ = self._report_where()
        r = er.from_webview(where=er.where_of(where, screen), kind=kind, message=message, stack=stack, app=app,
                            platform_=plat, os_=os_, scrub=self._scrubber(usernames))
        return {"text": er.report_text(r), "canSend": reports_url() is not None}

    def rpc_flag_report(self, kind: str, shown: str, note: str = "", game_id: int | None = None, ply: int | None = None,
                        label: str | None = None, include_link: bool = False, usernames: list | None = None) -> dict:
        """Flag this → "Send to the developer" (R2, R7): the flag's text; the game's link and the move's number only when
        include_link; linkAvailable says whether the game has a page on Chess.com or Lichess."""
        from zugzwang.core.classification import CLASSIFIER_VERSION
        from zugzwang.core.explain import RULE_VERSION
        link = move = None
        run_cv = None
        names: list[str] = [str(u) for u in (usernames or []) if u]
        db = getattr(self, "_db", None)
        if game_id is not None and db is not None:
            g = db.get_game(int(game_id))
            if g is not None:
                link = er.game_link(g.source, g.external_id)
                names += _PGN_NAME.findall(g.pgn or "")
                if ply is not None:
                    move = f"{int(ply) // 2 + 1}{'.' if int(ply) % 2 == 0 else '...'}"
                run = db.load_latest_run(int(game_id))
                if run is not None:
                    row = db._conn.execute("SELECT classifier_version FROM analysis_runs WHERE id=?", (run.id,)).fetchone()
                    run_cv = row[0] if row else None
        versions = f"classifier {CLASSIFIER_VERSION}" + (f" (run {run_cv})" if run_cv is not None else "") + f", rules {RULE_VERSION}"
        app, plat, os_ = self._report_where()
        r = er.flag_report(app=app, platform_=plat, os_=os_, flag=kind, shown=shown, label=label, note=note,
                           versions=versions, link=link if include_link else None,
                           move=move if include_link else None, scrub=self._scrubber(names))
        return {"text": er.report_text(r), "linkAvailable": link is not None, "canSend": reports_url() is not None}

    def rpc_report_send(self, text: str) -> dict:
        """Send the text, as it is, after check_text. A development build never sends (RuntimeError, a sentence)."""
        url = reports_url()
        if url is None:
            raise RuntimeError(NOT_SENT_DEV)
        try:
            er.check_text(text, self._scrubber())
        except er.NotAReport as exc:
            raise RuntimeError(f"Not sent: this is not a report Zugzwang makes ({exc}).") from None
        try:
            er.send(text, url)
        except Exception as exc:
            code = getattr(exc, "code", None)
            if code == 429:
                raise RuntimeError("Not sent: too many reports from this network in the last minute. Try again later.") from None
            raise RuntimeError("Not sent: Zugzwang's server could not be reached."
                               if code is None else f"Not sent: Zugzwang's server answered {code}.") from None
        logger.info("report sent (%d bytes)", len(text.encode("utf-8")))
        return {"ok": True}
