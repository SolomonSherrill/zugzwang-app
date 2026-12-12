"""The coach and Practice: Focus and what is behind it, today's Practice queue and its answers.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import queue
import re
import threading
import time
from pathlib import Path

import chess.pgn

import zugzwang.config as C
from zugzwang.core import coach as coach_core, level as level_core, practice as practice_core
from zugzwang.core.database import Database
from zugzwang.core.positions import legal_board
from zugzwang.core.themes import THEMES_VERSION

from features import common
from features import level as level_feature

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


_HEADER = re.compile(r'^\[(White|Black) "([^"]*)"\]', re.M)


def _coach_games(db: Database) -> list:
    """Every game with current coach moments, as core/coach.py's GameMoments."""
    out = []
    for gid, source, ext, played_at, colour, pgn, run_id, js in db.coach_rows(coach_core.COACH_VERSION,
                                                                            THEMES_VERSION):
        heads = dict(_HEADER.findall(pgn or ""))
        opp = heads.get("Black" if colour == "white" else "White") or None
        out.append(coach_core.GameMoments(
            game_id=gid, key=str(ext) if ext else f"local-{gid}", played_at=played_at or "", colour=colour,
            opponent=opp, fens=db.run_fens(run_id), moments=coach_core.moments_from_json(js),
            losses=db.run_losses(run_id), run_id=run_id, source=source or ""))
    return out


def _practice_items_for(db: Database, games: list, done: set) -> list:
    """COACH-2 C: the Practice items the games' missed moments give (core/practice.py), for games not in *done*
    (keys of (game key, run id) already read: a game read again only when its run changed). Read-only work: the
    stored best move of each allowed threat's ply. The caller writes the items on the app thread."""
    out = []
    for g in games:
        k = (g.key, g.run_id)
        if k in done:
            continue
        done.add(k)
        plies = [m.ply for m in g.moments if m.kind == "threat" and m.outcome == "missed"]
        best = {}
        if plies:
            best = {r[0]: r[1] for r in db._conn.execute(
                f"SELECT ply, best_uci FROM move_analyses WHERE run_id = ? AND ply IN ({','.join('?' * len(plies))})",
                (g.run_id, *plies))}
        out.extend(practice_core.items_from_game(g, best))
    return out


def _retire_plan(db: Database, games: list) -> tuple[list[int], list[int]]:
    """FIX-1 B3: the game items to retire (the current rules no longer make them) and to make live again, judged only for
    games whose moments are current and for Spar's games (their stored moments judged again, `spar.stored_moments`)."""
    spar_rows = db.spar_moment_rows()
    made = practice_core.made_keys(games) | practice_core.spar_made_keys(spar_rows)
    judged = {g.key for g in games}         # a Spar game too, once its own analysis's moments are current
    return practice_core.retire_plan(db.practice_game_item_keys(), made, judged)


