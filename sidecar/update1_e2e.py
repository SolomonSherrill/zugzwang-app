#!/usr/bin/env python3
"""UPDATE-1 E: the rules file end to end and headless. A real sidecar (its own temp database and data folder) against the Friends
Worker run by `wrangler dev --local`, whose `/v1/rules` serves files this script signs with throwaway keys and writes into the local
D1, as `tools/rules.py publish` writes the real one. The sidecar is started by a small wrapper that makes it trust the throwaway keys
(never the real ones: no file signed here could pass in a real app), report a beta build (E2E_BUILD stands in for
build_info.info), never start an engine (the
analysis after a sync is skipped) and read Chess.com from a stand-in (`platform_sync._http_get` answers api.chess.com from this
script's games). Nothing touches the network, the real rules key, a real database or the owner's screen.

Covered (UPDATES.md U12 as built; the prompt's E with D2's additions):
  1. the first file served and fetched (rules_status with fetch: the call the app makes at launch, part D): Sync on, the minimum not
     above the build; a sync stores the stand-in's games;
  2. a minimum above the build: rules_status says belowMinimum, the answer on which the app starts its required update (part D: that
     update is proved by D's tests and B1's Windows run, not here), and a sync is refused with the minimum's words; a second sidecar
     reporting a dev build is never below it and its sync runs;
  3. Chess.com off: the sync stops with the file's message, the username check reads nothing from the site;
  4. a recipe change: three other games whose links carry a made-up id format are stored before the change without ids, and Sync
     says so; after it, their ids are read and filled, with no copies;
  5. an expired file is refused and the rules in force stay; a file signed with the next key is accepted;
  6. a replayed older file is refused.
The Worker keeps the file it read for a minute (its 60-second cache), so each publish here waits 61 s before the app fetches.

    .venv/bin/python sidecar/update1_e2e.py [--out review/scratch/update1/e_e2e.out]

Needs server/node_modules (cd server && npm ci). Exit 0 when every check passed.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "sidecar"))

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from friends_e2e import free_port  # noqa: E402
from zugzwang.core import rules as R  # noqa: E402

SERVER = REPO / "server"
CACHE_S = 61          # the Worker keeps a file a minute per instance (server/src/rules.ts RULES_TTL_MS)
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  (' + detail + ')') if detail else ''}", flush=True)
    return ok


def key() -> tuple[bytes, str]:
    k = Ed25519PrivateKey.generate()
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    return pem, pub


# the sidecar, started through a wrapper that changes only what this test needs (see the docstring)
WRAPPER = r'''
import json, os, runpy, sys
sys.path.insert(0, os.environ["E2E_REPO"]); sys.path.insert(0, os.path.join(os.environ["E2E_REPO"], "sidecar"))
import zugzwang.config as C
C.RULES_PUBLIC_KEYS = json.loads(os.environ["E2E_KEYS"])
import zugzwang.build_info as B
_build = json.loads(os.environ["E2E_BUILD"])
B.info = lambda: dict(_build)
import zugzwang.core.platform_sync as PS
_games = json.loads(open(os.environ["E2E_GAMES"]).read())
_real_get = PS._http_get
def _get(url, headers, **kw):
    if url.startswith("https://api.chess.com/"):
        if url.endswith("/games/archives"):
            return json.dumps({"archives": ["https://api.chess.com/pub/player/e2e_player/games/2026/12"]})
        if url.endswith("/games/2026/12"):
            return json.dumps({"games": json.loads(open(os.environ["E2E_GAMES"]).read())})
        raise PS.SyncError("the stand-in has no " + url)
    if url.startswith("https://lichess.org/"):
        raise PS.SyncError("the stand-in reads no Lichess")
    return _real_get(url, headers, **kw)
PS._http_get = _get
import features.games as G
G.SyncRunner._analyze_pending = lambda self, *a, **k: 0
sys.argv = [os.path.join(os.environ["E2E_REPO"], "sidecar", "main.py")]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


class Sidecar:
    def __init__(self, root: Path, env_extra: dict) -> None:
        env = dict(os.environ, ZUGZWANG_DB=str(root / "zugzwang.db"), ZUGZWANG_DATA_DIR=str(root),
                   ZUGZWANG_KEYSTORE="file:" + str(root / "keystore.json"), E2E_REPO=str(REPO), **env_extra)
        self.proc = subprocess.Popen([sys.executable, "-c", WRAPPER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1, env=env)
        self.responses: dict = {}
        self.events: list = []
        self.cond = threading.Condition()
        self.n = 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.proc.stdout:
            msg = json.loads(line)
            with self.cond:
                (self.events.append(msg) if "event" in msg else self.responses.__setitem__(msg["id"], msg))
                self.cond.notify_all()

    def call(self, method: str, params: dict | None = None, timeout: float = 60) -> dict:
        self.n += 1
        rid = self.n
        self.proc.stdin.write(json.dumps({"id": rid, "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        with self.cond:
            if not self.cond.wait_for(lambda: rid in self.responses, timeout):
                raise TimeoutError(f"no answer to {method}")
            msg = self.responses.pop(rid)
        if "error" in msg:
            raise RuntimeError(f"{method}: {msg['error']['message']}")
        return msg["result"]

    def wait_event(self, names: tuple[str, ...], timeout: float = 60) -> tuple[str, dict]:
        end = time.monotonic() + timeout
        with self.cond:
            while True:
                for i, ev in enumerate(self.events):
                    if ev["event"] in names:
                        e = self.events.pop(i)
                        return e["event"], e["data"]
                left = end - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"no {names}")
                self.cond.wait(left)

    def sync(self) -> list[tuple[str, dict]]:
        """one Chess.com sync; its events up to sync_finished"""
        with self.cond:
            self.events.clear()
        self.call("start_sync", {"chesscom": "e2e_player"})
        seen = []
        while True:
            name, data = self.wait_event(("sync_done", "sync_error", "sync_warning", "sync_finished"), 60)
            seen.append((name, data))
            if name == "sync_finished":
                return seen

    def close(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(10)
        except Exception:
            self.proc.kill()


def games_json(link: str, day0: int = 1) -> list[dict]:
    """Three Chess.com games as the archive's JSON gives them, their links built by *link*(n), played on December *day0* and the two
    days after: standard chess, made up here (other days make other games: the library knows a game by its content too)"""
    import chess
    import chess.pgn
    out = []
    lines = [["e4", "e5", "Nf3", "Nc6", "Bb5"], ["d4", "d5", "c4", "e6", "Nc3", "Nf6"], ["c4", "e5", "Nc3", "Nf6", "g3", "d5"]]
    for n, moves in enumerate(lines):
        g = chess.pgn.Game()
        url = link(n)
        g.headers.update({"Event": "Live Chess", "Site": "Chess.com", "Date": f"2026.12.{day0 + n:02d}", "Round": "-",
                          "White": "e2e_player" if n % 2 == 0 else "e2e_rival", "Black": "e2e_rival" if n % 2 == 0 else "e2e_player",
                          "Result": "1-0", "Link": url, "TimeControl": "300", "Termination": "e2e_player won by resignation"})
        node = g
        b = chess.Board()
        for m in moves:
            mv = b.parse_san(m)
            node = node.add_variation(mv)
            b.push(mv)
        end = int(datetime(2026, 12, day0 + n, 12, tzinfo=timezone.utc).timestamp())
        out.append({"url": url, "pgn": str(g), "time_control": "300", "end_time": end, "rated": True, "time_class": "blitz",
                    "rules": "chess", "white": {"username": g.headers["White"], "rating": 1500, "result": "win"},
                    "black": {"username": g.headers["Black"], "rating": 1490, "result": "resigned"}})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    t0 = time.monotonic()
    root = Path(tempfile.mkdtemp(prefix="zz-update1-e2e-"))
    cur, cur_pub = key()
    nxt, nxt_pub = key()
    keys = {"current": cur_pub, "next": nxt_pub}
    # the shipped copy is signed with the real key: the sidecar holds its public half beside the throwaway ones (public halves only)
    import zugzwang.config as C
    sidecar_keys = {**keys, "shipped": C.RULES_PUBLIC_KEYS["current"]}
    shipped = json.loads(base64.b64decode(json.loads(R.SHIPPED_PATH.read_bytes())["rules"]))
    shipped_serial = shipped["serial"]
    now = datetime.now(timezone.utc)

    def doc(serial: int, **change) -> dict:
        d = json.loads(json.dumps(shipped))
        d.update(serial=serial, issued=(now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 expires=(now + timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        for k, v in change.items():
            d[k] = v
        return d

    persist = root / "d1"
    env_w = dict(os.environ, WRANGLER_SEND_METRICS="false")
    subprocess.run(["npx", "wrangler", "d1", "migrations", "apply", "zugzwang-friends", "--local", "--persist-to", str(persist)],
                   cwd=SERVER, check=True, capture_output=True, env=env_w)

    def publish(raw: bytes) -> None:
        serial = json.loads(base64.b64decode(json.loads(raw)["rules"]))["serial"]
        sql = (f"INSERT INTO rules_file (id, serial, body, published) VALUES (1, {serial}, '{raw.decode()}', {int(time.time())}) "
               "ON CONFLICT (id) DO UPDATE SET serial = excluded.serial, body = excluded.body, published = excluded.published")
        subprocess.run(["npx", "wrangler", "d1", "execute", "zugzwang-friends", "--local", "--persist-to", str(persist),
                        "--command", sql], cwd=SERVER, check=True, capture_output=True, env=env_w, timeout=120)

    port = free_port()
    worker = subprocess.Popen(["npx", "wrangler", "dev", "--local", "--port", str(port), "--ip", "127.0.0.1",
                               "--persist-to", str(persist), "--var", "LINK_SECRET:e2e-secret"],
                              cwd=SERVER, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env_w)
    url = f"http://127.0.0.1:{port}"
    games_path = root / "games.json"
    apps: list[Sidecar] = []
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(url + "/v1/health", timeout=1).read()
                break
            except Exception:
                time.sleep(0.5)
        try:
            urllib.request.urlopen(url + "/v1/rules", timeout=5)
            check("no file yet: the Worker answers 404", False)
        except urllib.error.HTTPError as exc:
            check("no file yet: the Worker answers 404", exc.code == 404)

        # 1. the first file: Sync on, the minimum not above the build
        first = R.sign(doc(shipped_serial + 1), cur)
        publish(first)
        time.sleep(CACHE_S)          # the Worker kept "no file" a minute too
        got = urllib.request.urlopen(url + "/v1/rules", timeout=5)
        body = got.read()
        check("the Worker serves the published file byte for byte, cached a minute",
              body == first and got.headers.get("Cache-Control") == "public, max-age=60")
        games_path.write_text(json.dumps(games_json(lambda n: f"https://www.chess.com/game/live/{9_000_000_100 + n}")))
        env = {"ZUGZWANG_RULES_URL": url + "/v1/rules", "E2E_KEYS": json.dumps(sidecar_keys), "E2E_GAMES": str(games_path),
               "E2E_BUILD": json.dumps({"version": "0.1.0-beta.38", "beta": True, "commit": None, "built_at": None, "target": None})}
        (root / "a").mkdir(exist_ok=True)
        app = Sidecar(root / "a", env)
        apps.append(app)
        app.wait_event(("ready",), 60)
        st = app.call("rules_status", {"fetch": True})
        check("rules_status with fetch (the app's call at launch, part D) fetches and keeps it: Sync on for both sites, not below the minimum",
              st["serial"] == shipped_serial + 1 and st["source"] == "kept" and st["sites"]["chesscom"]["sync"]
              and st["sites"]["lichess"]["sync"] and not st["belowMinimum"], f"fetch: {st['fetch']}")
        ev = app.sync()
        done = [d for n, d in ev if n == "sync_done"]
        check("a sync stores the stand-in's three games", bool(done) and done[0]["new"] == 3, json.dumps(done))
        ev = app.sync()
        done = [d for n, d in ev if n == "sync_done"]
        check("a second sync adds none", bool(done) and done[0]["new"] == 0)

        # 2. a minimum above the build (U9)
        time.sleep(CACHE_S)
        d2 = doc(shipped_serial + 2)
        d2["channels"]["beta"]["min_version"] = "0.1.0-beta.40"
        publish(R.sign(d2, cur))
        st = app.call("rules_status", {"fetch": True})
        check("a minimum above the build: rules_status says belowMinimum (the answer on which the app starts the required update, part D)",
              st["belowMinimum"] is True and st["minVersion"] == "0.1.0-beta.40", f"fetch: {st['fetch']}")
        ev = app.sync()
        err = [d["message"] for n, d in ev if n == "sync_error"]
        check("below the minimum a sync is refused, saying why (a Chess.com sync; the refusal comes before any site is read)",
              bool(err) and "0.1.0-beta.40" in err[0], err[0] if err else "")
        (root / "b").mkdir(exist_ok=True)
        dev_app = Sidecar(root / "b", {**env, "E2E_BUILD": json.dumps({"version": "0.1.0-dev", "beta": False, "commit": None,
                                                                      "built_at": None, "target": None})})
        apps.append(dev_app)
        dev_app.wait_event(("ready",), 60)
        st_dev = dev_app.call("rules_status", {"fetch": True})
        ev = dev_app.sync()
        dev_done = [d for n, d in ev if n == "sync_done"]
        dev_err = [d["message"] for n, d in ev if n == "sync_error"]
        check("a second sidecar reporting a dev build: the same file, never below the minimum, and its sync runs",
              st_dev["serial"] == shipped_serial + 2 and st_dev["belowMinimum"] is False and bool(dev_done) and not dev_err,
              json.dumps({"belowMinimum": st_dev["belowMinimum"], "done": dev_done, "errors": dev_err}))

        # 3. Chess.com off (U7)
        time.sleep(CACHE_S)
        d3 = doc(shipped_serial + 3)
        d3["sites"]["chesscom"].update(sync=False, message="E2E: Sync with Chess.com is paused while its format is read again.")
        publish(R.sign(d3, cur))
        st = app.call("rules_status", {"fetch": True})
        check("Chess.com off is fetched and in force", st["sites"]["chesscom"]["sync"] is False and not st["belowMinimum"])
        ev = app.sync()
        err = [d["message"] for n, d in ev if n == "sync_error"]
        check("Chess.com off stops its sync with the file's message",
              err == ["E2E: Sync with Chess.com is paused while its format is read again."], json.dumps(err))
        u = app.call("check_usernames", {"chesscom": "e2e_player"})
        check("the username check reads nothing from Chess.com and says the message",
              u.get("chesscom", {}).get("message") == "E2E: Sync with Chess.com is paused while its format is read again.", json.dumps(u))

        # 4. a recipe change reads a made-up id format, with no copies (U7)
        time.sleep(CACHE_S)
        publish(R.sign(doc(shipped_serial + 4), cur))
        app.call("rules_status", {"fetch": True})
        # three other games (December 4-6), in a link format the shipped recipes do not read
        games_path.write_text(json.dumps(games_json(lambda n: f"https://www.chess.com/game/live/zz-{'ABCDEFGHJK'[n] * 10}", day0=4)))
        ev = app.sync()
        warn = [d["message"] for n, d in ev if n == "sync_warning"]
        done = [d for n, d in ev if n == "sync_done"]
        import sqlite3
        con = sqlite3.connect(f"file:{root / 'a' / 'zugzwang.db'}?mode=ro", uri=True)
        no_id = con.execute("SELECT COUNT(*) FROM games WHERE pgn LIKE '%/zz-%' AND COALESCE(external_id, '') = ''").fetchone()[0]
        con.close()
        check("three other games in a link format the recipes do not read: stored without ids, and Sync says so",
              bool(done) and done[0]["new"] == 3 and len(warn) == 1 and no_id == 3,
              f"new {done[0]['new'] if done else '?'}; without an id {no_id}; warnings {warn}")
        ev = app.sync()
        done2 = [d for n, d in ev if n == "sync_done"]
        check("a second sync of them adds no copies", bool(done2) and done2[0]["new"] == 0)
        time.sleep(CACHE_S)
        d5 = doc(shipped_serial + 5)
        d5["sites"]["chesscom"]["ids"]["id"].insert(0, {"from": "json", "field": "url", "pattern": "/zz-([A-Z]{10}+)$", "group": 1})
        publish(R.sign(d5, cur))
        st = app.call("rules_status", {"fetch": True})
        check("the file with the new recipe is in force", st["serial"] == shipped_serial + 5, st["fetch"])
        ev = app.sync()
        done3 = [d for n, d in ev if n == "sync_done"]
        check("after the recipe change the sync adds no copies", bool(done3) and done3[0]["new"] == 0)
        con = sqlite3.connect(f"file:{root / 'a' / 'zugzwang.db'}?mode=ro", uri=True)
        ids = sorted(r[0] or "" for r in con.execute("SELECT external_id FROM games WHERE pgn LIKE '%/zz-%'"))
        count = con.execute("SELECT COUNT(*) FROM games").fetchone()[0]
        con.close()
        check("the made-up ids are read by the new recipe and stored on the games",
              ids == ["AAAAAAAAAA", "BBBBBBBBBB", "CCCCCCCCCC"], json.dumps(ids))
        first_count = 3
        check("the library holds each game once (three numbered, three new-format)", count == first_count + 3, f"{count} games")

        # 5. expiry and the next key (U13, U14)
        time.sleep(CACHE_S)
        d6 = doc(shipped_serial + 6)
        d6.update(issued="2026-01-01T00:00:00Z", expires="2026-02-01T00:00:00Z")
        publish(R.sign(d6, cur))
        st = app.call("rules_status", {"fetch": True})
        check("an expired file is refused and the rules in force stay",
              st["serial"] == shipped_serial + 5 and st["fetch"].startswith("refused") and "expir" in st["fetch"], st["fetch"])
        time.sleep(CACHE_S)
        publish(R.sign(doc(shipped_serial + 7), nxt))
        st = app.call("rules_status", {"fetch": True})
        check("a file signed with the next key is accepted", st["serial"] == shipped_serial + 7 and st["key"] == "next", st["fetch"])

        # 6. a replay
        time.sleep(CACHE_S)
        publish(first)
        st = app.call("rules_status", {"fetch": True})
        check("a replayed older file is refused; the newest stays in force",
              st["serial"] == shipped_serial + 7 and st["fetch"].startswith("refused"), st["fetch"])
    finally:
        for x in apps:
            x.close()
        worker.terminate()
        try:
            worker.wait(15)
        except subprocess.TimeoutExpired:
            worker.kill()
    failed = [r for r in RESULTS if not r[1]]
    summary = f"{len(RESULTS) - len(failed)} checks passed, {len(failed)} failed ({time.monotonic() - t0:.0f} s)"
    print(summary)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text("\n".join(f"{'PASS' if ok else 'FAIL'}  {n}{('  (' + d + ')') if d else ''}" for n, ok, d in RESULTS)
                         + "\n" + summary + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
