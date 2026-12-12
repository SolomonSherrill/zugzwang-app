"""WEB-1 C (WEB.md Y7): the website's network requests.

A browser worker under Pyodide has no sockets: a request is the page's `fetch` (CORS: Lichess and Chess.com answer with
`Access-Control-Allow-Origin: *`, 404s included), started by the core worker's `zugzwangFetchStart` and waited for between
steps. A task (a generator the web server steps, `sidecar/web_entry.py`) yields a `Wait` while its request runs; the server
steps it again once `ready()` (the page pumps the server when a request ends). Nothing here blocks the worker.

`backend` is the page's (core.worker.js); the tests put a fake one in its place.
"""
from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)


class _PageBackend:
    """core.worker.js's `zugzwangFetchStart(url, accept, timeoutMs)` → handle, `zugzwangFetchDone(h)`, `zugzwangFetchTake(h)`
    → JSON {status, body, error, retryAfter}, and `zugzwangSleepStart(ms)` → a handle done after *ms*."""

    def start(self, url: str, accept: str, timeout_ms: int) -> int:
        import js  # type: ignore[import-not-found]
        return int(js.zugzwangFetchStart(url, accept, timeout_ms))

    def sleep(self, ms: int) -> int:
        import js  # type: ignore[import-not-found]
        return int(js.zugzwangSleepStart(ms))

    def done(self, handle: int) -> bool:
        import js  # type: ignore[import-not-found]
        return bool(js.zugzwangFetchDone(handle))

    def take(self, handle: int) -> dict:
        import js  # type: ignore[import-not-found]
        return json.loads(str(js.zugzwangFetchTake(handle)))


backend = _PageBackend()


class Wait:
    """What a task yields while a request (or a pause) runs."""

    def __init__(self, handle: int) -> None:
        self.handle = handle

    def ready(self) -> bool:
        return backend.done(self.handle)


class When:
    """What a task yields to wait for a condition of the server's (the engine loaded, no review in flight)."""

    def __init__(self, pred) -> None:
        self.pred = pred

    def ready(self) -> bool:
        try:
            return bool(self.pred())
        except Exception:                       # noqa: BLE001 — a condition that cannot be read lets the task run
            return True


def start(url: str, accept: str = "application/json", timeout_s: float = 60.0) -> int:
    return backend.start(url, accept, int(timeout_s * 1000))


def wait(handle: int):
    """The answer of a request already started: {status (0: none), body, error, retryAfter}."""
    w = Wait(handle)
    while not w.ready():
        yield w
    return backend.take(handle)


def get(url: str, accept: str = "application/json", timeout_s: float = 60.0):
    return (yield from wait(start(url, accept, timeout_s)))


def pause(seconds: float):
    h = backend.sleep(max(1, int(seconds * 1000)))
    yield from wait(h)


def http_get(url: str, accept: str = "application/json", *, max_retries: int = 3):
    """platform_sync._http_get on the page: the body, a 429 retried after its Retry-After (or 2 s, then 4 s), the same
    SyncError words for a 404, another status, or no answer."""
    from zugzwang.core.platform_sync import SyncError
    backoff = 2.0
    for attempt in range(max_retries):
        res = yield from get(url, accept)
        status = int(res.get("status") or 0)
        if 200 <= status < 300:
            return res.get("body") or ""
        if status == 429 and attempt < max_retries - 1:
            ra = res.get("retryAfter")
            try:
                w = float(ra) if ra else backoff
            except ValueError:
                w = backoff
            logger.warning("Rate limited (429); waiting %.1fs", w)
            yield from pause(w)
            backoff *= 2
            continue
        if status == 404:
            raise SyncError(f"User not found (HTTP 404) for {url} — check the username is correct and on the right platform.")
        if status == 0:
            raise SyncError(f"Network error fetching {url}: {res.get('error') or 'no answer'}")
        raise SyncError(f"HTTP {status} fetching {url}")
    raise SyncError(f"Gave up fetching {url} after {max_retries} attempts")


def http_get_json(url: str):
    from zugzwang.core.platform_sync import SyncError
    body = yield from http_get(url, "application/json")
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise SyncError(f"Bad JSON from {url}: {exc}") from exc
