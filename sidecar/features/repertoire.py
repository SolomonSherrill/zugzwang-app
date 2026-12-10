"""Openings' two tabs: Your repertoire (saved openings, the lines due, Not covered yet) and Explore.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import threading

import chess.pgn

import zugzwang.config as C

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED = frozenset({'openings_explore', 'repertoire'})


class RepertoireMixin:
    """Openings' two tabs: Server's methods for it, mixed into sidecar/main.py's Server."""

    # ── the repertoire and Explore (OPEN-6 C; DESIGN.md "OPEN-6"; core/repertoire.py) ─────────────────────────────

    def _rp_state(self) -> dict:
        st = getattr(self, "_rp_st", None)
        if st is None:
            st = {"games": None, "games_sig": None, "thread": None, "eco_rows": None, "sides": {}}
            self._rp_st = st
        return st

    def _rp_eco_rows(self) -> list[tuple[str, str, str]]:
        st = self._rp_state()
        if st["eco_rows"] is None:
            import csv
            rows = []
            for p in sorted(C.OPENINGS_ECO_DIR.glob("*.tsv")):
                with p.open(newline="", encoding="utf-8") as f:
                    for r in csv.DictReader(f, delimiter="\t"):
                        rows.append(((r.get("eco") or "").strip(), (r.get("name") or "").strip(), (r.get("pgn") or "").strip()))
            st["eco_rows"] = rows
        return st["eco_rows"]

    def _rp_side(self, fi) -> tuple[str, tuple[str, ...]]:
        """Whose opening it is and its defining moves (repertoire.opening_side), once per family."""
        from zugzwang.core import repertoire as RP
        st = self._rp_state()
        if fi.name not in st["sides"]:
            st["sides"][fi.name] = RP.opening_side(fi.name, self._rp_eco_rows(), fi.names)
        return st["sides"][fi.name]

    def _rp_games_sig(self, today) -> tuple:
        # UX-2 C: the games turned off ("This is my game") are part of the state: their count and their ids' sum, so
        # turning a game off or on reads Your games again (load_games leaves the ones off out)
        mine = self._db.mine_sql("games")
        n, top, off_n, off_sum = self._db._conn.execute(
            f"SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(SUM(CASE WHEN {mine} THEN 0 ELSE 1 END), 0),"
            f" COALESCE(SUM(CASE WHEN {mine} THEN 0 ELSE id END), 0) FROM games").fetchone()
        return (int(n), int(top), int(off_n), int(off_sum), today.isoformat())

    def _rp_with_games(self, req_id, then) -> None:
        """Run *then(games)* on the app thread with the user's games of the window (repertoire.load_games), read once per
        database state and day on a thread of its own (a few seconds for thousands of games), so dispatch never waits."""
        from zugzwang.core import repertoire as RP
        st = self._rp_state()
        today = common._today()
        sig = self._rp_games_sig(today) if self._db is not None else None

        def answer(games):
            try:
                common._reply(req_id, then(games))
            except Exception as exc:
                logger.exception("repertoire: the answer failed")
                common._reply_exception(req_id, exc)
        if self._db_path is None:
            answer([])
            return
        if st["games_sig"] == sig and st["games"] is not None:
            answer(st["games"])
            return

        def run(db=self._db_path):
            try:
                games = RP.load_games(db, today)
            except Exception as exc:
                logger.exception("repertoire: your games could not be read")
                msg = str(exc)                     # W33 (FIX-1 F1): bound now; Python deletes exc when the block ends
                report = common.report_of(req_id, exc)   # REPORTS-1: made now, while the exception is here
                self.post_call(lambda: common._reply_error(req_id, msg, report=report))
                return

            def done():
                st["games"], st["games_sig"] = games, sig
                answer(games)
            self.post_call(done)
        threading.Thread(target=run, name="repertoire-games", daemon=True).start()

    def _rp_join_trained(self, index) -> None:
        """OPEN-6 (approved: an opening you start training joins on its own): every opening with a scheduled line joins
        in that line's colour, unless it has a row already (an opening removed by hand stays out)."""
        where = {}
        for fi in index:
            for eco, name, _f, _p in fi.names:
                where.setdefault((eco, name), fi.name)
        have = {(r["family"], r["color"]) for r in self._db.repertoire_rows()}
        for (eco, name, color) in self._db.all_line_schedules():
            fam = where.get((eco, name))
            if fam and (fam, color) not in have:
                self._db.repertoire_join(fam, color)
                have.add((fam, color))

    def _rp_removed(self) -> set[tuple[str, str]]:
        return {(r["family"], r["color"]) for r in self._db.repertoire_rows() if not r["saved"]} if self._db else set()

    def _rp_saved_card(self, fi, color: str, games, today) -> dict:
        from zugzwang.core import repertoire as RP
        side, moves = self._rp_side(fi)
        lines, cov, _info = self._t2_build(fi, color)
        prog = self._t2_progress(lines, cov, color, today)
        nxt = None
        for L in lines:
            s = self._db.get_line_schedule(L.eco, L.name, color)
            if s is not None and (nxt is None or s.due_on < nxt):
                nxt = s.due_on
        return {"family": fi.name, "color": color, "side": side, "uci": list(moves), "moves": RP.san_text(moves),
                "progress": prog, "nextDue": nxt.isoformat() if nxt else None,
                "games": RP.games_in(games, fi.name, color), "available": fi.available}

    def _rp_gaps(self, games, color: str, saved_moves: list) -> dict:
        from zugzwang.core import repertoire as RP
        rows = []
        for g in RP.not_covered(games, color, saved_moves):
            name = None
            if self._openings is not None:              # the opening the move starts (as Black: 1.e4's King's Pawn Game)
                b = chess.Board()
                for u in g.moves:
                    b.push_uci(u)
                found = self._openings.name_after(b)
                name = found[1] if found else None
            rows.append({"uci": list(g.moves), "move": RP.move_label(g.moves), "after": RP.after_label(g.moves),
                         "opening": name, "games": g.games,
                         "replies": [{"uci": u, "move": RP.move_label(g.moves + (u,)), "games": n}
                                     for u, n in (RP.hint(g) if color == "black" else [])]})
        return {"rows": rows[:RP.MAX_ROWS], "more": rows[RP.MAX_ROWS:]}

    def rpc_repertoire(self, req_id) -> None:
        """The Your repertoire tab: the saved openings by colour (each with TRAINER-2's progress, its next due date and
        how many of the user's games it came up in), the lines due today (Review's queue), and Not covered yet per
        colour. The user's games are read off the dispatch thread (`_rp_with_games`)."""
        index = self._trainer_ob.family_index() if self._trainer_ob else []
        if self._db is not None and index:
            self._rp_join_trained(index)
        by = {fi.name: fi for fi in index}

        def then(games) -> dict:
            from zugzwang.core import repertoire as RP
            today = common._today()
            rows = [r for r in self._db.repertoire_rows() if r["saved"] and r["family"] in by] if self._db else []
            saved = {"white": [], "black": []}
            for r in rows:
                saved[r["color"]].append({**self._rp_saved_card(by[r["family"]], r["color"], games, today),
                                          "how": r["how"], "addedAt": r["added_at"]})
            gaps = {c: self._rp_gaps(games, c, [s["uci"] for s in saved[c] if s["uci"]]) for c in ("white", "black")}
            queue = self._due_queue(today) if index else []
            return {"today": today.isoformat(), "saved": saved, "notCovered": gaps,
                    "due": {"count": len(queue), "lines": [{"family": q["family"], "name": q["name"], "eco": q["eco"],
                                                            "color": q["color"]} for q in queue]},
                    "games": {c: sum(1 for g in games if g.color == c) for c in ("white", "black")},
                    "window": {"days": RP.WINDOW_DAYS, "minGames": RP.MIN_GAMES, "maxRows": RP.MAX_ROWS}}
        self._rp_with_games(req_id, then)

    def rpc_openings_explore(self, req_id) -> None:
        """The Explore tab: every opening with whose it is, its defining moves, its line count, the "Your level" files'
        games at its defining move (None while they are not downloaded), the user's games with it per colour, and whether
        it is saved per colour. The scores are worked out on the screen from these counts (repertoire.side_score)."""
        from zugzwang.core import explorer as E
        from zugzwang.core import repertoire as RP
        index = self._trainer_ob.family_index() if self._trainer_ob else []
        place = self._t2_place()
        lib = self._explorer()["lib"]
        files = [lib.get(E.spec(f)) for f in place["files"]]
        installed = all(files)
        lobby = self._t2_lobby(index, common._today()) if index else {"families": {}}
        rows = self._db.repertoire_rows() if self._db else []
        saved = {(r["family"], r["color"]) for r in rows if r["saved"]}

        def then(games) -> dict:
            fams = []
            for fi in index:
                side, moves = self._rp_side(fi)
                level = RP.level_counts(files, moves) if installed else None
                fams.append({
                    "name": fi.name, "ecoLo": fi.eco_lo, "ecoHi": fi.eco_hi, "firstMove": fi.first_move,
                    "popularity": fi.total_weight, "available": fi.available, "side": side, "uci": list(moves),
                    "moves": RP.san_text(moves), "lines": lobby["families"].get(fi.name, {}).get("lineCount"),
                    "level": {"games": level[0], "white": level[1], "draws": level[2]} if level else None,
                    "you": {c: dict(zip(("games", "wins", "draws"), RP.your_counts(games, fi.name, c)))
                            for c in ("white", "black")},
                    "saved": {c: (fi.name, c) in saved for c in ("white", "black")},
                })
            return {"families": fams, "levelInstalled": installed, "levelMissing": [f for f, x in zip(place["files"], files) if not x],
                    "placement": {"label": place["label"], "source": place.get("source"), "speed": place["speed"],
                                  "rating": place.get("lichessRating")},
                    "youMin": RP.MIN_YOURS, "windowDays": RP.WINDOW_DAYS}
        self._rp_with_games(req_id, then)

    def rpc_repertoire_save(self, family: str, color: str) -> dict:
        self._t2_family(family)
        return {"saved": self._db.repertoire_save(family, color, how="saved")}

    def rpc_repertoire_join(self, family: str, color: str) -> dict:
        """Starting to train an opening: it joins the repertoire on its own (not if it was removed by hand)."""
        self._t2_family(family)
        return {"joined": self._db.repertoire_join(family, color)}

    def rpc_repertoire_remove(self, family: str, color: str) -> dict:
        return {"removed": self._db.repertoire_remove(family, color)}

    def rpc_repertoire_change_color(self, family: str, color: str) -> dict:
        return {"color": self._db.repertoire_change_color(family, color)}
