"""Spar and Humanlike: the user's level, the opponent's plans, a game against the coach or Maia and its end.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import random
import threading
import time

import chess.pgn

from zugzwang.core import practice as practice_core
from zugzwang.core.game import GameSession

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


class SparMixin:
    """Spar and Humanlike: Server's methods for it, mixed into sidecar/main.py's Server."""

    # ── Spar and Humanlike (COACH-3 D/E; core/spar.py, spar_game.py, spar_strength.py) ───────────────────────────────
    # One OpponentGame while a game against Spar's coach or Play's Humanlike opponent runs (self._spar); a Play game
    # against Stockfish has none. The move is worked out on the engine thread (Maia, then the engine's checks); the
    # moments are judged on this thread when the coach's next search comes back.

    def _user_level(self, speed: str):
        from zugzwang.core import explorer as EX
        from zugzwang.core import spar_strength as ST
        try:
            ratings = EX.user_ratings(self._db_path) if self._db_path is not None else []
        except Exception:
            logger.exception("ratings not read")
            ratings = []
        return ST.user_level(ratings, speed)

    def _opponent_plans(self, opponent: str, level) -> dict:
        from zugzwang.core import spar_strength as ST
        scores = self._db.opponent_scores(opponent)
        return {o: ST.plan(level, o, scores) for o in ST.OFFSETS}

    def _spar_focus(self) -> list[dict]:
        latest = self._coach.latest if self._coach is not None else None
        if not latest:
            return []
        return [{"key": f["key"], "title": f["title"], "name": f["name"], "kind": f["kind"], "missed": f.get("missed"),
                 "total": f.get("total"), "held": f.get("held")}
                for f in latest["overview"]["focus"]]

    @staticmethod
    def _level_json(level) -> dict:
        return {"lichess": level.lichess, "shown": level.shown, "approx": level.approx, "source": level.source,
                "speed": level.speed, "platformSpeed": level.platform_speed, "sentence": level.sentence}

    def rpc_spar_setup(self, time_control: str = "300+0", opponent: str = "coach") -> dict:
        """Spar's card (and Play's Humanlike panel): the user's level at the time control, each option's start (≈N and
        Maia's label), who would play (Maia, or Stockfish and why), the Focus items to aim at, the last games."""
        from zugzwang.core import spar_strength as ST
        from zugzwang.maia import choice as maia_choice
        if opponent not in ("coach", "humanlike"):
            raise ValueError(f"unknown opponent {opponent!r}")
        speed = ST.speed_of_tc(time_control)
        level = self._user_level(speed)
        return {"level": self._level_json(level), "plans": self._opponent_plans(opponent, level),
                "engine": maia_choice.choose(), "focus": self._spar_focus() if opponent == "coach" else [],
                "games": self.rpc_spar_games(opponent=opponent, limit=5)["games"]}

    def rpc_spar_games(self, opponent: str = "coach", limit: int = 20) -> dict:
        """"Your Spar games" (and Play's Humanlike games): newest first, with the moments' count and the ≈N played at."""
        from zugzwang.core import spar as SP
        out = []
        for r in self._db.opponent_games(opponent, limit):
            # FIX-1 B: judged again by the fixed rules (a trade offer dropped); "away" is neither, as the end counts them
            ms = [m.to_json() for m in SP.stored_moments(r["moments"]) if m.outcome in ("caught", "missed")]
            out.append({"gameId": r["game_id"], "playedAt": r["played_at"], "result": r["result"],
                        "playerColor": r["player_color"], "score": r["score"], "shown": r["shown"], "label": r["label"],
                        "option": r["option"], "engine": r["engine"], "aim": r["aim"], "speed": r["speed"],
                        "moments": len(ms), "caught": sum(1 for m in ms if m.get("outcome") == "caught")})
        return {"games": out}

    def rpc_spar_new_game(self, opponent: str = "coach", color: str = "white", time_control: str = "300+0",
                          option: str = "stronger", aim: str = "all", rating: int | None = None,
                          fallback_reason: str | None = None) -> dict:
        """A game against Spar's coach (*opponent* "coach": pointed at *aim*, "all" or a Focus item) or Play's Humanlike
        opponent ("humanlike": plain Maia sampling; *option* "rating" plays Maia's label *rating*). *color* "random"
        draws one. *fallback_reason*: the sentence saying why the model is not downloaded (the first game's download
        failed or was refused), said when Stockfish plays instead."""
        from zugzwang.core import spar as SP
        from zugzwang.core import spar_game as SG
        from zugzwang.core import spar_strength as ST
        from zugzwang.maia import choice as maia_choice
        if opponent not in ("coach", "humanlike"):
            raise ValueError(f"unknown opponent {opponent!r}")
        if option not in ("stronger", "equal", "rating") or (option == "rating" and (rating is None or opponent != "humanlike")):
            raise ValueError(f"unknown strength {option!r}")
        if color == "random":
            color = random.choice(("white", "black"))
        speed = ST.speed_of_tc(time_control)
        level = self._user_level(speed)
        plan = (SG.set_rating_plan(int(rating), level) if option == "rating"
                else self._opponent_plans(opponent, level)[option])
        who = maia_choice.choose()
        if who["engine"] == "stockfish" and fallback_reason and who["reason"] == maia_choice.NOT_DOWNLOADED:
            who["reason"] = fallback_reason           # the first game's download failed or was refused: why, said
        items = self._spar_focus()
        focus = [f["key"] for f in items]
        aims = ([aim] if aim != "all" else (focus or list(SP.DEFAULT_AIMS))) if opponent == "coach" else []
        # "All your weak spots" (ruling 1): each item by its miss rate and confidence; one item aimed: that one alone
        weights = SP.aim_weights(items) if opponent == "coach" and aim == "all" and items else {}
        self._engine.cancel()
        player_color = chess.WHITE if color == "white" else chess.BLACK
        self._session = GameSession(player_color, self._skill, openings=self._openings, time_control=time_control,
                                    opponent=SG.NAMES[opponent])
        self._session.set_opening_listener(lambda eco, name: common._emit("opening", {"eco": eco, "name": name}))
        self._spar = SG.OpponentGame(opponent=opponent, engine=who["engine"], model=who["model"], reason=who["reason"],
                                     option=option, plan=plan, level=level, speed=speed,
                                     aim=aim if opponent == "coach" else "all", aims=aims, weights=weights)
        engine_to_move = not self._session.is_player_turn()
        if engine_to_move:
            self._request_engine_move()
        return {"fen": self._session.board.fen(), "engineToMove": engine_to_move, "color": color,
                "opponent": {"strip": self._spar.strip(), "shown": plan.get("shown"), "label": plan["label"],
                             "target": plan.get("target"),
                             "engine": who["engine"], "model": who["model"], "reason": who["reason"]},
                "you": self._level_json(level), "aims": aims}

    def _spar_request(self) -> None:
        from zugzwang.core import spar_game as SG
        sp, session = self._spar, self._session
        board = session.board
        root = board.root()
        start = None if root.fen() == chess.STARTING_FEN else root.fen()
        predict = None
        if sp.engine == "maia":
            rt = self._maia_runtime()
            predict = lambda **kw: rt.predict_sync(**kw)            # noqa: E731 (on the engine thread: Maia first)
        job = SG.move_job(sp, board.fen(), start, [m.uci() for m in board.move_stack],
                          session.player_color == chess.WHITE, predict)
        self._engine_asked_at = time.monotonic()
        self._engine.request_custom(job, lambda res: self.post_call(lambda: self._spar_think(res)))

    #: FIX-1 C3: False in tests (the move at once); the think time still comes from the model
    _think_delay = True

    def _spar_think(self, res: dict) -> None:
        """FIX-1 C3 (APPROVED 2026-12-02): the move after a person's time over it (core/movetime.py), counted from when
        the move was asked for (the search's own time is part of it); the clock is charged for all of it when the move
        is played (play._apply_engine_move: clock_after). The drawn time never exceeds half of what is left less a second, so
        the wait it adds never flags the bot; the search's own time is charged as before."""
        from zugzwang.core import movetime as MT
        sp, session = self._spar, self._session
        if sp is None or session is None or session.over or res["fen"] != session.board.fen():
            return
        board = session.board
        tc = session._tc if session._tc is not None else None
        before = session._clock_left[board.turn] if tc is not None else None
        t = MT.think_time((float(tc[0]), float(tc[1])) if tc is not None else None, before, board.fullmove_number,
                          res.get("top"), sp.rng)
        res["think"] = round(t, 2)
        sp.ready = res                    # the coach's search, kept: his reply is judged by it if the game ends first
        asked = getattr(self, "_engine_asked_at", None)
        wait = max(0.0, t - (time.monotonic() - asked)) if asked is not None else 0.0
        if not self._think_delay or wait <= 0.01:
            self._spar_apply(res)
            return
        timer = threading.Timer(wait, lambda: self.post_call(lambda: self._spar_apply(res)))
        timer.daemon = True
        timer.start()

    def _spar_apply(self, res: dict) -> None:
        from zugzwang.core import spar as SP
        sp, session = self._spar, self._session
        if sp is None or session is None or session.over or res["fen"] != session.board.fen():
            return
        if res.get("maiaError"):
            logger.warning("Maia did not answer (%s): this move is Stockfish's", res["maiaError"])
        best = res["best"]
        sp.ready = None
        self._spar_judge(sp, [best.move, *best.line], best.cp)
        self._engine.last_eval = (res["fen"], best.cp, None)
        choice, cand = res["choice"], res["cand"]
        move = chess.Move.from_uci(choice.move)
        if move not in session.board.legal_moves:
            return
        before = session.board.fen()
        ply = len(session.board.move_stack)
        san = session.board.san(move)
        after = session.board.copy()
        after.push(move)
        new = SP.moments_from(choice, cand, ply, before, after.fen(), san) if sp.point else []
        own = SP.own_blunder(choice, cand, ply, after.fen(), san) if sp.point else None
        self._apply_engine_move(move)
        if new and not session.over and self._spar is sp:
            sp.pending = new[0]
        if own is not None and not session.over and self._spar is sp:
            sp.pending_blunder = own

    @staticmethod
    def _spar_judge(sp, line: list[str] | None, cp: int | None, mated: bool = False) -> None:
        """The pending moment and own blunder, judged after his reply against the coach's search in the position after it
        (*line* its best line, *cp* its score for the coach). *mated*: his reply mated the coach (caught, taken)."""
        from zugzwang.core import spar as SP
        pending = sp.pending
        if pending is not None and pending.reply is not None:
            outcome = "caught" if mated else SP.judge(pending, pending.reply, line, cp)
            if outcome is not None:
                pending.outcome = outcome
                sp.moments.append(pending)
            sp.pending = None
        pb = sp.pending_blunder
        if pb is not None and pb.reply is not None:
            pb.took = True if mated else SP.judge_blunder(pb, pb.reply, cp)
            if pb.took is not None:
                sp.blunders.append(pb)
            sp.pending_blunder = None

    def _spar_judge_end(self, sp, board) -> None:
        """FIX-1 C (checker C, 4): a reply that ended the game is judged too: a mate is caught (its blunder taken); a draw by
        rule is judged against a level score; a resignation or a flag while the coach thought, against the search that
        had come back (`_spar_think` keeps it). With none, it stays unjudged (no line to check against)."""
        if not ((sp.pending and sp.pending.reply) or (sp.pending_blunder and sp.pending_blunder.reply)):
            return
        if board.is_checkmate():
            self._spar_judge(sp, [], None, mated=True)
        elif board.is_game_over(claim_draw=True):
            self._spar_judge(sp, [], 0)
        elif sp.ready is not None and sp.ready.get("fen") == board.fen():
            best = sp.ready["best"]
            self._spar_judge(sp, [best.move, *best.line], best.cp)

    def _spar_finish(self, game_id: int, end) -> dict:
        """The opponent's record, the missed moments into Practice, and the end panel's words."""
        from zugzwang.core import practice as practice_core
        from zugzwang.core import spar as SP
        from zugzwang.core import spar_game as SG
        from zugzwang.core import spar_strength as ST
        sp, session = self._spar, self._session
        user_white = session.player_color == chess.WHITE
        score = SG.score_of(end.result, user_white)
        self._spar_judge_end(sp, session.board)
        moments = [m for m in sp.moments if m.outcome is not None]
        self._db.save_opponent_game(
            game_id=game_id, opponent=sp.opponent, engine=sp.engine, model=sp.model, label=sp.label,
            target=sp.target, shown=sp.plan.get("shown"), option=sp.option, aim=sp.aim if sp.point else None,
            speed=sp.speed, score=score, moments=[m.to_json() for m in moments], reason=sp.reason)
        added = set()
        if sp.point:
            items = []
            for m in moments:
                if m.outcome != "missed":
                    continue
                kind, _, theme = m.item.partition(":")
                reply_ply = m.ply + 1
                if kind == "chance":
                    items.append(practice_core.Item(
                        id=0, source="game", kind="find", theme=theme, grp=m.item, fen=m.fen,
                        answer_uci=m.line[0] if m.line else "", line_uci=list(m.line), played_uci=m.reply,
                        game_id=game_id, game_key=f"local-{game_id}", ply=reply_ply, played_at=session.started_at,
                        opponent=SG.NAMES[sp.opponent]))
                else:
                    after = chess.Board(m.fen)
                    if m.reply:
                        after.push_uci(m.reply)
                    items.append(practice_core.Item(
                        id=0, source="game", kind="threat", theme=theme, grp=m.item, fen=m.fen,
                        answer_uci=m.answer or "", line_uci=list(m.line), played_uci=m.reply, opp_uci=m.move,
                        opp_label=m.san and SG.moment_json(m)["label"], threat_fen=after.fen(), game_id=game_id,
                        game_key=f"local-{game_id}", ply=reply_ply, played_at=session.started_at,
                        opponent=SG.NAMES[sp.opponent]))
                added.add(m.ply)
            items = [it for it in items if it.answer_uci]
            if items:
                self._save_practice_items(items)
        after_plan = (sp.plan if sp.option == "rating"
                      else ST.plan(sp.level, sp.option, self._db.opponent_scores(sp.opponent)))
        out = {"opponent": sp.opponent, "strengthLine": SG.strength_line(sp, after_plan),
               "next": {"shown": after_plan.get("shown"), "label": after_plan["label"]}}
        if sp.point:
            out["summary"] = SP.summary_line(moments)
            # FIX-1 C1: its own blunders, apart from what it set up
            out["blunders"] = SP.blunder_line(sp.blunders)
            out["blunderMoves"] = [{"ply": b.ply, "san": b.san, "took": b.took,
                                    "label": f"{b.ply // 2 + 1}{'.' if b.ply % 2 == 0 else '...'} {b.san}"}
                                   for b in sp.blunders]
            out["moments"] = [{**SG.moment_json(m), "practice": m.ply in added} for m in moments
                              if m.outcome in ("caught", "missed")]
        return out
