"""Friends: the account, the list, requests, challenges, live games and their saving, profiles and a friend's game.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import io
import sys
import logging
import threading
from datetime import datetime, timezone

import chess.pgn

import zugzwang.config as C
from zugzwang.core.friends.client import FriendsError
from zugzwang.core.friends.runner import linked_players, list_payload, profile_payload

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED = frozenset({'friends_answer', 'friends_appear_offline', 'friends_block', 'friends_cancel', 'friends_challenge', 'friends_challenge_answer', 'friends_challenge_cancel', 'friends_check_handle', 'friends_chesscom_cancel', 'friends_chesscom_start', 'friends_chesscom_verify', 'friends_delete_account', 'friends_link_lichess', 'friends_list', 'friends_me', 'friends_profile', 'friends_ratings', 'friends_recover', 'friends_rematch', 'friends_remove', 'friends_request', 'friends_save_recovery', 'friends_signup', 'friends_unblock', 'friends_unlink'})


#: the server's game endings (server/src/gamecore.ts) in the app's termination words (core/game.py)
_FRIEND_TERMINATION = {
    "checkmate": "checkmate", "resign": "resignation", "timeout": "timeout",
    "timeout_vs_insufficient": "timeout", "agreed": "draw_agreed", "stalemate": "stalemate",
    "repetition": "threefold_repetition", "fifty_moves": "fifty_moves",
    "insufficient": "insufficient_material", "abandoned": "abandoned", "abandoned_draw": "abandoned",
}


class FriendsMixin:
    """Friends: Server's methods for it, mixed into sidecar/main.py's Server."""

    # ── Friends (FRIENDS.md, FRIENDS-1 C) ─────────────────────────────────────
    # The deferred ones run on the Friends thread (core/friends/runner.py) and reply from it; a
    # refusal by the server replies {"error": {code, message, status}} (api.ts raises FriendsError).

    @staticmethod
    def _friends_fail(req_id):
        """The Friends thread's catch-all (runner.py's _serve calls it inside its except block, for an exception that is not a
        FriendsError): the message, and REPORTS-1's report for the exception being handled when it is not a deliberate one."""
        def fail(msg: str) -> None:
            exc = sys.exc_info()[1]
            common._reply_error(req_id, msg, report=common.report_of(req_id, exc) if exc is not None else None)
        return fail

    def _friends_call(self, req_id, fn) -> None:
        self._friends.submit(fn, lambda out: common._reply(req_id, out), self._friends_fail(req_id))

    def _friends_then_app(self, req_id, fn, then) -> None:
        """*fn* on the Friends thread, then *then(result)* on the app thread (the database)."""
        def run():
            out = fn()

            def on_app():
                try:
                    common._reply(req_id, then(out))
                except Exception as exc:
                    logger.exception("friends: app-thread step failed")
                    common._reply_exception(req_id, exc)
            self.post_call(on_app)
            return None
        self._friends.submit(run, lambda out: common._reply(req_id, out), self._friends_fail(req_id))

    def rpc_friends_status(self) -> dict:
        """Local only: is Friends set up, signed in, which keychain, the switches."""
        from zugzwang.core.friends import rating_compare
        return {**self._friends.service.state(), "ratingSource": rating_compare.credit()}

    def rpc_friends_check_handle(self, req_id, handle: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.check_handle(handle))

    def rpc_friends_signup(self, req_id, handle: str = "", ageConfirmed: bool = False,
                           termsAccepted: bool = False) -> None:
        self._friends_call(req_id, lambda: self._friends.service.signup(
            handle, age_confirmed=bool(ageConfirmed), terms_accepted=bool(termsAccepted)))

    def rpc_friends_recovery_code(self) -> dict:
        return {"code": self._friends.service.recovery_code()}

    def rpc_friends_recover(self, req_id, code: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.recover(code))

    def rpc_friends_me(self, req_id) -> None:
        self._friends_call(req_id, lambda: self._friends.service.me())

    def rpc_friends_list(self, req_id, mine: dict | None = None) -> None:
        """The friends list with presence and requests (server), each friend with their ratings,
        your record and last game from stored games (app thread). Friends with no stored games are
        fetched in the background, one at a time."""
        mine = {k: v for k, v in (mine or {}).items() if isinstance(v, str) and v.strip()}

        def then(lst: dict) -> dict:
            out = list_payload(self._db, lst, mine)
            for f in out["friends"]:
                if not f["hasData"] and linked_players(f):
                    self._friends.refresh(f["handle"], linked_players(f))
            return out
        self._friends_then_app(req_id, lambda: self._friends.service.friends(), then)

    def rpc_friends_request(self, req_id, handle: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().send_request(handle))

    def rpc_friends_answer(self, req_id, id: int = 0, accept: bool = False) -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().answer(id, bool(accept)))

    def rpc_friends_cancel(self, req_id, id: int = 0) -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().cancel(id))

    def rpc_friends_remove(self, req_id, handle: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().remove_friend(handle))

    def rpc_friends_block(self, req_id, handle: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().block(handle))

    def rpc_friends_unblock(self, req_id, handle: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().unblock(handle))

    def rpc_friends_appear_offline(self, req_id, on: bool = False) -> None:
        self._friends_call(req_id, lambda: self._friends.service.set_appear_offline(bool(on)))

    def rpc_friends_set_settings(self, chatEnabled: bool | None = None) -> dict:
        """"Chat in friend games", kept locally and (FRIENDS-2) sent to the server, which honours it: chat
        off means no messages either way and friends see it is off (H3). A failure to reach the server is
        the `friends_settings` event; the heartbeat sends it again. BETA-6 (ruling SG1): the sharing switch
        is hidden and not set here; its stored value is kept, unused."""
        from zugzwang.core.friends import settings as fsettings
        ch = {}
        if chatEnabled is not None:
            ch["chat_enabled"] = bool(chatEnabled)
        fsettings.save(**ch)
        state = self._friends.service.state()
        if ch and state["signedIn"]:
            self._friends._settings_pushed = False

            def push():
                try:
                    self._friends.push_settings()
                    common._emit("friends_settings", {"saved": True})
                except FriendsError as exc:
                    common._emit("friends_settings", {"saved": False, "error": exc.as_dict()})
                return None
            self._friends.submit(push, lambda _o: None, lambda _m: None)
        return state

    def rpc_friends_link_lichess(self, req_id) -> None:
        self._friends_call(req_id, lambda: self._friends.service.link_lichess())

    # Chess.com waits for Chess.com (BETA-5 ruling K3; core/friends/chesscom_link.py): the pending link is
    # kept in Friends' settings, checked by the heartbeat at most every 15 minutes (`friends_link` event).
    def rpc_friends_chesscom_start(self, req_id, username: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.chesscom.start(username))

    def rpc_friends_chesscom_verify(self, req_id, username: str = "") -> None:
        """Check now: the pending link's state after one check ({"state": "linked", "verified": true} when
        found); with no pending link, the server's answer for *username*."""
        def run():
            link = self._friends.service.chesscom
            if link.record() is None:
                return self._friends.service.client().chesscom_verify(username)
            return link.check(force=True)
        self._friends_call(req_id, run)

    def rpc_friends_chesscom_link(self) -> dict:
        """Local only: the pending Chess.com link ({"state": "none"} without one)."""
        return self._friends.service.chesscom.state()

    def rpc_friends_chesscom_cancel(self, req_id) -> None:
        self._friends_call(req_id, lambda: self._friends.service.chesscom.cancel())

    def rpc_friends_save_recovery(self, req_id, path: str = "") -> None:
        """Write the recovery code to the file the save dialog chose (BETA-5 B)."""
        self._friends_call(req_id, lambda: self._friends.service.save_recovery_code(path))

    def rpc_friends_unlink(self, req_id, site: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().unlink(site))

    def rpc_friends_delete_account(self, req_id) -> None:
        """Delete the account on the server (every row), then the key, the local switches and every
        friend's stored games; your own games stay."""
        def then(out: dict) -> dict:
            if "error" not in out and self._db is not None:
                out["friendGamesDeleted"] = self._db.delete_friend_data(None)
            return out
        def delete():
            self._friends.live.stop()
            return self._friends.service.delete_account()
        self._friends_then_app(req_id, delete, then)

    # ── Friends, FRIENDS-2: challenges and live games (core/friends/live.py) ────────
    def rpc_friends_live(self) -> dict:
        """Local only: the live connection (connected, the pending challenges, the games)."""
        if self._friends.service.state()["signedIn"]:
            self._friends.start()
            self._friends.live.ensure()
        return self._friends.live.snapshot()

    def rpc_friends_challenge(self, req_id, handle: str = "", tc: str = "", colour: str = "random") -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().challenge(handle, tc, colour))

    def rpc_friends_challenge_answer(self, req_id, id: str = "", accept: bool = False) -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().challenge_answer(id, bool(accept)))

    def rpc_friends_challenge_cancel(self, req_id, id: str = "") -> None:
        self._friends_call(req_id, lambda: self._friends.service.client().challenge_cancel(id))

    def rpc_friends_rematch(self, req_id, id: str = "") -> None:
        """P3: the same time control, the colours swapped (the server decides both)."""
        self._friends_call(req_id, lambda: self._friends.service.client().rematch(id))

    def rpc_friends_ratings(self, req_id, handle: str = "", tc: str = "5+0") -> None:
        """The ratings line of a challenge (the banner, the popover): yours and the friend's for the time
        control, as the game will take them at its start (R1-R3): {"you", "them"}, each {rating, estimated}."""
        def run():
            svc = self._friends.service
            mine = [l for l in svc.me().get("linked", []) if l.get("verified")]
            entry = svc.friend_entry(handle) or {}
            return self._friends.live.preview_ratings(mine, entry.get("linked") or [], tc)
        self._friends_call(req_id, run)

    def rpc_friends_opening(self, id: str = "") -> dict:
        """Local only: the opening of a live friend game so far, by the app's book ({"eco", "name"} or nulls)."""
        st = self._friends.live.states.get(id) or {}
        board = chess.Board()
        found = None
        for uci in st.get("moves") or []:
            try:
                board.push_uci(uci)
            except ValueError:
                break
            if self._openings is not None:
                f = self._openings.name_after(board)
                if f is not None:
                    found = f
        return {"eco": found[0] if found else None, "name": found[1] if found else None}

    def rpc_friends_live_game(self, id: str = "") -> dict:
        """Local only: a live game's last state, its chat (this process's memory), the ratings at its
        start; opens its connection if it is not open."""
        self._friends.live.open_game(id)
        return self._friends.live.game_view(id)

    def rpc_friends_game_send(self, id: str = "", msg: dict | None = None) -> dict:
        """One message to a live game: move {uci, ply}, resign, draw_offer, draw_accept, draw_decline,
        claim_win, call_draw, chat {text}, mute {on}, sync. The answer is the next `friend_game` event."""
        try:
            return self._friends.live.send(id, dict(msg or {}))
        except FriendsError as exc:
            return {"error": exc.as_dict()}

    def rpc_friends_game_close(self, id: str = "") -> dict:
        """The game's screen was left: a finished game is acknowledged to the server (in the background)."""
        threading.Thread(target=self._friends.live.close_game, args=(id,), daemon=True).start()
        return {"ok": True}

    def _save_friend_game(self, gid: str, st: dict, ratings: dict | None) -> int | None:
        """A finished friend game into the library (G2: the "friends" source), with its ratings at the
        start (R1-R3), then analysed at the standard depth (14) like any synced game. App thread."""
        existing = self._db.friend_game_saved(gid)
        if existing is not None:
            return existing
        pgn_text = st["pgn"]
        game = chess.pgn.read_game(io.StringIO(pgn_text))
        if game is None:
            raise RuntimeError("the friend game's PGN could not be read")
        board = game.board()
        opening = None
        for mv in game.mainline_moves():
            board.push(mv)
            if self._openings is not None:
                found = self._openings.name_after(board)
                if found is not None:
                    opening = found
        created = st.get("created")
        played_at = (datetime.fromtimestamp(created / 1000, timezone.utc).isoformat()
                     if isinstance(created, (int, float)) else datetime.now(timezone.utc).isoformat())
        lib_id = self._db.save_game(
            played_at=played_at, player_color=st["you"], skill_level=0, result=st["result"],
            termination=_FRIEND_TERMINATION.get(st.get("termination") or "", st.get("termination") or ""),
            move_count=len(st.get("moves") or []), pgn=pgn_text, final_fen=board.fen(),
            opening_eco=opening[0] if opening else None, opening_name=opening[1] if opening else None,
            source="friends", external_id=gid, start_ratings=ratings)
        try:
            self.rpc_analyze_pending(game_ids=[lib_id], depth=C.ANALYSIS_STANDARD_DEPTH)
        except RuntimeError as exc:
            # a sync or a relabel is running: the game waits in the Games list's unanalysed games
            logger.info("friends: a saved friend game was not queued for analysis: %s", exc)
        return lib_id

    def rpc_friends_profile(self, req_id, handle: str = "", mine: dict | None = None,
                            recentLimit: int = 10, recentOffset: int = 0, refresh: bool = True) -> None:
        """A friend's profile from stored games (engine-free, S3). With *refresh*, data over an hour
        old (or never fetched) is fetched again in the background (G4): `friend_data` says when."""
        mine = {k: v for k, v in (mine or {}).items() if isinstance(v, str) and v.strip()}

        def fetch_entry() -> dict:
            # fresh: a friend may have linked an account since the list was read
            entry = self._friends.service.friend_entry(handle, fresh=True)
            if entry is None:
                raise FriendsError("not_friends", "You are not friends with that handle.")
            return entry

        def then(entry: dict) -> dict:
            if "error" in entry:
                return entry
            out = profile_payload(self._db, entry, mine, recent_limit=int(recentLimit),
                                  recent_offset=int(recentOffset),
                                  fetching=self._friends.fetching(handle))
            if refresh and out["data"]["stale"] and not out["data"]["fetching"]:
                out["data"]["fetching"] = self._friends.refresh(handle, linked_players(entry))
            return out
        self._friends_then_app(req_id, fetch_entry, then)

    def rpc_friends_refresh(self, handle: str = "", older: bool = False) -> dict:
        """The profile's Refresh (G4), or "Load games older than 12 months" (G3, *older*)."""
        entry = self._friends.service.friend_entry(handle) if self._friends.service.last_list else None
        if entry is None:
            raise RuntimeError("Open the friends list first.")
        return {"started": self._friends.refresh(handle, linked_players(entry), older=bool(older))}

    def rpc_friends_game(self, id: int) -> dict:
        """A friend's game for Analyse (G1: on request, nothing stored, never in your Games)."""
        row = self._db.friend_game(int(id)) if self._db else None
        if row is None:
            raise RuntimeError("No such game.")
        game = chess.pgn.read_game(io.StringIO(row["pgn"]))
        moves = [m.uci() for m in game.mainline_moves()] if game else []
        return {"id": row["id"], "site": row["site"], "white": row["white"], "black": row["black"],
                "whiteElo": row["white_elo"], "blackElo": row["black_elo"], "result": row["result"],
                "opening": row["opening"], "eco": row["eco"], "endedAt": row["ended_at"],
                "timeControl": row["time_control"], "startFen": chess.STARTING_FEN, "moves": moves}