class CoachRunner:
    """COACH-1 C: builds the Coach page's overview off the dispatch thread, on a read-only connection,
    and keeps the latest one (with every game's moments, for the report's history lines). A rebuild
    asked for while one runs is done once more when it ends. Emits coach_updated when one is ready."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._jobs: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self.latest: dict | None = None
        self.pending = 0
        self._queued = False
        # COACH-2 C: after each overview, the Practice items of games not read before go to on_items (the Server
        # writes them on the app thread)
        self.on_items = None
        self._items_done: set = set()
        # FIX-1 B3: after each overview, the game items the current rules no longer make (or make again) go to
        # on_retire as (retire ids, revive ids) (the Server writes them on the app thread)
        self.on_retire = None
        threading.Thread(target=self._run, name="coach", daemon=True).start()

    def rebuild(self, pending: int = 0) -> None:
        with self._lock:
            self.pending = pending
            if self._queued:
                return
            self._queued = True
        self._jobs.put("build")

    def shutdown(self) -> None:
        self._jobs.put(None)

    def _run(self) -> None:
        db: Database | None = None
        while True:
            job = self._jobs.get()
            if job is None:
                if db is not None:
                    db.close()
                return
            with self._lock:
                self._queued = False
                pending = self.pending
            try:
                if db is None:
                    db = Database(self._db_path, read_only=True)
                for _ in self._build_steps(db, pending):
                    pass
            except Exception:
                logger.exception("coach overview failed")

    def _build_steps(self, db: Database, pending: int):
        """One overview and its Practice items, yielding between its parts: the website steps it between other work (WEB-1 C,
        WEB.md Y7: the coach's scans that make Practice items); the desktop's thread runs it whole."""
        t0 = time.monotonic()
        games = _coach_games(db)
        yield
        # COACH-3 (decided for the owner): Spar's games are steered at his Focus, so they would bias it; they
        # feed Practice (ruling 1) and the report's lines, not Focus or "Behind your focus"
        focus_games = [g for g in games if g.source != C.SPAR_SOURCE]
        # LEVEL-1 C (P6, B3): Focus by the findable cost once Maia's rows cover its window; else CF1 as before
        try:
            focus_games, findable = level_feature.findable_losses(db, focus_games)
        except Exception:
            logger.exception("findable cost not read")
            findable = False
        yield
        overview = coach_core.build_overview(focus_games, pending=pending)
        overview["findable"] = findable
        index = {g.game_id: g for g in games}
        with self._lock:
            self.latest = {"overview": overview, "index": index,
                           "order": sorted(games, key=lambda g: (g.played_at or "", g.game_id))}
        logger.info("coach overview: %d games, %d focus items, %.1f s", overview["games"],
                    len(overview["focus"]), time.monotonic() - t0)
        common._emit("coach_updated", {"games": overview["games"], "focus": len(overview["focus"]),
                                "pending": pending})
        yield
        if self.on_items is not None:
            try:
                items = _practice_items_for(db, games, self._items_done)
            except Exception:
                logger.exception("practice items not read")
                items = []
            self.on_items(items)
        yield
        if self.on_retire is not None:
            try:
                plan = _retire_plan(db, games)
            except Exception:
                logger.exception("practice retirement not read")
                plan = ([], [])
            if plan[0] or plan[1]:
                self.on_retire(plan)

    def history(self, game_id: int) -> tuple[dict[str, list[str]], set[str]]:
        """The outcomes per (kind:theme) in the user's games before *game_id* (oldest first), and the
        focus keys; empty while no overview has been built."""
        with self._lock:
            latest = self.latest
        if latest is None:
            return {}, set()
        focus_keys = {f["key"] for f in latest["overview"]["focus"]}
        earlier: dict[str, list[str]] = {}
        for g in latest["order"]:
            if g.game_id == game_id:
                break
            for mo in g.moments:
                k = coach_core.moment_key(mo)         # the theme it counts under (CF1)
                if k is not None:
                    earlier.setdefault(k, []).append(mo.outcome)
        return earlier, focus_keys


class CoachMixin:
    """The coach and Practice: Server's methods for it, mixed into sidecar/main.py's Server."""

    #: COACH-2 D: the coach's reading for background_jobs (None: not reading); a class default as well, for a
    #: Server built without __init__ (the tests' object.__new__)
    _coach_reading: dict | None = None

    def rpc_coach_overview(self) -> dict:
        """The Coach page (COACH-1 C): Focus and "Behind your focus". Built off this thread; while none
        is ready the answer is {"status": "building"} and a coach_updated event follows."""
        latest = self._coach.latest if self._coach is not None else None
        if latest is None:
            if self._coach is not None:
                self._coach.rebuild(pending=self._coach.pending)
            return {"status": "building"}
        return {"status": "ready", **latest["overview"]}

    # ── Practice (COACH-2 C; core/practice.py) ────────────────────────────────

    def _retire_practice_items(self, plan: tuple[list[int], list[int]]) -> None:
        """App thread (FIX-1 B3): the coach's retirement plan written; Practice's counts follow."""
        if self._db is None:
            return
        try:
            n = self._db.set_practice_retired(plan[0], plan[1], f"coach v{coach_core.COACH_VERSION}")
        except Exception:
            logger.exception("practice retirement not saved")
            return
        if n:
            logger.info("practice: %d retired, %d live again", len(plan[0]), len(plan[1]))
            common._emit("practice_updated", self._practice_counts())

    def _save_practice_items(self, items: list) -> None:
        """App thread: the missed moments' items (added once; "Added to Practice")."""
        if not items or self._db is None:
            return
        try:
            ids = self._db.add_practice_items(items)
        except Exception:
            logger.exception("practice items not saved")
            return
        if ids:
            logger.info("practice: %d items added", len(ids))
            common._emit("practice_updated", self._practice_counts())

    def _practice_state(self):
        items = [practice_core.item_from_row(r) for r in self._db.practice_items()]
        log: dict[int, list] = {}
        for r in self._db.practice_attempt_rows():
            log.setdefault(r["item_id"], []).append(practice_core.attempt_from_row(r))
        latest = self._coach.latest if self._coach is not None else None
        focus = [f["key"] for f in latest["overview"]["focus"]] if latest else []
        return items, log, focus

    def _practice_findable(self, items: list) -> set[int]:
        """LEVEL-1 C (P6): the game items whose move most players at his level find (Maia's p(best) ≥ 0.5): Practice
        serves them after the focus themes, before the rest. Empty without the Maia model."""
        if not level_feature.ready():
            return set()
        try:
            keys = self._db.maia_findable_keys(level_core.FINDABLE)
        except Exception:
            logger.exception("findable practice items not read")
            return set()
        return {it.id for it in items if it.source == "game" and (it.game_id, it.ply) in keys}

    def _probes_possible(self) -> bool:
        try:
            return bool(self._db.puzzles_imported())
        except Exception:
            return False

    def _practice_counts(self, grp: str | None = None) -> dict:
        items, log, focus = self._practice_state()
        now = common._utcnow()
        q = practice_core.build_queue(items, log, now, focus_keys=focus, grp=grp, probes=self._probes_possible(),
                                      findable=self._practice_findable(items))
        out = practice_core.panel(items, log, now, q, practice_core.seconds_each(log))
        out["probes"] = self._probes_possible()
        out["newPerDay"] = practice_core.NEW_PER_DAY
        return out

    def rpc_practice_status(self, group: str | None = None) -> dict:
        """The Coach page's Practice panel and the sidebar's due count (COACH-2 C)."""
        return self._practice_counts(group)

    def rpc_practice_session(self, group: str | None = None) -> dict:
        """Today's queue (the due items, then the new ones the day's cap allows, probes in their slots), each
        without its theme (ruling 6). *group* narrows it to one focus item ("kind:theme"), a focus card's Practise."""
        items, log, focus = self._practice_state()
        now = common._utcnow()
        probes = self._probes_possible()
        q = practice_core.build_queue(items, log, now, focus_keys=focus, grp=group, probes=probes,
                                      findable=self._practice_findable(items))
        new = list(q.new)
        if q.probe_slots:
            themes = practice_core.probe_themes(items, log, focus)
            if group:
                themes = [group.split(":", 1)[1]]       # a focus card's Practise: probes of its theme only
            rating = self._db.get_puzzle_rating()[0]
            used: set[str] = set()
            for slot in q.probe_slots:
                made = None
                for theme in themes:
                    if theme in used and len(themes) > 1:
                        continue
                    for rng in practice_core.PROBE_RANGES:
                        pz = self._db.pick_probe_puzzle(practice_core.LICHESS_TAG.get(theme, theme), rating, rng)
                        if pz is not None:
                            made = practice_core.probe_item(pz, theme)
                            break
                    if made is not None:
                        used.add(theme)
                        break
                if made is not None:
                    ids = self._db.add_practice_items([made])
                    if ids:
                        made.id = ids[0]
                        new[slot] = made
        queue = q.due + [it for it in new if it is not None]
        return {"items": [practice_core.view(it) for it in queue],
                "secondsEach": practice_core.seconds_each(log), "session": f"{now.isoformat()}"}

    def rpc_practice_answer(self, item_id: int, answer_uci: str | None = None, correct: bool = False,
                            time_ms: int | None = None, hint: bool = False, revealed: bool = False,
                            loss: float | None = None, session: str | None = None) -> dict:
        """Append one attempt to the log (append-only) and answer what the item shows after it: Right / Not quite,
        the sentence, the theme, focus or not, when it comes back. *correct* is the judge's verdict (judge_move, as
        Try it judges: any good move counts); an answer shown counts as wrong."""
        rows = {r["id"]: r for r in self._db.practice_items(retired=True)}
        if item_id not in rows:
            raise RuntimeError(f"no practice item {item_id}")
        it = practice_core.item_from_row(rows[item_id])
        if answer_uci:
            board = legal_board(it.fen)
            if chess.Move.from_uci(answer_uci) not in board.legal_moves:
                raise RuntimeError(f"{answer_uci} is not legal here")
        now = common._utcnow()
        correct = bool(correct) and not revealed
        self._db.add_practice_attempt(item_id=item_id, kind=it.kind, source=it.source, at=now.isoformat(),
                                      answer_uci=answer_uci, correct=correct, time_ms=time_ms, hint=hint,
                                      revealed=revealed, loss=loss, session=session)
        items, log, focus = self._practice_state()
        card = practice_core.card_for(item_id, log.get(item_id, []))
        out = practice_core.reveal(it, answer_uci, correct, revealed, focus, card.due, now)
        out["dueText"] = practice_core.short_when(card.due, now)
        common._emit("practice_updated", self._practice_counts())
        return out

    def _coach_patterns(self, game_id: int, run_id: int) -> dict | None:
        """The report's "Your patterns in this game" (COACH-1 C): this run's stored moments, the focus
        keys and the history before this game from the latest overview. None until the run's moments
        are computed."""
        js = self._db.coach_moments_for_run(run_id, coach_core.COACH_VERSION, THEMES_VERSION)
        if js is None:
            return None
        rec = self._db.get_game(game_id)
        game = coach_core.GameMoments(game_id=game_id, key="", played_at=rec.played_at if rec else "",
                                      colour=rec.player_color if rec else "", opponent=None,
                                      fens=self._db.run_fens(run_id), moments=coach_core.moments_from_json(js))
        earlier, focus_keys = self._coach.history(game_id) if self._coach is not None else ({}, set())
        out = coach_core.report_patterns(game, earlier, focus_keys)
        # COACH-2 C (ruling 5): a missed moment in Practice says so ("Added to Practice")
        key = (str(rec.external_id) if rec and rec.external_id else f"local-{game_id}")
        try:
            practised = self._db.practice_keys_for_game(key)
        except Exception:
            practised = set()
        for p in out["items"]:
            p["practice"] = p["outcome"] == "missed" and (p["ply"], "find" if p["kind"] == "chance" else "threat") in practised
        return out
